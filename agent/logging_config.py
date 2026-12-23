# agent/logging_config.py — Logging estructurado y enmascaramiento de datos sensibles

"""
En producción (ENVIRONMENT=production):
  - Logs en formato JSON (una línea por entrada) para parseo automático en Render/Datadog.
  - Redaction de PII (teléfono, email, tokens) en cualquier registro con nivel INFO o superior,
    incluido el traceback de la excepción (`exception`) y el `stack_info` (`stack`).
  - NO trunca `msg` automáticamente: `truncar_mensaje()` existe como helper,
    pero quien loguee texto del usuario debe llamarlo explícitamente.

En desarrollo:
  - Formato legible (texto plano).
  - Sin redaction (debugging).

Reglas de redaction (solo aplica a nivel INFO o superior, no a DEBUG):
  - Teléfono E.164 (con o sin '+'): 521234567890 → 5212****7890
  - Teléfono con separadores: 407-693-6023 → 407****6023, +52 55 1234 5678 → +52****5678
  - Email: foo@bar.com → fo***@bar.com
  - Bearer / claves API obvias (sk-..., whsec_..., cs_(live|test)_..., xoxb-..., re_...)
  - Claves de Stripe (sk_live_...), Google (AIza..., ya29....), Groq (gsk_...),
    Meta (EAA...) y Replicate (r8_...)
  - Credenciales en la query de una URL: ?key=..., &appid=..., &access_token=...
  - Stripe identifiers de objeto (cus_, sub_, pi_, in_, seti_, ch_)

DEBUG nunca redacta: si necesitás ver PII real para diagnosticar, subí el nivel a DEBUG
con LOG_LEVEL=DEBUG (o ejecutás con ENVIRONMENT distinto de production).
"""

import json
import logging
import os
import re
from datetime import UTC, datetime

# ── Patrones de redaction ────────────────────────────────────────────────────

# Teléfono: 10–15 dígitos con + opcional.
# Lookbehind/forward evitan romper números más largos en los que esto está embebido.
# Cabeza captura el '+' y 2–4 dígitos para preservar el código de país.
_PATRON_TELEFONO = re.compile(r"(?<!\d)(\+?\d{2,4})\d{3,8}(\d{4})(?!\d)")

# Teléfono escrito con separadores, como lo teclea una persona. El patrón de
# arriba solo ve dígitos seguidos. NANP (EEUU): área y central empiezan por
# 2–9, lo que descarta casi cualquier trío de contadores de un log. Los bordes
# admiten cursiva de WhatsApp (_407-..._), viñeta (-407-...) y extensión (x12),
# pero no un tramo interno de un id con guiones.
_PATRON_TELEFONO_NANP = re.compile(
    r"(?<![^\W_])(?<![.+])(?<!\w-)(?:\+?1[ .-]?)?\(?([2-9]\d{2})(?:\)[ .-]?|[ .-])[2-9]\d{2}[ .-]?(\d{4})(?!\d|-\w)"
)
# Internacional: exige '+' y separadores; los 10–15 dígitos se cuentan aparte.
_PATRON_TELEFONO_INTL = re.compile(r"(?<!\w)\+(\d{1,3})(?:[ .-]?\(?\d{1,4}\)?){2,6}(?!\d)")

# Email RFC simplificado.
_PATRON_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-]{1,2})[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")

# Bearer + token (HTTP Authorization).
_PATRON_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-+/=]+")

# Claves API frecuentes: OpenAI/Anthropic (sk-...), Stripe webhook (whsec_...),
# Stripe session/customer/sub/payment-intent/invoice/setup-intent/charge ids,
# Slack (xoxb-...), Resend (re_...), generic xkeysib (Brevo).
# T2.0.B: password de dashboard (dona-<12 hex>) derivado de
# DASHBOARD_PASSWORD_SECRET — debe redactarse de cualquier log.
_PATRON_API_KEY = re.compile(
    r"\b("
    r"sk-[A-Za-z0-9_\-]{16,}"
    r"|sk-ant-[A-Za-z0-9_\-]{16,}"
    r"|whsec_[A-Za-z0-9]{16,}"
    r"|cs_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|(?:cus|sub|pi|in|seti|ch|prod|price|evt)_[A-Za-z0-9]{14,}"
    r"|xox[abps]-[A-Za-z0-9-]{10,}"
    r"|re_[A-Za-z0-9_\-]{16,}"
    r"|xkeysib-[A-Za-z0-9]{16,}"
    r"|dona-[a-f0-9]{12}"
    r"|(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|AIza[A-Za-z0-9_\-]{30,}"
    r"|ya29\.[A-Za-z0-9_\-]{20,}"
    r"|gsk_[A-Za-z0-9]{20,}"
    r"|EAA[A-Za-z0-9]{40,}"
    r"|r8_[A-Za-z0-9]{30,}"
    r")\b"
)

# Credencial en la query de una URL. httpx incluye la URL completa en el mensaje
# de HTTPStatusError, y Gemini, Maps, NewsAPI y OpenWeather la llevan ahí.
_PATRON_QUERY_SECRETA = re.compile(
    r"(?i)([?&](?:key|api_?key|appid|token|access_token|refresh_token|client_secret)=)[^&\s\"'<>]+"
)

# Token de /webhook/inbound/<token>: base64url(nonce|telefono).hmac_sha256_hex.
# Es credencial sin expiración y lleva el teléfono en base64; el middleware
# de main.py loguea la ruta en INFO en cada request.
# El lookbehind ancla al inicio del tramo: sin él, un "a-a-a-..." largo
# reintenta desde cada guion y el coste se vuelve cuadrático.
_PATRON_TOKEN_INBOUND = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{16,}\.[a-f0-9]{64}(?![a-f0-9])")


def enmascarar_telefono(texto: str) -> str:
    """Enmascara teléfonos, seguidos (521234567890 → 5212****7890) o con
    separadores (407-693-6023 → 407****6023)."""
    texto = _PATRON_TELEFONO.sub(r"\1****\2", texto)
    texto = _PATRON_TELEFONO_NANP.sub(r"\1****\2", texto)
    return _PATRON_TELEFONO_INTL.sub(_enmascarar_internacional, texto)


def _enmascarar_internacional(match: re.Match) -> str:
    # El patrón también absorbe los números que sigan al teléfono ("+52 55 1234
    # 5678 2026-12-24"). Se corta en el último grupo que quepa en 15 dígitos: si
    # se descartara el match entero, el teléfono saldría completo.
    texto = match.group()
    digitos, fin = "", 0
    for grupo in re.finditer(r"\d+", texto):
        if len(digitos) + len(grupo.group()) > 15:
            break
        digitos += grupo.group()
        fin = grupo.end()
    else:
        fin = len(texto)
    if len(digitos) < 10:
        return texto
    return f"+{match.group(1)}****{digitos[-4:]}{texto[fin:]}"


def _enmascarar_email(match: re.Match) -> str:
    cabeza, dominio = match.group(1), match.group(2)
    return f"{cabeza}***@{dominio}"


def redactar_pii(texto: str) -> str:
    """
    Aplica todos los patrones de redaction sobre `texto` y retorna el resultado.
    Idempotente: aplicarla dos veces no rompe nada.
    """
    if not texto:
        return texto
    # Orden importa: primero los tokens (que contienen dígitos largos, podrían
    # ser confundidos con teléfonos), después email, después teléfono.
    texto = _PATRON_TOKEN_INBOUND.sub("[REDACTED_TOKEN]", texto)
    texto = _PATRON_QUERY_SECRETA.sub(r"\1[REDACTED]", texto)
    texto = _PATRON_API_KEY.sub("[REDACTED_KEY]", texto)
    texto = _PATRON_BEARER.sub("Bearer [REDACTED]", texto)
    texto = _PATRON_EMAIL.sub(_enmascarar_email, texto)
    texto = enmascarar_telefono(texto)
    return texto


def truncar_mensaje(texto: str, max_len: int = 40) -> str:
    """Trunca texto largo para logs."""
    if len(texto) <= max_len:
        return texto
    return texto[:max_len] + "..."


# ── JSON Formatter para producción ───────────────────────────────────────────

class JsonFormatter(logging.Formatter):
    """Formatea logs como JSON de una línea para parsing en servicios de monitoreo.

    Aplica redaction de PII solo a niveles INFO o superior. DEBUG queda
    intacto para que sea posible diagnosticar problemas con datos reales
    bajándolo el nivel.
    """

    def format(self, record: logging.LogRecord) -> str:
        debe_redactar = record.levelno >= logging.INFO
        mensaje_raw = record.getMessage()
        mensaje = redactar_pii(mensaje_raw) if debe_redactar else mensaje_raw

        entry = {
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "level": record.levelname,
            "logger": record.name,
            "msg": mensaje,
        }
        if record.exc_info and record.exc_info[0]:
            # El traceback conserva su estructura (frames, líneas, tipo de
            # excepción), pero el mensaje de la excepción y su cadena
            # (__cause__/__context__) suelen llevar PII: f"teléfono {tel}
            # inválido", URLs de httpx con tokens, etc. Se redacta igual que
            # `msg`. En DEBUG queda intacto.
            texto_exc = self.formatException(record.exc_info)
            entry["exception"] = redactar_pii(texto_exc) if debe_redactar else texto_exc
        if record.stack_info:
            # `logger.x(..., stack_info=True)`: antes se descartaba en
            # silencio. Mismo criterio de redaction que el traceback.
            texto_stack = self.formatStack(record.stack_info)
            entry["stack"] = redactar_pii(texto_stack) if debe_redactar else texto_stack

        # Campos extra estándar usados por el middleware de main.py.
        for key in ("request_id", "telefono", "ruta", "duracion_ms", "status_code"):
            val = getattr(record, key, None)
            if val is not None:
                if debe_redactar and key == "telefono":
                    val = enmascarar_telefono(str(val))
                entry[key] = val
        return json.dumps(entry, ensure_ascii=False)


# ── Configuración ────────────────────────────────────────────────────────────

def configurar_logging():
    """
    Configura el logging según el entorno.
    Llamar UNA vez al inicio de la aplicación (antes de cualquier logger).

    Variables de entorno:
      - ENVIRONMENT=production → JsonFormatter + redaction en INFO+.
      - LOG_LEVEL=DEBUG → fuerza nivel DEBUG (sin redaction, útil para diagnóstico).
    """
    # Fail-closed (C8): JSON + redaction de PII salvo dev/test EXPLÍCITOS.
    # Antes, un typo en ENVIRONMENT apagaba la redacción en silencio.
    from agent.entorno import es_entorno_estricto
    es_produccion = es_entorno_estricto()

    # LOG_LEVEL puede sobrescribir el nivel default. Útil para activar DEBUG
    # temporal en producción sin redeploy si se hace via env var.
    nivel_override = os.getenv("LOG_LEVEL", "").upper().strip()
    if nivel_override in ("DEBUG", "INFO", "WARNING", "ERROR"):
        nivel = getattr(logging, nivel_override)
    else:
        nivel = logging.INFO if es_produccion else logging.DEBUG

    root = logging.getLogger()
    root.setLevel(nivel)

    # Limpiar handlers existentes.
    root.handlers.clear()

    handler = logging.StreamHandler()
    handler.setLevel(nivel)

    if es_produccion:
        handler.setFormatter(JsonFormatter())
    else:
        # Formato legible para desarrollo.
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
            datefmt="%H:%M:%S",
        ))

    root.addHandler(handler)

    if es_produccion:
        # Los tracebacks de requests no manejados los emite uvicorn por
        # "uvicorn.error" ("Exception in ASGI application"). Con gunicorn +
        # UvicornWorker ese logger trae los handlers de gunicorn y
        # propagate=False (con uvicorn directo, idem en "uvicorn" vía su
        # dictConfig), así que nunca pasaban por el JsonFormatter: traceback
        # crudo, con PII, en stderr. Se reencaminan al root.
        # Lista NUEVA, no .clear(): UvicornWorker asigna la MISMA lista que
        # gunicorn.error; vaciarla in-place dejaría mudo a gunicorn.
        for nombre in ("uvicorn", "uvicorn.error"):
            logger_uv = logging.getLogger(nombre)
            logger_uv.handlers = []
            logger_uv.propagate = True

    # Silenciar loggers ruidosos en producción.
    if es_produccion:
        for noisy in ("httpx", "httpcore", "uvicorn.access", "sqlalchemy.engine"):
            logging.getLogger(noisy).setLevel(logging.WARNING)
