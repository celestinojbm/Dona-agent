"""Tests de la política del modo voz (F31).

Política pura: sin red, sin DB, sin audio. Lo que más importa: que la voz nunca
autorice nada, que solo se llame al dueño con consentimiento y en horario, y que
no se lean en alto datos sensibles.
"""

from __future__ import annotations

import ast
import dataclasses
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from agent import envio_gate, tts
from agent.modo_voz import politica as p
from agent.proactivity import es_comando_stop_tcpa

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "agent" / "modo_voz"
FLAG = "DONA_MODO_VOZ_ENABLED"
# 27 dic 2026, 15:00 UTC = 10:00 en Nueva York.
AHORA = datetime(2026, 12, 27, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _flags(monkeypatch):
    monkeypatch.setenv(FLAG, "true")
    monkeypatch.setenv("DONA_AUTONOMY_ENABLED", "true")


# ── Flag ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["true", "1", "yes", " ON "])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv(FLAG, valor)
    assert p.modo_voz_habilitado() is True


@pytest.mark.parametrize("valor", [None, "", "false", "0", "off", "verdadero"])
def test_flag_apagado(monkeypatch, valor):
    if valor is None:
        monkeypatch.delenv(FLAG, raising=False)
    else:
        monkeypatch.setenv(FLAG, valor)
    assert p.modo_voz_habilitado() is False


def test_con_flag_apagado_no_se_hace_nada(monkeypatch):
    monkeypatch.delenv(FLAG)
    decisiones = [
        _inicio(),
        _turno("hola"),
        _accion(),
        p.decidir_llamada(_solicitud(aprobada=True), ahora=AHORA),
    ]
    assert {(d.accion, d.razon) for d in decisiones} == {("bloquear", "flag_apagado")}
    # Una sesión que estaba abierta se cierra.
    assert p.decidir_continuacion(_sesion(), ahora=AHORA).accion == "terminar"


# ── Inicio y continuación ────────────────────────────────────────────────


def _inicio(**cambios) -> p.DecisionVoz:
    args = {
        "modo": "conversacion",
        "dueno": "u1",
        "solicitante": "u1",
        "microfono_autorizado": True,
        "segundos_usados_hoy": 0,
        "sesion_activa": False,
    }
    return p.decidir_inicio(**{**args, **cambios})


@pytest.mark.parametrize(("modo", "segundos"), [("dictado", 120), ("conversacion", 900)])
def test_inicio_permitido(modo, segundos):
    assert _inicio(modo=modo) == p.DecisionVoz("permitir", "permitida", segundos)


@pytest.mark.parametrize(
    ("cambios", "razon"),
    [
        ({"modo": "llamada"}, "usar_decidir_llamada"),
        ({"modo": "otro"}, "modo_desconocido"),
        ({"solicitante": "u2"}, "solo_dueno"),
        ({"dueno": "", "solicitante": ""}, "solo_dueno"),
        ({"dueno": None, "solicitante": None}, "solo_dueno"),
        ({"microfono_autorizado": False}, "microfono_sin_permiso"),
        ({"microfono_autorizado": "no"}, "microfono_sin_permiso"),
        ({"sesion_activa": True}, "sesion_activa"),
        ({"sesion_activa": None}, "sesion_activa"),
        ({"segundos_usados_hoy": 1800}, "tope_diario"),
        ({"segundos_usados_hoy": -1}, "consumo_invalido"),
        ({"segundos_usados_hoy": None}, "consumo_invalido"),
        ({"segundos_usados_hoy": True}, "consumo_invalido"),
    ],
)
def test_inicio_bloqueado(cambios, razon):
    assert _inicio(**cambios) == p.DecisionVoz("bloquear", razon)


def test_inicio_se_acorta_a_lo_que_queda_del_dia():
    assert _inicio(segundos_usados_hoy=1700).segundos_maximos == 100


def _sesion(**cambios) -> p.SesionVoz:
    base = p.SesionVoz("conversacion", AHORA - timedelta(seconds=60), AHORA, 900)
    return dataclasses.replace(base, **cambios)


def test_sesion_en_curso_devuelve_lo_que_queda():
    assert p.decidir_continuacion(_sesion(), ahora=AHORA) == p.DecisionVoz(
        "permitir", "en_curso", 840
    )


@pytest.mark.parametrize(
    ("cambios", "razon"),
    [
        ({"modo": "otro"}, "sesion_invalida"),
        ({"segundos_maximos": None}, "sesion_invalida"),
        ({"segundos_maximos": 60}, "duracion_maxima"),
        ({"ultima_actividad": AHORA - timedelta(seconds=30)}, "silencio"),
        ({"ultima_actividad": AHORA + timedelta(seconds=1)}, "reloj_invalido"),
        ({"ultima_actividad": AHORA - timedelta(seconds=90)}, "reloj_invalido"),
        ({"inicio": AHORA.replace(tzinfo=None)}, "reloj_invalido"),
        ({"inicio": None}, "reloj_invalido"),
    ],
)
def test_sesion_terminada(cambios, razon):
    assert p.decidir_continuacion(_sesion(**cambios), ahora=AHORA) == p.DecisionVoz(
        "terminar", razon
    )


def test_una_sesion_no_puede_declarar_mas_del_maximo_de_su_modo():
    sesion = _sesion(modo="dictado", inicio=AHORA - timedelta(seconds=120), segundos_maximos=9999)
    assert p.decidir_continuacion(sesion, ahora=AHORA).razon == "duracion_maxima"


def test_el_cambio_de_hora_no_alarga_la_sesion():
    """1:59 EDT → 1:01 EST son 62 minutos menos en el reloj, 2 más en la realidad."""
    ny = ZoneInfo("America/New_York")
    antes = datetime(2026, 11, 1, 1, 59, tzinfo=ny)
    despues = datetime(2026, 11, 1, 1, 1, tzinfo=ny, fold=1)
    sesion = _sesion(inicio=antes, ultima_actividad=despues)
    assert p.decidir_continuacion(sesion, ahora=despues).segundos_maximos == 780


# ── Turnos ───────────────────────────────────────────────────────────────


def _turno(texto, *, modo="conversacion", pendiente=False, opt_out=None) -> p.DecisionVoz:
    if opt_out is None:
        opt_out = es_comando_stop_tcpa(texto or "")
    return p.decidir_turno(
        modo=modo, transcripcion=texto, es_opt_out=opt_out, hay_pendiente=pendiente
    )


@pytest.mark.parametrize("texto", ["Envíalo ya.", "Sí, confirmo.", "Stop.", "Cancelar.", "Adiós."])
def test_dictado_siempre_es_borrador(texto):
    assert _turno(texto, modo="dictado", pendiente=True).accion == "borrador"


@pytest.mark.parametrize("modo", ["conversacion", "llamada"])
@pytest.mark.parametrize(
    "texto", ["sí", "Sí.", "¡Dale!", "OK", "Confirmar.", "Dona, confirmo", "De acuerdo.", "Sí, dona"]
)
def test_decir_que_si_no_autoriza(modo, texto):
    assert _turno(texto, modo=modo, pendiente=True) == p.DecisionVoz(
        "confirmar_en_app", "voz_no_autoriza"
    )


@pytest.mark.parametrize("texto", ["No.", "Cancélalo.", "Mejor no", "Dona, cancela"])
def test_cancelar_por_voz_vale(texto):
    assert _turno(texto, pendiente=True).accion == "cancelar_pendiente"


@pytest.mark.parametrize("texto", ["Sí.", "No.", "¿Qué tengo hoy?", "Dona"])
def test_sin_pendiente_son_turnos_normales(texto):
    assert _turno(texto).accion == "responder"


@pytest.mark.parametrize("texto", ["Adiós.", "Cuelga", "Eso es todo, Dona."])
def test_despedida_termina(texto):
    assert _turno(texto).accion == "terminar"


@pytest.mark.parametrize("modo", ["conversacion", "llamada"])
@pytest.mark.parametrize("texto", ["Stop.", "¡STOP!", "Dona, stop"])
def test_la_baja_va_antes_que_todo(monkeypatch, modo, texto):
    assert _turno(texto, modo=modo, pendiente=True).accion == "procesar_baja"
    monkeypatch.delenv(FLAG)
    assert _turno(texto, modo=modo).accion == "procesar_baja"


@pytest.mark.parametrize("modo", ["conversacion", "llamada"])
@pytest.mark.parametrize(
    "texto",
    ["No me llames más.", "Por favor, deja de llamarme", "Don't call me", "«Stop»", "Stop…", "Stop, stop"],
)
def test_la_baja_dicha_en_una_llamada_no_depende_del_modelo(monkeypatch, modo, texto):
    assert not es_comando_stop_tcpa(texto)  # la lista de texto no la recoge
    assert _turno(texto, modo=modo, pendiente=True).accion == "procesar_baja"
    monkeypatch.delenv(FLAG)
    assert _turno(texto, modo=modo).accion == "procesar_baja"


@pytest.mark.parametrize("texto", ["No me llames Pepe", "Llámame más tarde", "No quiero llamar a Ana"])
def test_frases_parecidas_no_son_baja(texto):
    assert _turno(texto).accion == "responder"


@pytest.mark.parametrize("texto", [None, "", "  \n", "...", 7])
def test_sin_texto_util_se_pide_repetir(texto):
    assert _turno(texto, opt_out=False).accion == "pedir_repetir"


def test_transcripcion_larga_y_modo_desconocido():
    assert _turno("a" * 5000).accion == "responder"
    assert _turno("a" * 5001).razon == "transcripcion_larga"
    assert _turno("hola", modo="otro").razon == "modo_desconocido"


# ── Acciones ─────────────────────────────────────────────────────────────


def _accion(**cambios) -> p.DecisionVoz:
    args = {
        "herramienta": "listar_recordatorios",
        "tipo_accion": "consulta",
        "clase_accion": "lectura",
    }
    return p.decidir_accion(**{**args, **cambios})


@pytest.mark.parametrize("clase", ["lectura", "borrador"])
def test_lectura_y_borrador_se_permiten(clase):
    assert _accion(clase_accion=clase).accion == "permitir"


@pytest.mark.parametrize(
    "nombre", ["confirmar_envio_correo", "confirmar_voz", " Confirmar_X", "mcp__x__confirmar_envio"]
)
def test_ninguna_herramienta_confirmar_corre_por_voz(nombre):
    """Aunque alguien la catalogue mal como lectura."""
    assert _accion(herramienta=nombre) == p.DecisionVoz("confirmar_en_app", "voz_no_autoriza")


@pytest.mark.parametrize("clase", ["gasto", "envio", "inventada", ""])
def test_gasto_y_envio_van_a_la_app_aunque_f1_los_autorice(clase):
    nivel_4 = SimpleNamespace(nivel=4, tope_por_accion=None, tope_periodo=None)
    decision = _accion(clase_accion=clase, config=nivel_4)
    assert decision == p.DecisionVoz("confirmar_en_app", "solo_lectura_y_borrador")


@pytest.mark.parametrize("coste", [1, -1, None, 0.5])
def test_una_lectura_con_coste_no_corre(coste):
    assert _accion(cotizacion_creditos=coste).razon == "accion_con_coste"


@pytest.mark.parametrize("tipo", ["permisos", "autonomia", "credenciales", "destructiva"])
def test_f1_sigue_mandando(monkeypatch, tipo):
    assert _accion(tipo_accion=tipo).razon == "tipo_siempre_humano"
    monkeypatch.delenv("DONA_AUTONOMY_ENABLED")
    assert _accion() == p.DecisionVoz("confirmar_en_app", "autonomia_desactivada")


@pytest.mark.parametrize("nombre", ["", "  ", None])
def test_herramienta_sin_nombre_se_bloquea(nombre):
    assert _accion(herramienta=nombre).razon == "herramienta_invalida"


# ── Llamadas ─────────────────────────────────────────────────────────────

CONSENTIMIENTO = p.ConsentimientoLlamadas("+13055550199", AHORA - timedelta(days=1), 1)


def _solicitud(**cambios) -> p.SolicitudLlamada:
    base = p.SolicitudLlamada(
        destino="+1 305 555 0199",
        telefono_dueno="13055550199@s.whatsapp.net",
        telefono_verificado=True,
        consentimiento=CONSENTIMIENTO,
        opt_out=False,
        zona="America/New_York",
        llamadas_hoy=0,
        segundos_usados_hoy=0,
    )
    return dataclasses.replace(base, **cambios)


def test_llamar_siempre_pide_aprobacion_y_luego_se_permite():
    assert p.decidir_llamada(_solicitud(), ahora=AHORA) == p.DecisionVoz(
        "pedir_aprobacion", "llamada_requiere_aprobacion"
    )
    assert p.decidir_llamada(_solicitud(aprobada=True), ahora=AHORA) == p.DecisionVoz(
        "permitir", "permitida", 600
    )


@pytest.mark.parametrize(
    ("cambios", "razon"),
    [
        ({"entrante": True}, "entrante_no_admitida"),
        ({"destino": "+1 305 555 0100"}, "tercero_no_admitido"),
        ({"destino": ""}, "telefono_invalido"),
        ({"destino": None}, "telefono_invalido"),
        ({"destino": "911"}, "telefono_invalido"),
        ({"destino": "", "telefono_dueno": ""}, "telefono_invalido"),
        ({"telefono_verificado": False}, "telefono_sin_verificar"),
        ({"opt_out": True}, "opt_out"),
        ({"opt_out": None}, "opt_out_desconocido"),
        ({"consentimiento": None}, "sin_consentimiento_llamadas"),
        (
            {"consentimiento": dataclasses.replace(CONSENTIMIENTO, version=0)},
            "sin_consentimiento_llamadas",
        ),
        (
            {"consentimiento": dataclasses.replace(CONSENTIMIENTO, telefono="+13055550100")},
            "sin_consentimiento_llamadas",
        ),
        (
            {
                "consentimiento": dataclasses.replace(
                    CONSENTIMIENTO, otorgado_en=AHORA + timedelta(seconds=1)
                )
            },
            "sin_consentimiento_llamadas",
        ),
        ({"zona": None}, "zona_desconocida"),
        ({"zona": "Marte/Olympus"}, "zona_desconocida"),
        ({"zona": "../etc"}, "zona_desconocida"),
        ({"zona": "America/Los_Angeles"}, "fuera_de_horario"),  # 7:00 allí
        ({"llamadas_hoy": 3}, "tope_llamadas"),
        ({"llamadas_hoy": None}, "consumo_invalido"),
        ({"segundos_usados_hoy": 1800}, "tope_diario"),
        ({"segundos_usados_hoy": -5}, "consumo_invalido"),
    ],
)
def test_una_aprobacion_no_salta_ningun_requisito(cambios, razon):
    decision = p.decidir_llamada(_solicitud(aprobada=True, **cambios), ahora=AHORA)
    assert decision == p.DecisionVoz("bloquear", razon)


@pytest.mark.parametrize(
    ("hora", "minuto", "accion"),
    [(7, 59, "bloquear"), (8, 0, "permitir"), (20, 59, "permitir"), (21, 0, "bloquear")],
)
def test_ventana_horaria_en_hora_local(hora, minuto, accion):
    ahora = datetime(2026, 12, 27, hora, minuto, tzinfo=ZoneInfo("America/New_York"))
    assert p.decidir_llamada(_solicitud(aprobada=True), ahora=ahora).accion == accion


def test_llamada_sin_zona_en_el_reloj_se_bloquea():
    decision = p.decidir_llamada(_solicitud(aprobada=True), ahora=AHORA.replace(tzinfo=None))
    assert decision.razon == "reloj_invalido"


def test_numero_de_diez_digitos_es_el_mismo_con_prefijo():
    solicitud = _solicitud(destino="(305) 555-0199", aprobada=True)
    assert p.decidir_llamada(solicitud, ahora=AHORA).accion == "permitir"


def test_limites_iguales_a_los_que_ya_usa_dona():
    assert p.HORA_INICIO_LLAMADAS == envio_gate.HORA_INICIO_ENVIOS_PROACTIVOS
    assert p.HORA_FIN_LLAMADAS == envio_gate.HORA_FIN_ENVIOS_PROACTIVOS
    assert p.LARGO_MAXIMO_HABLADO == tts._MAX_CHARS_TTS


def test_aviso_de_llamada_identifica_a_la_ia_y_la_baja_que_promete_funciona():
    aviso = p.aviso_inicio_llamada()
    assert "Dona" in aviso and "inteligencia artificial" in aviso and "no se graba" in aviso
    dicho = aviso.split("«")[1].split("»")[0]
    assert es_comando_stop_tcpa(dicho)


# ── Texto hablado ────────────────────────────────────────────────────────


def test_texto_normal_no_cambia():
    texto = "Tienes 3 citas. Ana: +1 305 555 0199, el 27/12/2026, por $1,200."
    assert p.preparar_texto_hablado(texto) == p.TextoHablado(texto, False)


def test_quita_formato():
    escrito = "# Hoy\n- **Ana** a las _nueve_\n> `Luis` a las diez\n* mis_notas"
    assert p.preparar_texto_hablado(escrito).texto == "Hoy Ana a las nueve Luis a las diez mis_notas"


@pytest.mark.parametrize(
    ("escrito", "secreto"),
    [
        ("Tarjeta 4111 1111 1111 1111 lista", "1111"),
        ("Tarjeta 4111-1111-1111-1111", "1111"),
        ("Tarjeta **4111** 1111 **1111** 1111", "1111"),
        ("SSN 123-45-6789", "6789"),
        ("Tu contraseña es Girasol7", "Girasol7"),
        ("password: hunter2", "hunter2"),
        ("CVV: 123", "123"),
        ("Usa sk-ant-abc123def456ghi789jkl", "abc123"),
        ("Tu contraseña es: Girasol7", "Girasol7"),
        ('Contraseña: "Girasol azul 7"', "azul"),
        ("La contraseña del wifi es Girasol7", "Girasol7"),
        ("Tu contrasen\u0303a es Girasol7", "Girasol7"),
        ("El CVV de tu tarjeta es 123", "123"),
        ("Tu PIN es el 4821", "4821"),
        ("PIN 4821", "4821"),
        ("Tu clave es Girasol7", "Girasol7"),
        ("Código de verificación: 482913", "482913"),
        ("SSN 123456789", "6789"),
        ("SSN 123–45–6789", "6789"),
        ("SSN 123\u00a045\u00a06789", "6789"),
        ("Tarjeta 4111\u00a01111\u00a01111\u00a01111", "1111"),
        ("Tarjeta 4111–1111–1111–1111", "1111"),
        ("Tarjeta 4111.1111.1111.1111", "1111"),
        ("Tarjeta 4111  1111  1111  1111", "1111"),
        ("Tarjeta 4111\u200b1111\u200b1111\u200b1111", "1111"),
        ("Cuenta 1234567890123456789012345", "123"),
    ],
)
def test_no_lee_datos_sensibles(escrito, secreto):
    hablado = p.preparar_texto_hablado(escrito)
    assert secreto not in hablado.texto
    assert "no leo en alto" in hablado.texto
    assert hablado.ver_en_app is True


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [
        ("Mira https://usadona.com/f?t=abc ahora", "Mira un enlace ahora"),
        ("Paga en usadona.com/pago?t=abc ahora", "Paga en un enlace ahora"),
        ("Abre [la factura](https://x.co/1)", "Abre la factura"),
        ("Listo:\n```python\nprint(1)\n```\nPruébalo.", "Listo: Pruébalo."),
        ("Ventas:\n| a | b |\n|---|---|\nFin.", "Ventas: Fin."),
    ],
)
def test_lo_que_no_se_puede_oir_remite_a_la_app(escrito, esperado):
    assert p.preparar_texto_hablado(escrito) == p.TextoHablado(esperado, True)


@pytest.mark.parametrize("escrito", [None, "", "  ", "```\nx = 1\n```", "---", "| a |"])
def test_sin_nada_que_decir_remite_a_la_app(escrito):
    assert p.preparar_texto_hablado(escrito) == p.TextoHablado("Te dejo la respuesta en la app.", True)


@pytest.mark.parametrize(
    "texto",
    [
        "La clave del éxito es la constancia.",
        "Ventas: 3.400.000.000.000 en total.",
        "Escribe a ana@usadona.com o entra en usadona.com.",
        "Llama al 305-555-0199 a las 9 a.m./p.m.",
    ],
)
def test_no_oculta_lo_que_no_es_sensible(texto):
    assert p.preparar_texto_hablado(texto) == p.TextoHablado(texto, False)


@pytest.mark.parametrize("trozo", ["4 ", "[a](", "contraseña ", "clave es ", "a.", "a-", "1", "pin "])
def test_un_texto_enorme_no_bloquea(trozo):
    inicio = time.perf_counter()
    p.preparar_texto_hablado(trozo * 10_000)
    assert time.perf_counter() - inicio < 2


def test_palabra_larga_sin_digitos_no_es_una_clave():
    texto = "Eso es electroencefalografista."
    assert p.preparar_texto_hablado(texto).texto == texto


@pytest.mark.parametrize("escrito", ["Una frase corta. " * 80, "palabra " * 200])
def test_texto_largo_se_corta_sin_partir_palabras(escrito):
    hablado = p.preparar_texto_hablado(escrito)
    assert len(hablado.texto) <= p.LARGO_MAXIMO_HABLADO
    assert hablado.ver_en_app is True
    cuerpo = hablado.texto.removesuffix(" Te dejo la respuesta en la app.")
    assert cuerpo != hablado.texto
    assert cuerpo.endswith(("corta.", "palabra."))


def test_texto_largo_sin_espacios_respeta_el_limite():
    hablado = p.preparar_texto_hablado("a" * 700)
    assert len(hablado.texto) <= p.LARGO_MAXIMO_HABLADO
    assert hablado.ver_en_app is True


# ── Aislamiento ──────────────────────────────────────────────────────────


def _imports(ruta: Path) -> set[str]:
    nombres: set[str] = set()
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.add(nodo.module)
            nombres.update(f"{nodo.module}.{alias.name}" for alias in nodo.names)
    return nombres


def test_solo_depende_de_la_politica_de_autonomia():
    internos = {
        n
        for ruta in MODULO.glob("*.py")
        for n in _imports(ruta)
        if n.startswith("agent.") and not n.startswith("agent.modo_voz")
    }
    assert {n for n in internos if not n.startswith("agent.autonomia.politica")} == set()


def test_no_esta_cableado():
    usuarios = [
        str(ruta.relative_to(RAIZ))
        for ruta in (RAIZ / "agent").rglob("*.py")
        if MODULO not in ruta.parents
        and any(n.startswith("agent.modo_voz") for n in _imports(ruta))
    ]
    assert usuarios == []


def test_api_publica_exportada():
    import agent.modo_voz as paquete

    for nombre in paquete.__all__:
        assert getattr(paquete, nombre) is getattr(p, nombre)
