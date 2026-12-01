"""Tests de la política de entregables compartibles (F27).

Política pura: sin red, sin DB, sin proveedores. Cubre el flag, la validación
fail-closed, la detección de contenido sensible, la huella de aprobación, la
reducción/ampliación de alcance, el vencimiento, el texto para la app y el
aislamiento de imports (no está cableada a nada).
"""

from __future__ import annotations

import ast
import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agent.autonomia.politica import TIPOS_SIEMPRE_HUMANOS
from agent.entregables import politica as p
from agent.entregables.politica import Compartido, Entregable

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "agent" / "entregables"


def _entregable(**cambios) -> Entregable:
    base = Entregable(
        id="ent_123",
        tipo="documento",
        titulo="Propuesta para Café Luna",
        contenido="Plan de contenidos de diciembre. Contacto: ventas@cafeluna.com, +1 305 555 0199.",
    )
    return dataclasses.replace(base, **cambios)


PRIVADO = Compartido(visibilidad="privado")
ENLACE = Compartido(visibilidad="enlace")
DOS = Compartido(visibilidad="destinatarios", destinatarios=("ana@ejemplo.com", "luis@ejemplo.com"))


# ── Flag ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["true", "1", "yes", "on", " TRUE ", "On"])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", valor)
    assert p.entregables_habilitados() is True


@pytest.mark.parametrize("valor", ["", "false", "0", "no", "off", "verdadero", "2"])
def test_flag_apagado(monkeypatch, valor):
    monkeypatch.setenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", valor)
    assert p.entregables_habilitados() is False


def test_flag_ausente_es_apagado(monkeypatch):
    monkeypatch.delenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", raising=False)
    assert p.entregables_habilitados() is False


def test_flag_se_lee_en_cada_llamada(monkeypatch):
    monkeypatch.setenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", "true")
    assert p.decidir_compartir(_entregable(), PRIVADO).accion == p.ACCION_PERMITIR
    monkeypatch.setenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", "false")
    assert p.decidir_compartir(_entregable(), PRIVADO).razon == p.RAZON_FLAG_APAGADO


@pytest.mark.parametrize("compartido", [PRIVADO, ENLACE, DOS])
def test_flag_apagado_bloquea_todo(monkeypatch, compartido):
    monkeypatch.delenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", raising=False)
    decision = p.decidir_compartir(_entregable(), compartido)
    assert decision.accion == p.ACCION_BLOQUEAR
    assert decision.razon == p.RAZON_FLAG_APAGADO
    assert decision.huella is None


def test_flag_explicito_ignora_entorno(monkeypatch):
    monkeypatch.setenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED", "true")
    assert p.decidir_compartir(_entregable(), ENLACE, flag=False).razon == p.RAZON_FLAG_APAGADO
    monkeypatch.delenv("DONA_ENTREGABLES_COMPARTIBLES_ENABLED")
    assert p.decidir_compartir(_entregable(), ENLACE, flag=True).accion == p.ACCION_PEDIR_APROBACION


# ── Validación del entregable ────────────────────────────────────────────


@pytest.mark.parametrize("tipo", sorted(p.TIPOS_ENTREGABLE))
def test_tipos_validos(tipo):
    assert p.validar_entregable(_entregable(tipo=tipo)) == ()


@pytest.mark.parametrize(
    ("cambios", "error"),
    [
        ({"tipo": "video"}, "tipo_invalido"),
        ({"tipo": "Documento"}, "tipo_invalido"),
        ({"tipo": None}, "tipo_invalido"),
        ({"id": ""}, "id_invalido"),
        ({"id": "a b"}, "id_invalido"),
        ({"id": "../etc"}, "id_invalido"),
        ({"id": "x" * 65}, "id_invalido"),
        ({"id": 123}, "id_invalido"),
        ({"id": "abc\n"}, "id_invalido"),  # `$` aceptaba salto final
        ({"titulo": ""}, "titulo_vacio"),
        ({"titulo": "   "}, "titulo_vacio"),
        ({"titulo": None}, "titulo_vacio"),
        ({"titulo": "x" * 121}, "titulo_largo"),
        ({"titulo": "Línea 1\nLínea 2"}, "titulo_multilinea"),
        ({"contenido": None}, "contenido_no_texto"),
        ({"contenido": b"bytes"}, "contenido_no_texto"),
        ({"contenido": "x" * (p.LARGO_MAXIMO_CONTENIDO + 1)}, "contenido_largo"),
    ],
)
def test_entregable_invalido(cambios, error):
    assert error in p.validar_entregable(_entregable(**cambios))


def test_entregable_limites_exactos_son_validos():
    assert (
        p.validar_entregable(
            _entregable(id="x" * 64, titulo="t" * 120, contenido="c" * p.LARGO_MAXIMO_CONTENIDO)
        )
        == ()
    )


def test_contenido_vacio_es_valido():
    assert p.validar_entregable(_entregable(contenido="")) == ()


def test_entregable_invalido_bloquea_con_errores():
    decision = p.decidir_compartir(_entregable(tipo="video", titulo=""), ENLACE, flag=True)
    assert decision.accion == p.ACCION_BLOQUEAR
    assert decision.razon == p.RAZON_ENTREGABLE_INVALIDO
    assert set(decision.errores) == {"tipo_invalido", "titulo_vacio"}


# ── Validación del compartido ────────────────────────────────────────────


@pytest.mark.parametrize(
    "compartido",
    [
        PRIVADO,
        ENLACE,
        DOS,
        Compartido(visibilidad="enlace", vencimiento_dias=1),
        Compartido(visibilidad="enlace", vencimiento_dias=30),
        Compartido(visibilidad="destinatarios", destinatarios=("a@b.co",), permiso="comentar"),
        Compartido(
            visibilidad="destinatarios", destinatarios=tuple(f"u{i}@ejemplo.com" for i in range(20))
        ),
        Compartido(visibilidad="destinatarios", destinatarios=("  Ana@Ejemplo.COM ",)),
    ],
)
def test_compartidos_validos(compartido):
    assert p.validar_compartido(compartido) == ()


@pytest.mark.parametrize(
    ("compartido", "error"),
    [
        (Compartido(visibilidad="publico"), "visibilidad_invalida"),
        (Compartido(visibilidad="Enlace"), "visibilidad_invalida"),
        (Compartido(visibilidad=""), "visibilidad_invalida"),
        (Compartido(visibilidad=None), "visibilidad_invalida"),
        (Compartido(visibilidad="privado", destinatarios=("a@b.co",)), "destinatarios_en_privado"),
        (Compartido(visibilidad="privado", vencimiento_dias=7), "vencimiento_en_privado"),
        (Compartido(visibilidad="privado", permiso="comentar"), "permiso_en_privado"),
        (Compartido(visibilidad="enlace", destinatarios=("a@b.co",)), "destinatarios_en_enlace"),
        (Compartido(visibilidad="enlace", permiso="comentar"), "enlace_solo_lectura"),
        (Compartido(visibilidad="enlace", permiso="editar"), "permiso_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias=0), "vencimiento_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias=31), "vencimiento_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias=-1), "vencimiento_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias=7.0), "vencimiento_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias="7"), "vencimiento_invalido"),
        (Compartido(visibilidad="enlace", vencimiento_dias=True), "vencimiento_invalido"),
        (Compartido(visibilidad="destinatarios"), "sin_destinatarios"),
        (
            Compartido(
                visibilidad="destinatarios",
                destinatarios=tuple(f"u{i}@ejemplo.com" for i in range(21)),
            ),
            "demasiados_destinatarios",
        ),
        (
            Compartido(visibilidad="destinatarios", destinatarios=("no-es-correo",)),
            "destinatario_invalido",
        ),
        (Compartido(visibilidad="destinatarios", destinatarios=("a@b",)), "destinatario_invalido"),
        (
            Compartido(visibilidad="destinatarios", destinatarios=("a b@c.com",)),
            "destinatario_invalido",
        ),
        (Compartido(visibilidad="destinatarios", destinatarios=(None,)), "destinatario_invalido"),
        (Compartido(visibilidad="destinatarios", destinatarios=("",)), "destinatario_invalido"),
        (
            Compartido(
                visibilidad="destinatarios", destinatarios=("ana@ejemplo.com", "ANA@ejemplo.com ")
            ),
            "destinatario_duplicado",
        ),
        (
            Compartido(visibilidad="destinatarios", destinatarios=["a@b.co"]),
            "destinatarios_no_tupla",
        ),
        (Compartido(visibilidad="destinatarios", destinatarios="a@b.co"), "destinatarios_no_tupla"),
        (
            Compartido(visibilidad="destinatarios", destinatarios=("a@b.co",), permiso="editar"),
            "permiso_invalido",
        ),
    ],
)
def test_compartido_invalido(compartido, error):
    assert error in p.validar_compartido(compartido)


def test_compartido_invalido_bloquea_sin_huella():
    decision = p.decidir_compartir(
        _entregable(), Compartido(visibilidad="enlace", permiso="comentar"), flag=True
    )
    assert decision.accion == p.ACCION_BLOQUEAR
    assert decision.razon == p.RAZON_COMPARTIDO_INVALIDO
    assert decision.errores == ("enlace_solo_lectura",)
    assert decision.huella is None


def test_normalizar_ordena_minusculas_y_pone_vencimiento():
    c = Compartido(
        visibilidad="destinatarios", destinatarios=(" Luis@Ejemplo.com", "ana@ejemplo.com")
    )
    n = p.normalizar_compartido(c)
    assert n.destinatarios == ("ana@ejemplo.com", "luis@ejemplo.com")
    assert n.vencimiento_dias == p.VENCIMIENTO_DEFECTO_DIAS


def test_normalizar_privado_sin_cambios():
    assert p.normalizar_compartido(PRIVADO) == PRIVADO


def test_normalizar_invalido_lanza():
    with pytest.raises(ValueError, match="enlace_solo_lectura"):
        p.normalizar_compartido(Compartido(visibilidad="enlace", permiso="comentar"))


def test_vencimiento_defecto_y_maximo():
    assert p.VENCIMIENTO_DEFECTO_DIAS == 7
    assert p.VENCIMIENTO_MAXIMO_DIAS == 30


# ── Contenido sensible ───────────────────────────────────────────────────


# Los fixtures con forma de secreto se arman por concatenación: ningún literal
# del archivo parece una clave real (push protection de GitHub y gitleaks).
@pytest.mark.parametrize(
    ("texto", "hallazgo"),
    [
        ("Paga con 4111 1111 1111 1111 antes del viernes", "tarjeta"),
        ("Tarjeta 4111-1111-1111-1111", "tarjeta"),
        ("5555555555554444", "tarjeta"),
        ("Amex 378282246310005", "tarjeta"),
        ("Discover 6011111111111117", "tarjeta"),
        ("Mastercard 2223003122003222", "tarjeta"),
        ("SSN: 123-45-6789", "ssn"),
        ("clave " + "sk-" + "ant-api03-" + "x" * 24, "secreto"),
        ("OPENAI=" + "sk-" + "proj" + "0" * 20, "secreto"),
        ("sk" + "_live_" + "X" * 24, "secreto"),
        ("rk" + "_test_" + "Y" * 20, "secreto"),
        ("whsec" + "_" + "Z" * 20, "secreto"),
        ("AKIA" + "Q" * 16, "secreto"),
        ("ghp_" + "a" * 36, "secreto"),
        ("xox" + "b-" + "1" * 12, "secreto"),
        ("AIza" + "B" * 35, "secreto"),
        ("Authorization: Bearer " + "e" * 32, "secreto"),
        # Por concatenación: gitleaks (regla private-key) marca el literal.
        ("-----BEGIN " + "PRIVATE KEY-----\nMIIE...", "clave_privada"),
        ("-----BEGIN RSA " + "PRIVATE KEY-----", "clave_privada"),
        ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "clave_privada"),
        ("Contraseña: Luna2026!", "contrasena"),
        ("contrasena=abc123", "contrasena"),
        ("password: hunter2", "contrasena"),
        ("Clave de acceso: 9988", "contrasena"),
        ("PIN = 4321", "contrasena"),
    ],
)
def test_detecta_sensibles(texto, hallazgo):
    assert hallazgo in p.revisar_contenido(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "Contacto: ventas@cafeluna.com, +1 305 555 0199, (305) 555-0199",
        "Pedido 4821903377 entregado",
        "Pedido 1234567812345670",  # pasa Luhn pero no empieza como tarjeta
        "4111 1111 1111 1112",  # no pasa Luhn
        "123-45-67890",  # no es SSN
        "000-12-3456",  # SSN inválido
        "666-12-3456",
        "La clave del éxito: constancia.",
        "sk-corto",
        "pk" + "_live_" + "P" * 20,  # Stripe publicable, no secreta
        "Bearer corto",
        "Tienda abierta de 9 a 18, total 1,234.56 USD",
        "IBAN y facturación en la app",
    ],
)
def test_no_marca_falsos_positivos(texto):
    assert p.revisar_contenido(texto) == ()


@pytest.mark.parametrize(
    "texto",
    [
        "Tarjeta 4111 1111 1111 1111 123",  # con CVV
        "4111 1111 1111 1111 1227",  # con vencimiento
        "4111-1111-1111-1111 12 27",
        "4111-1111-1111-1111-",
        "CVV 123 4111 1111 1111 1111",
        "Amex 3782 822463 10005 4321",
    ],
)
def test_detecta_tarjeta_pegada_a_otros_numeros(texto):
    assert "tarjeta" in p.revisar_contenido(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Precios: 30 45 60 120 300 450 600 750 900 1200",
        "Tel 305 555 0199 305 555 0188",
        "Pedido 1234 5678 1234 5670 1",  # pasa Luhn pero empieza por 1
        "4111 1111 1111 1112 123",  # no pasa Luhn
    ],
)
def test_tarjeta_agrupada_sin_falsos_positivos(texto):
    assert "tarjeta" not in p.revisar_contenido(texto)


def test_revisar_no_texto_devuelve_vacio():
    assert p.revisar_contenido(None) == ()
    assert p.revisar_contenido(123) == ()


def test_hallazgos_ordenados_y_sin_repetir():
    texto = "4111111111111111 y 5555555555554444, password: x, SSN 123-45-6789"
    assert p.revisar_contenido(texto) == ("contrasena", "ssn", "tarjeta")


@pytest.mark.parametrize("compartido", [ENLACE, DOS])
def test_contenido_sensible_bloquea_fuera_del_dueno(compartido):
    e = _entregable(contenido="Datos de pago: 4111 1111 1111 1111")
    decision = p.decidir_compartir(e, compartido, flag=True)
    assert decision.accion == p.ACCION_BLOQUEAR
    assert decision.razon == p.RAZON_CONTENIDO_SENSIBLE
    assert decision.hallazgos == ("tarjeta",)
    assert decision.huella is None


def test_titulo_sensible_tambien_bloquea():
    e = _entregable(titulo="Accesos: password: hunter2")
    decision = p.decidir_compartir(e, ENLACE, flag=True)
    assert decision.razon == p.RAZON_CONTENIDO_SENSIBLE
    assert decision.hallazgos == ("contrasena",)


def test_hallazgos_de_titulo_y_contenido_se_unen():
    e = _entregable(titulo="SSN 123-45-6789", contenido="password: x y 123-45-6789")
    assert p.decidir_compartir(e, ENLACE, flag=True).hallazgos == ("contrasena", "ssn")


def test_privado_con_contenido_sensible_se_permite():
    """Solo lo ve el dueño: no hay exposición a terceros."""
    e = _entregable(contenido="password: hunter2")
    decision = p.decidir_compartir(e, PRIVADO, flag=True)
    assert decision.accion == p.ACCION_PERMITIR
    assert decision.razon == p.RAZON_SOLO_DUENO


# ── Decisión de compartir ────────────────────────────────────────────────


def test_privado_permite():
    decision = p.decidir_compartir(_entregable(), PRIVADO, flag=True)
    assert decision == p.DecisionCompartir(p.ACCION_PERMITIR, p.RAZON_SOLO_DUENO)


@pytest.mark.parametrize("compartido", [ENLACE, DOS])
def test_fuera_del_dueno_siempre_pide_aprobacion(compartido):
    decision = p.decidir_compartir(_entregable(), compartido, flag=True)
    assert decision.accion == p.ACCION_PEDIR_APROBACION
    assert decision.razon == p.RAZON_SIEMPRE_HUMANO
    assert decision.huella == p.huella_compartido(_entregable(), compartido)


@pytest.mark.parametrize("nivel", ["1", "2", "3", "4"])
def test_autonomia_no_cambia_nada(monkeypatch, nivel):
    """Ni con F1 encendido ni con L4: compartir con terceros es humano."""
    monkeypatch.setenv("DONA_AUTONOMY_ENABLED", "true")
    monkeypatch.setenv("DONA_AUTONOMY_LEVEL", nivel)
    assert p.decidir_compartir(_entregable(), ENLACE, flag=True).accion == p.ACCION_PEDIR_APROBACION


def test_coherente_con_f1_envio_tercero_siempre_humano():
    assert "envio_tercero" in TIPOS_SIEMPRE_HUMANOS


def test_contacto_publico_no_bloquea():
    """Correos y teléfonos de una página de negocio son legítimos."""
    assert p.decidir_compartir(_entregable(), ENLACE, flag=True).accion == p.ACCION_PEDIR_APROBACION


def test_decision_es_inmutable():
    decision = p.decidir_compartir(_entregable(), ENLACE, flag=True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        decision.accion = p.ACCION_PERMITIR


# ── Huella y aprobación ──────────────────────────────────────────────────


def test_huella_es_sha256_estable():
    h = p.huella_compartido(_entregable(), DOS)
    assert len(h) == 64 and int(h, 16) >= 0
    assert h == p.huella_compartido(_entregable(), DOS)


def test_huella_no_depende_de_orden_ni_mayusculas_de_correos():
    a = Compartido(
        visibilidad="destinatarios", destinatarios=("ana@ejemplo.com", "luis@ejemplo.com")
    )
    b = Compartido(
        visibilidad="destinatarios", destinatarios=(" LUIS@ejemplo.com", "Ana@Ejemplo.com")
    )
    assert p.huella_compartido(_entregable(), a) == p.huella_compartido(_entregable(), b)


def test_huella_vencimiento_defecto_igual_a_explicito():
    explicito = Compartido(visibilidad="enlace", vencimiento_dias=p.VENCIMIENTO_DEFECTO_DIAS)
    assert p.huella_compartido(_entregable(), ENLACE) == p.huella_compartido(
        _entregable(), explicito
    )


@pytest.mark.parametrize(
    ("entregable", "compartido"),
    [
        (_entregable(contenido="Otro contenido"), DOS),
        (_entregable(titulo="Otro título"), DOS),
        (_entregable(tipo="hoja"), DOS),
        (_entregable(id="ent_999"), DOS),
        (
            _entregable(),
            Compartido(visibilidad="destinatarios", destinatarios=("ana@ejemplo.com",)),
        ),
        (
            _entregable(),
            Compartido(
                visibilidad="destinatarios", destinatarios=DOS.destinatarios, permiso="comentar"
            ),
        ),
        (
            _entregable(),
            Compartido(
                visibilidad="destinatarios", destinatarios=DOS.destinatarios, vencimiento_dias=8
            ),
        ),
        (_entregable(), ENLACE),
    ],
)
def test_cualquier_cambio_invalida_la_aprobacion(entregable, compartido):
    aprobada = p.huella_compartido(_entregable(), DOS)
    assert p.aprobacion_vigente(aprobada, _entregable(), DOS) is True
    assert p.aprobacion_vigente(aprobada, entregable, compartido) is False


def test_espacios_del_titulo_no_cambian_la_huella():
    assert p.huella_compartido(_entregable(titulo="  Hola  "), ENLACE) == p.huella_compartido(
        _entregable(titulo="Hola"), ENLACE
    )


@pytest.mark.parametrize("huella", ["", None, 123, "0" * 64])
def test_aprobacion_con_huella_mala_no_vale(huella):
    assert p.aprobacion_vigente(huella, _entregable(), DOS) is False


def test_aprobacion_con_entregable_invalido_no_vale():
    aprobada = p.huella_compartido(_entregable(), DOS)
    assert p.aprobacion_vigente(aprobada, _entregable(tipo="video"), DOS) is False
    assert (
        p.aprobacion_vigente(
            aprobada, _entregable(), Compartido(visibilidad="enlace", permiso="comentar")
        )
        is False
    )


def test_huella_invalida_lanza():
    with pytest.raises(ValueError, match="tipo_invalido"):
        p.huella_compartido(_entregable(tipo="video"), DOS)
    with pytest.raises(ValueError, match="sin_destinatarios"):
        p.huella_compartido(_entregable(), Compartido(visibilidad="destinatarios"))


# ── Cambios de alcance ───────────────────────────────────────────────────

UNO = Compartido(visibilidad="destinatarios", destinatarios=("ana@ejemplo.com",))
DOS_COMENTAN = Compartido(
    visibilidad="destinatarios", destinatarios=DOS.destinatarios, permiso="comentar"
)


@pytest.mark.parametrize(
    ("actual", "nuevo"),
    [
        (ENLACE, PRIVADO),
        (DOS, PRIVADO),
        (DOS_COMENTAN, PRIVADO),
        (DOS, UNO),
        (DOS_COMENTAN, DOS),
        (DOS_COMENTAN, UNO),
        (PRIVADO, PRIVADO),  # pasar a privado nunca expone nada
    ],
)
def test_reducciones(actual, nuevo):
    assert p.reduce_alcance(actual, nuevo) is True


@pytest.mark.parametrize(
    ("actual", "nuevo"),
    [
        (PRIVADO, ENLACE),
        (PRIVADO, DOS),
        (DOS, ENLACE),
        (UNO, DOS),
        (DOS, DOS_COMENTAN),
        (DOS, Compartido(visibilidad="destinatarios", destinatarios=("otra@ejemplo.com",))),
        # `enlace` → `destinatarios` da acceso identificado a correos que nadie
        # aprobó: no es reducción, aunque el permiso sea solo ver.
        (ENLACE, DOS),
        (ENLACE, UNO),
        (ENLACE, DOS_COMENTAN),
        (
            ENLACE,
            Compartido(
                visibilidad="destinatarios", destinatarios=UNO.destinatarios, vencimiento_dias=30
            ),
        ),
        (ENLACE, Compartido(visibilidad="enlace", vencimiento_dias=30)),
        # Acortar el vencimiento también pide aprobación.
        (ENLACE, Compartido(visibilidad="enlace", vencimiento_dias=1)),
        (ENLACE, ENLACE),  # sin cambios
        (DOS, DOS),
    ],
)
def test_no_reducciones(actual, nuevo):
    assert p.reduce_alcance(actual, nuevo) is False


def test_reduccion_con_compartido_invalido_es_falso():
    assert p.reduce_alcance(DOS, Compartido(visibilidad="privado", vencimiento_dias=3)) is False
    assert p.reduce_alcance(Compartido(visibilidad="raro"), DOS) is False


@pytest.mark.parametrize(
    "actual",
    [
        Compartido(visibilidad="raro"),
        Compartido(visibilidad="enlace", vencimiento_dias=60),  # límite anterior
        Compartido(
            visibilidad="destinatarios",
            destinatarios=tuple(f"u{i}@ejemplo.com" for i in range(25)),
        ),
    ],
)
@pytest.mark.parametrize("flag", [True, False])
def test_revocar_compartido_invalido_nunca_se_bloquea(actual, flag):
    """Un compartido guardado con reglas anteriores debe poder revocarse,
    también con el flag apagado (interruptor de emergencia)."""
    assert p.reduce_alcance(actual, PRIVADO) is True
    decision = p.decidir_cambio(_entregable(), actual, PRIVADO, flag=flag)
    assert decision.accion == p.ACCION_PERMITIR
    assert decision.razon == p.RAZON_REDUCE_ALCANCE


def test_enlace_a_destinatarios_nuevos_pide_aprobacion():
    nuevo = Compartido(visibilidad="destinatarios", destinatarios=("tercero@ejemplo.com",))
    decision = p.decidir_cambio(_entregable(), ENLACE, nuevo, flag=True)
    assert decision.accion == p.ACCION_PEDIR_APROBACION
    assert decision.razon == p.RAZON_CAMBIO_REQUIERE_APROBACION
    assert decision.huella == p.huella_compartido(_entregable(), nuevo)
    apagado = p.decidir_cambio(_entregable(), ENLACE, nuevo, flag=False)
    assert apagado.accion == p.ACCION_BLOQUEAR


@pytest.mark.parametrize("flag", [True, False])
def test_revocar_nunca_se_bloquea(flag):
    decision = p.decidir_cambio(_entregable(), ENLACE, PRIVADO, flag=flag)
    assert decision.accion == p.ACCION_PERMITIR
    assert decision.razon == p.RAZON_REDUCE_ALCANCE


def test_revocar_con_contenido_sensible_se_permite():
    e = _entregable(contenido="password: hunter2")
    assert p.decidir_cambio(e, DOS, UNO, flag=True).razon == p.RAZON_REDUCE_ALCANCE


def test_ampliar_pide_aprobacion_nueva_con_huella():
    decision = p.decidir_cambio(_entregable(), DOS, ENLACE, flag=True)
    assert decision.accion == p.ACCION_PEDIR_APROBACION
    assert decision.razon == p.RAZON_CAMBIO_REQUIERE_APROBACION
    assert decision.huella == p.huella_compartido(_entregable(), ENLACE)


def test_ampliar_con_flag_apagado_se_bloquea():
    assert p.decidir_cambio(_entregable(), DOS, ENLACE, flag=False).razon == p.RAZON_FLAG_APAGADO


def test_ampliar_con_contenido_sensible_se_bloquea():
    e = _entregable(contenido="SSN 123-45-6789")
    decision = p.decidir_cambio(e, DOS, ENLACE, flag=True)
    assert decision.razon == p.RAZON_CONTENIDO_SENSIBLE


def test_cambio_a_invalido_se_bloquea():
    decision = p.decidir_cambio(
        _entregable(), DOS, Compartido(visibilidad="enlace", permiso="comentar"), flag=True
    )
    assert decision.razon == p.RAZON_COMPARTIDO_INVALIDO


def test_sin_cambios_pide_aprobacion():
    assert (
        p.decidir_cambio(_entregable(), ENLACE, ENLACE, flag=True).accion
        == p.ACCION_PEDIR_APROBACION
    )


# ── Vencimiento ──────────────────────────────────────────────────────────

APROBADO = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)


def test_vencimiento_por_defecto():
    assert p.calcular_vencimiento(APROBADO, ENLACE) == APROBADO + timedelta(days=7)


def test_vencimiento_explicito():
    c = Compartido(visibilidad="destinatarios", destinatarios=("a@b.co",), vencimiento_dias=30)
    assert p.calcular_vencimiento(APROBADO, c) == APROBADO + timedelta(days=30)


def test_privado_no_vence():
    assert p.calcular_vencimiento(APROBADO, PRIVADO) is None


def test_vencimiento_naive_lanza():
    with pytest.raises(ValueError, match="zona horaria"):
        p.calcular_vencimiento(datetime(2026, 11, 30, 15, 0), ENLACE)


def test_vencimiento_invalido_lanza():
    with pytest.raises(ValueError):
        p.calcular_vencimiento(APROBADO, Compartido(visibilidad="enlace", vencimiento_dias=90))


def test_acceso_vigente_antes_y_despues():
    vence = p.calcular_vencimiento(APROBADO, ENLACE)
    assert p.acceso_externo_vigente(APROBADO + timedelta(days=6, hours=23), vence) is True
    assert p.acceso_externo_vigente(vence, vence) is False
    assert p.acceso_externo_vigente(vence + timedelta(seconds=1), vence) is False


def test_acceso_revocado_no_vale():
    vence = p.calcular_vencimiento(APROBADO, ENLACE)
    assert p.acceso_externo_vigente(APROBADO, vence, revocado=True) is False


def test_acceso_sin_vencimiento_no_vale():
    assert p.acceso_externo_vigente(APROBADO, None) is False


def test_acceso_con_zonas_distintas():
    from zoneinfo import ZoneInfo

    vence = p.calcular_vencimiento(APROBADO, ENLACE)
    ahora_ny = (vence - timedelta(minutes=1)).astimezone(ZoneInfo("America/New_York"))
    assert p.acceso_externo_vigente(ahora_ny, vence) is True


def test_acceso_naive_lanza():
    vence = p.calcular_vencimiento(APROBADO, ENLACE)
    with pytest.raises(ValueError):
        p.acceso_externo_vigente(datetime(2026, 12, 1), vence)


# ── Texto para la app ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("compartido", "texto"),
    [
        (PRIVADO, "Solo tú lo ves."),
        (ENLACE, "Cualquiera con el enlace puede verlo, sin comentar. Vence en 7 días."),
        (
            Compartido(visibilidad="enlace", vencimiento_dias=1),
            "Cualquiera con el enlace puede verlo, sin comentar. Vence en 1 día.",
        ),
        (DOS, "Lo ven 2 personas, solo lectura. Vence en 7 días."),
        (DOS_COMENTAN, "Lo ven 2 personas, pueden comentar. Vence en 7 días."),
        (UNO, "Lo ve 1 persona, solo lectura. Vence en 7 días."),
        (
            Compartido(
                visibilidad="destinatarios",
                destinatarios=("a@b.co",),
                permiso="comentar",
                vencimiento_dias=30,
            ),
            "Lo ve 1 persona, puede comentar. Vence en 30 días.",
        ),
    ],
)
def test_describir(compartido, texto):
    assert p.describir_compartido(compartido) == texto


def test_describir_no_muestra_correos():
    assert "@" not in p.describir_compartido(DOS)


def test_describir_invalido_lanza():
    with pytest.raises(ValueError):
        p.describir_compartido(Compartido(visibilidad="publico"))


# ── Aislamiento: política pura, sin cablear ──────────────────────────────

_PROHIBIDOS = (
    "agent.main",
    "agent.brain",
    "agent.storage",
    "agent.google_drive",
    "agent.envio_gate",
    "agent.billing",
    "agent.providers",
    "agent.memory",
    "agent.scheduler",
    "agent.crypto",
    "agent.canales",
    "httpx",
    "sqlalchemy",
    "boto3",
    "aioboto3",
)


def _imports(ruta: Path) -> set[str]:
    nombres: set[str] = set()
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.add(nodo.module)
    return nombres


@pytest.mark.parametrize("ruta", sorted(MODULO.glob("*.py")), ids=lambda r: r.name)
def test_modulo_no_importa_superficies_con_efecto(ruta):
    for nombre in _imports(ruta):
        assert not any(nombre == x or nombre.startswith(f"{x}.") for x in _PROHIBIDOS), nombre


def test_nadie_fuera_del_paquete_lo_importa():
    """No está cableado: ningún módulo de agent/ fuera de entregables lo usa."""
    usuarios = []
    for ruta in (RAIZ / "agent").rglob("*.py"):
        if MODULO in ruta.parents:
            continue
        if any(
            n == "agent.entregables" or n.startswith("agent.entregables.") for n in _imports(ruta)
        ):
            usuarios.append(str(ruta.relative_to(RAIZ)))
    assert usuarios == []


def test_api_publica_exportada():
    import agent.entregables as paquete

    for nombre in paquete.__all__:
        assert getattr(paquete, nombre) is getattr(p, nombre)
