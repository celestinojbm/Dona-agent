# tests/test_logging.py — Verifica formato JSON y redaction de PII.

import json
import logging
import io
import pytest

from agent.logging_config import (
    enmascarar_telefono,
    redactar_pii,
    truncar_mensaje,
    JsonFormatter,
)


# ── Patrones individuales ────────────────────────────────────────────────────

class TestEnmascararTelefono:
    def test_e164_con_signo(self):
        assert enmascarar_telefono("+14076936023") == "+1407****6023"

    def test_e164_sin_signo(self):
        # 12 dígitos: cabeza 2 + medio enmascarado + cola 4.
        assert enmascarar_telefono("521234567890") == "5212****7890"

    def test_no_toca_numeros_cortos(self):
        # 6 dígitos no se enmascara (no parece teléfono).
        assert enmascarar_telefono("código 123456") == "código 123456"

    def test_idempotencia(self):
        # Aplicar dos veces no debe romper el formato enmascarado.
        primera = enmascarar_telefono("+14076936023")
        segunda = enmascarar_telefono(primera)
        assert primera == segunda


class TestRedactarPII:
    def test_email(self):
        out = redactar_pii("Contacto foo@bar.com")
        assert "foo@bar.com" not in out
        assert "***@bar.com" in out

    def test_email_corto_preserva_inicial(self):
        out = redactar_pii("a@x.io")
        assert "a***@x.io" == out

    def test_bearer_token(self):
        out = redactar_pii("Authorization: Bearer abc123def456ghi789")
        assert "abc123def456ghi789" not in out
        assert "[REDACTED]" in out

    def test_stripe_session_id(self):
        out = redactar_pii("session cs_live_a1b2c3d4e5f6g7h8i9j0k1l2m3 ok")
        assert "cs_live_a1b2c3d4e5f6g7h8i9j0k1l2m3" not in out
        assert "[REDACTED_KEY]" in out

    def test_anthropic_key(self):
        out = redactar_pii("key=sk-ant-api03-AAAA-BBBB-CCCC-DDDD-EEEE-FFFFGGGG")
        assert "sk-ant-api03" not in out
        assert "[REDACTED_KEY]" in out

    def test_openai_key(self):
        out = redactar_pii("OPENAI_API_KEY=sk-AAABBBCCCDDD123456789012345")
        assert "sk-AAABBBCCC" not in out
        assert "[REDACTED_KEY]" in out

    def test_whsec(self):
        out = redactar_pii("STRIPE_WEBHOOK_SECRET=whsec_AAAABBBBCCCC1234567890")
        assert "whsec_AAAABBBB" not in out
        assert "[REDACTED_KEY]" in out

    def test_telefono_y_email_juntos(self):
        out = redactar_pii("Usuario +14076936023 (foo@bar.com)")
        assert "+14076936023" not in out
        assert "foo@bar.com" not in out
        assert "+1407****6023" in out
        assert "***@bar.com" in out

    def test_input_vacio(self):
        assert redactar_pii("") == ""
        assert redactar_pii(None) is None

    def test_idempotencia(self):
        s = "Auth Bearer ABC123abc456def789 + email foo@bar.com + tel +14076936023"
        primero = redactar_pii(s)
        segundo = redactar_pii(primero)
        assert primero == segundo


class TestRedactarTokenInbound:
    """El middleware loguea `POST /webhook/inbound/<token> 200` en INFO. El
    token es credencial sin expiración y lleva el teléfono en base64."""

    def _token(self, monkeypatch):
        monkeypatch.setenv("INBOUND_WEBHOOK_SECRET", "s" * 40)
        from agent.inbound_tokens import generar_token
        return generar_token("14076936023")

    def test_token_en_ruta_se_redacta(self, monkeypatch):
        token = self._token(monkeypatch)
        out = redactar_pii(f"POST /webhook/inbound/{token} 200 12ms")
        assert token not in out
        assert token.split(".")[0] not in out  # base64(nonce|telefono)
        assert out == "POST /webhook/inbound/[REDACTED_TOKEN] 200 12ms"

    def test_token_redactado_en_json_formatter(self, monkeypatch):
        token = self._token(monkeypatch)
        record = logging.LogRecord(
            "dona.main", logging.INFO, __file__, 1,
            f"POST /webhook/inbound/{token} 500 3ms", None, None,
        )
        parsed = json.loads(JsonFormatter().format(record))
        assert parsed["msg"] == "POST /webhook/inbound/[REDACTED_TOKEN] 500 3ms"

    def test_idempotente(self, monkeypatch):
        token = self._token(monkeypatch)
        una = redactar_pii(f"x {token} y")
        assert redactar_pii(una) == una

    def test_tramo_largo_sin_token_es_lineal(self):
        import time
        inicio = time.monotonic()
        _ = redactar_pii("ab_" * 30_000)
        assert time.monotonic() - inicio < 1.0


class TestTruncarMensaje:
    def test_corto_no_trunca(self):
        assert truncar_mensaje("hola") == "hola"

    def test_largo_trunca(self):
        out = truncar_mensaje("a" * 100, max_len=40)
        assert len(out) == 43  # 40 + "..."
        assert out.endswith("...")


# ── JsonFormatter ────────────────────────────────────────────────────────────

def _hacer_record(level: int, mensaje: str, **extras) -> logging.LogRecord:
    record = logging.LogRecord(
        name="dona.test",
        level=level,
        pathname=__file__,
        lineno=1,
        msg=mensaje,
        args=(),
        exc_info=None,
    )
    for k, v in extras.items():
        setattr(record, k, v)
    return record


def _record_con_excepcion(level: int, exc: BaseException) -> logging.LogRecord:
    try:
        raise exc
    except BaseException:
        import sys
        exc_info = sys.exc_info()
    return logging.LogRecord(
        name="dona.test", level=level, pathname=__file__,
        lineno=1, msg="error", args=(), exc_info=exc_info,
    )


class TestJsonFormatter:
    def setup_method(self):
        self.fmt = JsonFormatter()

    def test_formato_es_json_parseable(self):
        out = self.fmt.format(_hacer_record(logging.INFO, "hola"))
        parsed = json.loads(out)
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "dona.test"
        assert parsed["msg"] == "hola"
        assert "ts" in parsed

    def test_redacta_telefono_en_info(self):
        out = self.fmt.format(_hacer_record(
            logging.INFO, "Procesando mensaje de +14076936023"
        ))
        parsed = json.loads(out)
        assert "+14076936023" not in parsed["msg"]
        assert "+1407****6023" in parsed["msg"]

    def test_redacta_email_en_warning(self):
        out = self.fmt.format(_hacer_record(
            logging.WARNING, "Login fallido para usuario foo@bar.com"
        ))
        parsed = json.loads(out)
        assert "foo@bar.com" not in parsed["msg"]
        assert "***@bar.com" in parsed["msg"]

    def test_redacta_bearer_en_error(self):
        out = self.fmt.format(_hacer_record(
            logging.ERROR, "Token invalido: Bearer abc123def456ghi789"
        ))
        parsed = json.loads(out)
        assert "abc123def456ghi789" not in parsed["msg"]
        assert "[REDACTED]" in parsed["msg"]

    def test_no_redacta_en_debug(self):
        # DEBUG mantiene PII intacta para diagnóstico.
        out = self.fmt.format(_hacer_record(
            logging.DEBUG, "DEBUG raw +14076936023 foo@bar.com"
        ))
        parsed = json.loads(out)
        assert "+14076936023" in parsed["msg"]
        assert "foo@bar.com" in parsed["msg"]

    def test_campo_extra_telefono_redactado_en_info(self):
        out = self.fmt.format(_hacer_record(
            logging.INFO, "evento", telefono="+14076936023", ruta="/webhook"
        ))
        parsed = json.loads(out)
        assert parsed["telefono"] == "+1407****6023"
        assert parsed["ruta"] == "/webhook"

    def test_campo_extra_telefono_no_redactado_en_debug(self):
        out = self.fmt.format(_hacer_record(
            logging.DEBUG, "evento", telefono="+14076936023"
        ))
        parsed = json.loads(out)
        assert parsed["telefono"] == "+14076936023"

    def test_exception_preservada(self):
        try:
            raise ValueError("boom")
        except ValueError:
            import sys
            exc_info = sys.exc_info()
        record = logging.LogRecord(
            name="dona.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="error procesando",
            args=(),
            exc_info=exc_info,
        )
        out = self.fmt.format(record)
        parsed = json.loads(out)
        assert "exception" in parsed
        assert "ValueError: boom" in parsed["exception"]
        assert "Traceback" in parsed["exception"]

    def test_exception_redacta_pii_en_info(self):
        parsed = json.loads(self.fmt.format(_record_con_excepcion(
            logging.ERROR,
            ValueError(
                "envío fallido a +14076936023 foo@bar.com "
                "sk-ant-api03-AAAA-BBBB-CCCC-DDDD"
            ),
        )))
        exc = parsed["exception"]
        assert "+14076936023" not in exc
        assert "+1407****6023" in exc
        assert "foo@bar.com" not in exc
        assert "sk-ant-api03" not in exc
        assert "[REDACTED_KEY]" in exc
        # La estructura del traceback se conserva para diagnosticar.
        assert "Traceback" in exc
        assert "ValueError: envío fallido a" in exc

    def test_exception_redacta_cadena_de_causas(self):
        try:
            try:
                raise KeyError("cus_AaBbCcDdEeFf112233")
            except KeyError as interno:
                raise RuntimeError("cliente 521234567890 sin saldo") from interno
        except RuntimeError:
            import sys
            exc_info = sys.exc_info()
        record = logging.LogRecord(
            name="dona.test", level=logging.ERROR, pathname=__file__,
            lineno=1, msg="error", args=(), exc_info=exc_info,
        )
        exc = json.loads(self.fmt.format(record))["exception"]
        assert "cus_AaBbCcDdEeFf112233" not in exc
        assert "521234567890" not in exc
        assert "5212****7890" in exc
        assert "direct cause" in exc

    def test_exception_no_redacta_en_debug(self):
        parsed = json.loads(self.fmt.format(_record_con_excepcion(
            logging.DEBUG, ValueError("tel +14076936023"),
        )))
        assert "+14076936023" in parsed["exception"]

    def test_stack_info_se_emite_y_redacta(self):
        record = _hacer_record(logging.WARNING, "aviso")
        record.stack_info = (
            "Stack (most recent call last):\n"
            '  File "x.py", line 3, in enviar(telefono="+14076936023")'
        )
        parsed = json.loads(self.fmt.format(record))
        assert "stack" in parsed
        assert "+14076936023" not in parsed["stack"]
        assert "+1407****6023" in parsed["stack"]

    def test_stack_info_no_redacta_en_debug(self):
        record = _hacer_record(logging.DEBUG, "aviso")
        record.stack_info = "Stack: +14076936023"
        parsed = json.loads(self.fmt.format(record))
        assert parsed["stack"] == "Stack: +14076936023"

    def test_sin_stack_info_no_emite_campo(self):
        parsed = json.loads(self.fmt.format(_hacer_record(logging.INFO, "ok")))
        assert "stack" not in parsed
        assert "exception" not in parsed


# ── Smoke test: pipeline completo via logging real ───────────────────────────

class TestPipelineLoggingProduccion:
    """Configura un logger ad-hoc con JsonFormatter y verifica que la salida
    real (sin tocar la config global) cumple el contrato."""

    def test_pipeline_redacta_y_emite_json(self):
        buffer = io.StringIO()
        handler = logging.StreamHandler(buffer)
        handler.setFormatter(JsonFormatter())
        handler.setLevel(logging.INFO)

        logger = logging.getLogger("dona.pipeline_test")
        logger.handlers.clear()
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False

        logger.info(
            "Webhook stripe procesado: customer=cus_AaBbCcDdEeFf112233 "
            "telefono=+14076936023 email=foo@bar.com"
        )

        salida = buffer.getvalue().strip()
        parsed = json.loads(salida)
        assert "+14076936023" not in parsed["msg"]
        assert "foo@bar.com" not in parsed["msg"]
        assert "cus_AaBbCcDdEeFf112233" not in parsed["msg"]
        assert "[REDACTED_KEY]" in parsed["msg"]
        assert "+1407****6023" in parsed["msg"]

    def test_pipeline_logger_exception_redacta_traceback(self):
        buffer = io.StringIO()
        handler = logging.StreamHandler(buffer)
        handler.setFormatter(JsonFormatter())
        handler.setLevel(logging.INFO)

        logger = logging.getLogger("dona.pipeline_exc_test")
        logger.handlers.clear()
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False

        try:
            raise ConnectionError(
                "GET https://api.example.com/u?tel=14076936023 "
                "Authorization: Bearer abc123def456ghi789"
            )
        except ConnectionError:
            logger.exception("fallo llamando al proveedor")

        parsed = json.loads(buffer.getvalue().strip())
        assert parsed["level"] == "ERROR"
        assert "14076936023" not in parsed["exception"]
        assert "abc123def456ghi789" not in parsed["exception"]
        assert "ConnectionError" in parsed["exception"]


# ── Logs de uvicorn bajo gunicorn ────────────────────────────────────────────

class TestUvicornPasaPorJsonFormatter:
    """Producción corre `gunicorn -k uvicorn.workers.UvicornWorker`. El worker
    asigna a "uvicorn.error" la lista de handlers de gunicorn y propagate=False,
    así que el traceback de "Exception in ASGI application" salía crudo, sin
    pasar por JsonFormatter ni por la redaction."""

    @pytest.fixture
    def loggers_uvicorn(self, monkeypatch):
        root = logging.getLogger()
        nombres = ("uvicorn", "uvicorn.error")
        guardado = {
            n: (logging.getLogger(n).handlers, logging.getLogger(n).propagate)
            for n in nombres
        }
        nivel_root, handlers_root = root.level, list(root.handlers)
        monkeypatch.delenv("LOG_LEVEL", raising=False)
        yield
        for n, (handlers, propagate) in guardado.items():
            logging.getLogger(n).handlers = handlers
            logging.getLogger(n).propagate = propagate
        root.setLevel(nivel_root)
        root.handlers[:] = handlers_root

    def _simular_uvicorn_worker(self):
        """Replica UvicornWorker.__init__: comparte la lista de gunicorn."""
        buffer_gunicorn = io.StringIO()
        handlers_gunicorn = [logging.StreamHandler(buffer_gunicorn)]
        uv = logging.getLogger("uvicorn.error")
        uv.handlers = handlers_gunicorn
        uv.propagate = False
        return buffer_gunicorn, handlers_gunicorn

    def test_traceback_de_uvicorn_sale_en_json_redactado(self, monkeypatch, loggers_uvicorn):
        from agent.logging_config import configurar_logging

        buffer_gunicorn, handlers_gunicorn = self._simular_uvicorn_worker()
        monkeypatch.setenv("ENVIRONMENT", "production")
        configurar_logging()
        buffer_root = io.StringIO()
        logging.getLogger().handlers[0].setStream(buffer_root)

        try:
            raise ValueError("fallo con +5215512345678 y foo@bar.com")
        except ValueError:
            logging.getLogger("uvicorn.error").exception("Exception in ASGI application")

        assert buffer_gunicorn.getvalue() == ""
        parsed = json.loads(buffer_root.getvalue().strip())
        assert parsed["logger"] == "uvicorn.error"
        assert "+5215512345678" not in parsed["exception"]
        assert "foo@bar.com" not in parsed["exception"]
        assert "ValueError" in parsed["exception"]
        # No vacía in-place la lista que comparte con gunicorn.error.
        assert len(handlers_gunicorn) == 1

    def test_fuera_de_produccion_no_toca_uvicorn(self, monkeypatch, loggers_uvicorn):
        from agent.logging_config import configurar_logging

        _, handlers_gunicorn = self._simular_uvicorn_worker()
        monkeypatch.setenv("ENVIRONMENT", "development")
        configurar_logging()

        uv = logging.getLogger("uvicorn.error")
        assert uv.handlers is handlers_gunicorn
        assert uv.propagate is False
