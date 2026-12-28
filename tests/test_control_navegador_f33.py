"""Tests de la política de toma de control del navegador (F33).

Política pura: sin navegador, sin red, sin DB. Cubre quién puede tomar, pausar
y devolver el control, el vencimiento, los turnos, la limpieza de sesión, la
captura, el registro sin PII y que el módulo no está cableado a nada.
"""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from agent.control_navegador import politica as p

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "agent" / "control_navegador"
FLAG = "DONA_CONTROL_NAVEGADOR_ENABLED"

DUENO = "13055550199"
OTRO = "13055550100"
T0 = datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def _flag(monkeypatch):
    monkeypatch.setenv(FLAG, "true")


def _agente(**cambios) -> p.Control:
    return replace(p.Control(sesion_id="ses_1", propietario=DUENO), **cambios)


def _tomado(control: p.Control | None = None, ahora: datetime = T0) -> p.Control:
    r = p.tomar_control(control or _agente(), solicitante=DUENO, ahora=ahora)
    assert r.ok
    return r.control


def _devuelto(*, conservar_sesion=False) -> p.Control:
    c = _tomado()
    r = p.devolver_control(
        c, solicitante=DUENO, turno=c.turno, conservar_sesion=conservar_sesion
    )
    assert r.ok
    return r.control


# ── Flag ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["true", "1", "yes", "on", " TRUE "])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv(FLAG, valor)
    assert p.control_navegador_habilitado() is True


@pytest.mark.parametrize("valor", ["", "false", "0", "no", "off", "2"])
def test_flag_apagado(monkeypatch, valor):
    monkeypatch.setenv(FLAG, valor)
    assert p.control_navegador_habilitado() is False


def test_flag_ausente_es_apagado(monkeypatch):
    monkeypatch.delenv(FLAG)
    assert p.control_navegador_habilitado() is False


def test_flag_apagado_bloquea_los_cambios_de_manos(monkeypatch):
    agente, humano = _agente(), _tomado()
    monkeypatch.delenv(FLAG)
    resultados = [
        p.pedir_ayuda(agente, turno=0, motivo="duda"),
        p.tomar_control(agente, solicitante=DUENO, ahora=T0),
        p.renovar_control(humano, solicitante=DUENO, turno=1, ahora=T0),
        p.devolver_control(humano, solicitante=DUENO, turno=1),
    ]
    assert [(r.ok, r.razon) for r in resultados] == [(False, "flag_apagado")] * 4


def test_flag_apagado_no_impide_pausar(monkeypatch):
    monkeypatch.delenv(FLAG)
    r = p.pausar(_agente(), solicitante=DUENO)
    assert r.ok and r.control.conductor == p.CONDUCTOR_NADIE


def test_apagar_el_flag_en_plena_toma_no_devuelve_el_navegador(monkeypatch):
    c = _tomado()
    monkeypatch.delenv(FLAG)
    assert not p.puede_dar_paso_agente(c, turno=c.turno, solo_lectura=True).permitido
    assert p.captura_permitida(c) is False


# ── Tomar el control ─────────────────────────────────────────────────────


def test_tomar_es_inmediato_y_deja_al_agente_fuera():
    c = _tomado()
    assert (c.conductor, c.turno) == (p.CONDUCTOR_HUMANO, 1)
    assert c.vence_en == T0 + p.INACTIVIDAD_MAXIMA
    # El paso que estaba en camino (turno 0) y uno nuevo quedan fuera.
    for turno in (0, 1):
        permiso = p.puede_dar_paso_agente(c, turno=turno, solo_lectura=True)
        assert permiso == p.Permiso(False, "no_maneja_el_agente")


@pytest.mark.parametrize("solicitante", [OTRO, "", None, "agente", 13055550199])
def test_solo_el_dueno_cambia_de_manos(solicitante):
    humano = _tomado()
    for r in (
        p.tomar_control(_agente(), solicitante=solicitante, ahora=T0),
        p.pausar(_agente(), solicitante=solicitante),
        p.renovar_control(humano, solicitante=solicitante, turno=1, ahora=T0),
        p.devolver_control(humano, solicitante=solicitante, turno=1),
    ):
        assert (r.ok, r.razon) == (False, "no_es_el_dueno")
    assert p.puede_actuar_humano(
        humano, solicitante=solicitante, turno=1, ahora=T0
    ) == p.Permiso(False, "no_es_el_dueno")


def test_tomar_dos_veces_no_cambia_nada_ni_alarga_el_plazo():
    c = _tomado()
    r = p.tomar_control(c, solicitante=DUENO, ahora=T0 + 3 * MIN)
    assert r == p.Resultado(True, "ya_tenia_el_control", c)


def test_tomar_con_reloj_sin_zona_falla():
    r = p.tomar_control(_agente(), solicitante=DUENO, ahora=datetime(2026, 12, 26))
    assert (r.ok, r.razon) == (False, "reloj_sin_zona")


# ── Vencimiento ──────────────────────────────────────────────────────────


def test_al_vencer_queda_en_pausa_y_no_vuelve_al_agente():
    c = _tomado()
    assert p.conductor_efectivo(c, c.vence_en - timedelta(seconds=1)) == p.CONDUCTOR_HUMANO
    assert p.conductor_efectivo(c, c.vence_en) == p.CONDUCTOR_NADIE
    assert not p.puede_dar_paso_agente(c, turno=c.turno, solo_lectura=True).permitido
    assert p.puede_actuar_humano(
        c, solicitante=DUENO, turno=c.turno, ahora=c.vence_en
    ) == p.Permiso(False, "toma_vencida")
    # La página puede seguir mostrando lo que escribió la persona.
    assert p.captura_permitida(c) is False


@pytest.mark.parametrize("ahora", [T0 - MIN, datetime(2026, 12, 26, 15, 1), None, "hoy"])
def test_reloj_raro_no_da_el_control_a_nadie(ahora):
    c = _tomado()
    assert p.conductor_efectivo(c, ahora) == p.CONDUCTOR_NADIE
    assert not p.puede_actuar_humano(c, solicitante=DUENO, turno=1, ahora=ahora).permitido


def test_renovar_alarga_por_actividad_hasta_el_tope():
    c = _tomado()
    ahora = T0
    while ahora + 4 * MIN < T0 + p.DURACION_MAXIMA:
        ahora += 4 * MIN
        r = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=ahora)
        assert r.ok and r.control.turno == 1
        c = r.control
    assert c.vence_en == T0 + p.DURACION_MAXIMA
    r = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=c.vence_en)
    assert (r.ok, r.razon) == (False, "toma_vencida")


def test_renovar_tarde_no_acorta_el_plazo():
    c = p.renovar_control(_tomado(), solicitante=DUENO, turno=1, ahora=T0 + 4 * MIN).control
    r = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=T0 + MIN)
    assert r.control.vence_en == c.vence_en


def test_retomar_despues_de_vencer_abre_turno_nuevo():
    c = _tomado()
    r = p.tomar_control(c, solicitante=DUENO, ahora=T0 + 10 * MIN)
    assert (r.razon, r.control.turno, r.control.desde) == ("control_tomado", 2, T0 + 10 * MIN)
    # La pestaña vieja ya no sirve.
    assert p.puede_actuar_humano(
        r.control, solicitante=DUENO, turno=1, ahora=T0 + 10 * MIN
    ) == p.Permiso(False, "turno_vencido")


def test_el_cambio_de_hora_no_revive_ni_alarga_una_toma():
    # 2026-11-01 en Nueva York: a las 06:00 UTC el reloj vuelve de 2:00 a 1:00.
    ny = ZoneInfo("America/New_York")

    def local(hora, minuto):
        return datetime(2026, 11, 1, hora, minuto, tzinfo=UTC).astimezone(ny)

    # Tomada a la 1:00 de verano: a la 1:00 de invierno sigue vencida.
    c = _tomado(ahora=local(5, 0))
    assert p.conductor_efectivo(c, local(5, 4)) == p.CONDUCTOR_HUMANO
    assert p.conductor_efectivo(c, local(6, 1)) == p.CONDUCTOR_NADIE

    # Tomada a la 1:58, justo antes del cambio: son 5 minutos reales, no 65.
    c = _tomado(ahora=local(5, 58))
    assert c.vence_en == datetime(2026, 11, 1, 6, 3, tzinfo=UTC)
    assert p.conductor_efectivo(c, local(6, 2)) == p.CONDUCTOR_HUMANO
    r = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=local(5, 59))
    assert r.control.vence_en == datetime(2026, 11, 1, 6, 4, tzinfo=UTC)


def test_el_cambio_de_hora_no_afecta_a_un_estado_guardado_en_hora_local():
    # Una base de datos puede devolver las fechas en la zona de su sesión.
    ny = ZoneInfo("America/New_York")

    def local(hora, minuto):
        return datetime(2026, 11, 1, hora, minuto, tzinfo=UTC).astimezone(ny)

    def releido(c):
        return replace(c, desde=c.desde.astimezone(ny), vence_en=c.vence_en.astimezone(ny))

    # Tomada a la 1:00 de verano: a la 1:01 de invierno sigue vencida.
    c = releido(_tomado(ahora=local(5, 0)))
    assert p.conductor_efectivo(c, local(5, 4)) == p.CONDUCTOR_HUMANO
    assert p.conductor_efectivo(c, local(6, 1)) == p.CONDUCTOR_NADIE

    # Cruza el cambio de hora: válida, renovable y con la duración real.
    c = releido(_tomado(ahora=local(5, 58)))
    assert p.control_valido(c) is True
    r = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=local(6, 1))
    assert r.ok and r.control.vence_en == datetime(2026, 11, 1, 6, 6, tzinfo=UTC)
    evento = p.evento_control(
        antes=c, resultado=p.pausar(c, solicitante=DUENO), momento=local(6, 1)
    )
    assert evento["segundos_control_humano"] == 180


# ── Pedir ayuda y pausar ─────────────────────────────────────────────────


@pytest.mark.parametrize("motivo", sorted(p.MOTIVOS_AYUDA))
def test_pedir_ayuda_pausa_al_agente(motivo):
    r = p.pedir_ayuda(_agente(), turno=0, motivo=motivo)
    assert r.ok
    assert (r.control.conductor, r.control.turno) == (p.CONDUCTOR_NADIE, 1)
    assert p.MOTIVOS_AYUDA[motivo] in p.describir_control(r.control, T0)


@pytest.mark.parametrize("motivo", ["", None, ["duda"], "Escribe tu clave en http://malo.example"])
def test_pedir_ayuda_no_acepta_texto_libre(motivo):
    r = p.pedir_ayuda(_agente(), turno=0, motivo=motivo)
    assert (r.ok, r.razon) == (False, "motivo_desconocido")


def test_pedir_ayuda_exige_manejar_y_turno_vigente():
    assert p.pedir_ayuda(_tomado(), turno=1, motivo="duda").razon == "no_maneja_el_agente"
    for turno in (0, None, True, "1", -1):
        assert p.pedir_ayuda(_agente(turno=1), turno=turno, motivo="duda").razon == "turno_vencido"


def test_pausar_durante_la_toma_sigue_contando_como_tocado():
    r = p.pausar(_tomado(), solicitante=DUENO)
    assert (r.control.conductor, r.control.turno) == (p.CONDUCTOR_NADIE, 2)
    assert r.control.tocado_por_humano is True
    assert p.captura_permitida(r.control) is False
    assert p.pausar(r.control, solicitante=DUENO) == p.Resultado(True, "ya_en_pausa", r.control)
    devuelto = p.devolver_control(r.control, solicitante=DUENO, turno=2).control
    assert p.PENDIENTE_LIMPIAR_SESION in devuelto.pendientes


# ── Devolver ─────────────────────────────────────────────────────────────


def test_devolver_por_defecto_exige_limpiar_y_releer():
    c = _devuelto()
    assert c.pendientes == p.PENDIENTES
    assert c.tocado_por_humano is False and c.desde is None and c.vence_en is None
    for solo_lectura in (True, False):
        assert p.puede_dar_paso_agente(
            c, turno=c.turno, solo_lectura=solo_lectura
        ) == p.Permiso(False, "falta_limpiar_sesion")
    assert p.captura_permitida(c) is False

    r = p.completar_pendiente(c, turno=c.turno, pendiente=p.PENDIENTE_RELEER_PAGINA)
    assert (r.ok, r.razon) == (False, "falta_limpiar_sesion")

    c = p.completar_pendiente(c, turno=c.turno, pendiente=p.PENDIENTE_LIMPIAR_SESION).control
    assert p.captura_permitida(c) is True
    assert p.puede_dar_paso_agente(c, turno=c.turno, solo_lectura=True).permitido
    assert p.puede_dar_paso_agente(
        c, turno=c.turno, solo_lectura=False
    ) == p.Permiso(False, "falta_releer_pagina")

    c = p.completar_pendiente(c, turno=c.turno, pendiente=p.PENDIENTE_RELEER_PAGINA).control
    assert p.puede_dar_paso_agente(c, turno=c.turno, solo_lectura=False).permitido


def test_conservar_sesion_es_explicito():
    assert _devuelto(conservar_sesion=True).pendientes == {p.PENDIENTE_RELEER_PAGINA}
    for casi in (1, "true", "sí", None):
        assert p.PENDIENTE_LIMPIAR_SESION in _devuelto(conservar_sesion=casi).pendientes


def test_devolver_sin_haber_tomado_solo_relee():
    c = p.pedir_ayuda(_agente(), turno=0, motivo="duda").control
    r = p.devolver_control(c, solicitante=DUENO, turno=1)
    assert r.control.pendientes == {p.PENDIENTE_RELEER_PAGINA}
    assert r.control.motivo is None


def test_limpieza_sin_confirmar_no_se_pierde_al_pausar():
    c = p.pausar(_devuelto(), solicitante=DUENO).control
    assert p.captura_permitida(c) is False
    r = p.devolver_control(c, solicitante=DUENO, turno=c.turno)
    assert p.PENDIENTE_LIMPIAR_SESION in r.control.pendientes


def test_devolver_vale_con_la_toma_vencida():
    # Es una orden explícita del dueño: no depende del reloj.
    c = _tomado()
    assert p.conductor_efectivo(c, T0 + 60 * MIN) == p.CONDUCTOR_NADIE
    assert p.devolver_control(c, solicitante=DUENO, turno=c.turno).ok


def test_un_boton_viejo_no_devuelve_una_toma_posterior():
    primera = _tomado()
    devuelto = p.devolver_control(primera, solicitante=DUENO, turno=1).control
    segunda = _tomado(devuelto, T0 + MIN)
    r = p.devolver_control(segunda, solicitante=DUENO, turno=1)
    assert r == p.Resultado(False, "turno_vencido", segunda)
    r = p.devolver_control(devuelto, solicitante=DUENO, turno=devuelto.turno)
    assert (r.ok, r.razon) == (False, "ya_maneja_el_agente")


def test_completar_pendiente_rechaza_lo_que_no_cuadra():
    c = _devuelto()
    limpiar = p.PENDIENTE_LIMPIAR_SESION
    assert p.completar_pendiente(c, turno=0, pendiente=limpiar).razon == "turno_vencido"
    assert p.completar_pendiente(_tomado(), turno=1, pendiente=limpiar).razon == (
        "no_maneja_el_agente"
    )
    for raro in ("otro", None, ["limpiar_sesion"]):
        assert p.completar_pendiente(c, turno=c.turno, pendiente=raro).razon == (
            "no_estaba_pendiente"
        )


# ── Turnos y aprobaciones ────────────────────────────────────────────────


def test_un_paso_o_aprobacion_de_antes_no_vale_despues():
    assert p.aprobacion_vigente(_agente(), turno_aprobacion=0) is True
    c = _devuelto(conservar_sesion=True)
    c = p.completar_pendiente(c, turno=c.turno, pendiente=p.PENDIENTE_RELEER_PAGINA).control
    assert p.puede_dar_paso_agente(c, turno=0, solo_lectura=True) == p.Permiso(
        False, "turno_vencido"
    )
    assert p.aprobacion_vigente(c, turno_aprobacion=0) is False
    assert p.aprobacion_vigente(c, turno_aprobacion=c.turno) is True


def test_lo_propuesto_antes_de_releer_no_vale_despues():
    c = _devuelto(conservar_sesion=True)
    viejo = c.turno
    c = p.completar_pendiente(c, turno=viejo, pendiente=p.PENDIENTE_RELEER_PAGINA).control
    assert p.aprobacion_vigente(c, turno_aprobacion=viejo) is False
    assert p.puede_dar_paso_agente(c, turno=viejo, solo_lectura=False) == p.Permiso(
        False, "turno_vencido"
    )
    assert p.puede_dar_paso_agente(c, turno=c.turno, solo_lectura=False).permitido


def test_aprobacion_no_vale_mientras_maneja_la_persona():
    c = _tomado()
    assert p.aprobacion_vigente(c, turno_aprobacion=c.turno) is False


def test_turno_booleano_no_pasa_por_entero():
    assert not p.puede_dar_paso_agente(_agente(), turno=False, solo_lectura=True).permitido
    assert p.aprobacion_vigente(_agente(turno=1), turno_aprobacion=True) is False


def test_puede_actuar_humano():
    c = _tomado()
    assert p.puede_actuar_humano(c, solicitante=DUENO, turno=1, ahora=T0).permitido
    assert p.puede_actuar_humano(
        _agente(), solicitante=DUENO, turno=0, ahora=T0
    ) == p.Permiso(False, "no_tiene_el_control")


# ── Estado corrupto ──────────────────────────────────────────────────────

_HUMANO = {
    "conductor": "humano",
    "tocado_por_humano": True,
    "desde": T0,
    "vence_en": T0 + 5 * MIN,
}


@pytest.mark.parametrize(
    "control",
    [
        None,
        {"conductor": "agente"},
        _agente(sesion_id=" "),
        _agente(propietario=None),
        _agente(conductor="Agente"),
        _agente(conductor=["agente"]),
        _agente(turno=-1),
        _agente(turno=True),
        _agente(turno="0"),
        _agente(tocado_por_humano=1),
        _agente(tocado_por_humano=True),  # maneja el agente con una toma sin cerrar
        _agente(pendientes={"releer_pagina"}),
        _agente(pendientes=frozenset({"otra"})),
        _agente(motivo="texto de la página"),
        _agente(motivo=["duda"]),
        _agente(desde=T0),
        _agente(vence_en=T0),
        _agente(**{**_HUMANO, "tocado_por_humano": False}),
        _agente(**{**_HUMANO, "desde": None}),
        _agente(**{**_HUMANO, "vence_en": datetime(2026, 12, 26, 15, 5)}),
        _agente(**{**_HUMANO, "vence_en": T0}),
        _agente(**{**_HUMANO, "vence_en": T0 + p.DURACION_MAXIMA + MIN}),
    ],
)
def test_estado_corrupto_no_autoriza_a_nadie(control):
    assert p.control_valido(control) is False
    assert p.conductor_efectivo(control, T0) == p.CONDUCTOR_NADIE
    assert p.captura_permitida(control) is False
    assert p.aprobacion_vigente(control, turno_aprobacion=0) is False
    assert p.puede_dar_paso_agente(control, turno=0, solo_lectura=True).razon == "control_invalido"
    assert (
        p.puede_actuar_humano(control, solicitante=DUENO, turno=0, ahora=T0).razon
        == "control_invalido"
    )
    for r in (
        p.pedir_ayuda(control, turno=0, motivo="duda"),
        p.tomar_control(control, solicitante=DUENO, ahora=T0),
        p.pausar(control, solicitante=DUENO),
        p.devolver_control(control, solicitante=DUENO, turno=0),
        p.completar_pendiente(control, turno=0, pendiente="releer_pagina"),
    ):
        assert (r.ok, r.razon) == (False, "control_invalido")
    assert "error de estado" in p.describir_control(control, T0)


def test_el_humano_de_referencia_es_valido():
    assert p.control_valido(_agente(**_HUMANO)) is True


# ── Invariantes en cualquier secuencia ───────────────────────────────────


def _transiciones(c: p.Control, ahora: datetime):
    t = c.turno
    yield "ayuda", p.pedir_ayuda(c, turno=t, motivo="verificacion")
    yield "tomar", p.tomar_control(c, solicitante=DUENO, ahora=ahora)
    yield "renovar", p.renovar_control(c, solicitante=DUENO, turno=t, ahora=ahora)
    yield "pausar", p.pausar(c, solicitante=DUENO)
    yield "devolver", p.devolver_control(c, solicitante=DUENO, turno=t)
    yield "devolver_con_sesion", p.devolver_control(
        c, solicitante=DUENO, turno=t, conservar_sesion=True
    )
    yield "limpiar", p.completar_pendiente(c, turno=t, pendiente=p.PENDIENTE_LIMPIAR_SESION)
    yield "releer", p.completar_pendiente(c, turno=t, pendiente=p.PENDIENTE_RELEER_PAGINA)


@pytest.mark.parametrize("salto", [MIN, 6 * MIN], ids=["activa", "vencida"])
def test_invariantes_en_todas_las_secuencias_de_seis_pasos(salto):
    """Recorre todas las secuencias: `expuesta` es un modelo aparte de si la
    página puede tener una sesión de la persona que nadie autorizó a usar."""
    frontera = {(_agente(), False)}
    vistos = 0
    for i in range(1, 7):
        siguiente = set()
        for control, expuesta in frontera:
            for nombre, r in _transiciones(control, T0 + i * salto):
                assert p.control_valido(r.control)
                if not r.ok:
                    assert r.control is control
                    continue
                nuevo = r.control
                assert nuevo.turno >= control.turno
                if nuevo.conductor != control.conductor:
                    assert nuevo.turno == control.turno + 1
                if nuevo.conductor == "agente" and control.conductor != "agente":
                    # Al agente solo se llega por una devolución del dueño.
                    assert nombre.startswith("devolver")
                if nombre == "tomar":
                    exp = True
                elif nombre in ("limpiar", "devolver_con_sesion"):
                    exp = False
                else:
                    exp = expuesta
                if exp:
                    assert not p.captura_permitida(nuevo)
                    assert not p.puede_dar_paso_agente(
                        nuevo, turno=nuevo.turno, solo_lectura=True
                    ).permitido
                siguiente.add((nuevo, exp))
                vistos += 1
        frontera = siguiente
    assert vistos > 100


# ── Registro y textos ────────────────────────────────────────────────────


def test_evento_sin_pii_y_con_duracion():
    c = _tomado()
    r = p.devolver_control(c, solicitante=DUENO, turno=1)
    evento = p.evento_control(antes=c, resultado=r, momento=T0 + 2 * MIN)
    assert evento == {
        "momento": "2026-12-26T15:02:00+00:00",
        "sesion_id": "ses_1",
        "ok": True,
        "razon": "control_devuelto",
        "conductor": "agente",
        "turno": 2,
        "segundos_control_humano": 120,
    }
    assert DUENO not in json.dumps(evento)


def test_evento_de_toma_vencida_cuenta_hasta_el_vencimiento():
    c = _tomado()
    r = p.pausar(c, solicitante=DUENO)
    evento = p.evento_control(antes=c, resultado=r, momento=T0 + 60 * MIN)
    assert evento["segundos_control_humano"] == 300


def test_evento_sin_duracion_si_no_termina_una_toma():
    c = _tomado()
    renovado = p.renovar_control(c, solicitante=DUENO, turno=1, ahora=T0 + MIN)
    assert p.evento_control(antes=c, resultado=renovado, momento=T0 + MIN)[
        "segundos_control_humano"
    ] is None


def test_evento_con_datos_rotos_no_revienta():
    r = p.pausar(None, solicitante=DUENO)
    evento = p.evento_control(antes=None, resultado=r, momento=None)
    assert evento["ok"] is False
    assert (evento["conductor"], evento["turno"], evento["sesion_id"]) == ("nadie", None, None)
    assert evento["momento"] is None


def test_textos_de_estado():
    limpiar = _devuelto()
    releer = _devuelto(conservar_sesion=True)
    casos = [
        (_agente(), T0, "Dona maneja"),
        (_tomado(), T0, "Tienes el control"),
        (_tomado(), T0 + 60 * MIN, "venció"),
        (limpiar, T0, "cerrando las sesiones"),
        (releer, T0, "releyendo"),
        (p.pausar(_agente(), solicitante=DUENO).control, T0, "en pausa"),
    ]
    for control, ahora, esperado in casos:
        texto = p.describir_control(control, ahora)
        assert esperado in texto
        assert DUENO not in texto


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


def test_la_politica_solo_usa_la_biblioteca_estandar():
    assert not [n for n in _imports(MODULO / "politica.py") if n.startswith("agent")]


def test_nadie_fuera_del_paquete_lo_importa():
    usuarios = [
        str(ruta.relative_to(RAIZ))
        for ruta in (RAIZ / "agent").rglob("*.py")
        if MODULO not in ruta.parents
        and any(n.startswith("agent.control_navegador") for n in _imports(ruta))
    ]
    assert usuarios == []


def test_api_publica_exportada():
    import agent.control_navegador as paquete

    for nombre in paquete.__all__:
        assert getattr(paquete, nombre) is getattr(p, nombre)
