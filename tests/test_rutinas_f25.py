"""Tests de F25 — rutinas programadas y disparadores (política pura).

Sin red, sin DB, 0 USD. Cubre el flag, la validación fail-closed, el cálculo
del próximo horario (horario de verano, fin de mes, zonas), la idempotencia,
la decisión ejecutar / pedir aprobación / omitir (delegada en F1), la pausa por
fallos, el copy y que el módulo no depende de scheduler, DB, envío ni billing.
"""

import ast
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent.rutinas as rutinas
from agent.rutinas import (
    ACCION_EJECUTAR,
    ACCION_OMITIR,
    ACCION_PEDIR_APROBACION,
    EVENTOS,
    Disparador,
    Rutina,
    clave_disparo,
    clave_disparo_evento,
    decidir_disparo,
    describir_disparador,
    proposito_canal,
    proxima_ejecucion,
    puede_crear_rutina,
    registrar_resultado,
    rutinas_habilitadas,
    validar_disparador,
    validar_rutina,
)
from agent.rutinas import politica as pol

_ENV = "DONA_RUTINAS_ENABLED"
_ENV_F1 = "DONA_AUTONOMY_ENABLED"
NY = "America/New_York"


@pytest.fixture
def flag_on(monkeypatch):
    """F25 y F1 encendidos: el caso en el que una rutina puede ejecutarse."""
    monkeypatch.setenv(_ENV, "true")
    monkeypatch.setenv(_ENV_F1, "true")


@pytest.fixture
def f1_off(monkeypatch):
    monkeypatch.delenv(_ENV_F1, raising=False)


def _diaria(hora=9, minuto=0, zona=NY):
    return Disparador("programado", "diaria", hora=hora, minuto=minuto, zona=zona)


def _rutina(disparador=None, **kw):
    base = dict(
        id="r1",
        disparador=disparador or _diaria(),
        tipo_accion="resumen_ventas",
        clase_accion="borrador",
        cotizacion_creditos=0,
    )
    base.update(kw)
    return Rutina(**base)


def _utc(*args):
    return datetime(*args, tzinfo=UTC)


# 9:00 NY el 2 de dic de 2026 (EST, UTC-5) = 14:00 UTC.
SLOT = _utc(2026, 12, 2, 14, 0)


# ── Flag ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["true", "1", "yes", "on", " TRUE ", "On"])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert rutinas_habilitadas() is True


@pytest.mark.parametrize("valor", ["", "false", "0", "no", "off", "enabled", "tru"])
def test_flag_apagado(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert rutinas_habilitadas() is False


def test_flag_ausente_apagado(monkeypatch):
    monkeypatch.delenv(_ENV, raising=False)
    assert rutinas_habilitadas() is False


def test_flag_apagado_omite_todo(monkeypatch):
    monkeypatch.delenv(_ENV, raising=False)
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=SLOT)
    assert d.accion == ACCION_OMITIR
    assert d.razon == "flag_apagado"
    assert d.clave is None


# ── Validación ────────────────────────────────────────────────────────────


def test_disparadores_validos():
    assert validar_disparador(_diaria()).valida
    assert validar_disparador(
        Disparador("programado", "semanal", hora=8, minuto=30, dias_semana=(0, 3))
    ).valida
    assert validar_disparador(Disparador("programado", "mensual", hora=10, dia_mes=31)).valida
    for evento in EVENTOS:
        assert validar_disparador(Disparador("evento", evento=evento)).valida


@pytest.mark.parametrize(
    "disparador, razon",
    [
        (Disparador("cron"), "tipo_desconocido"),
        (Disparador("programado", "horaria", hora=9), "frecuencia_desconocida"),
        (Disparador("programado", None, hora=9), "frecuencia_desconocida"),
        (Disparador("programado", "diaria"), "hora_invalida"),
        (Disparador("programado", "diaria", hora=24), "hora_invalida"),
        (Disparador("programado", "diaria", hora=-1), "hora_invalida"),
        (Disparador("programado", "diaria", hora=True), "hora_invalida"),
        (Disparador("programado", "diaria", hora="9"), "hora_invalida"),
        (Disparador("programado", "diaria", hora=9, minuto=60), "minuto_invalido"),
        (Disparador("programado", "diaria", hora=9, minuto=False), "minuto_invalido"),
        (Disparador("programado", "diaria", hora=9, zona="Marte/Olimpo"), "zona_invalida"),
        (Disparador("programado", "diaria", hora=9, zona=""), "zona_invalida"),
        (Disparador("programado", "diaria", hora=9, zona="../../etc/passwd"), "zona_invalida"),
        (Disparador("programado", "semanal", hora=9), "dias_semana_invalidos"),
        (Disparador("programado", "semanal", hora=9, dias_semana=(7,)), "dias_semana_invalidos"),
        (Disparador("programado", "semanal", hora=9, dias_semana=(1, 1)), "dias_semana_invalidos"),
        (Disparador("programado", "semanal", hora=9, dias_semana=[1]), "dias_semana_invalidos"),
        (Disparador("programado", "semanal", hora=9, dias_semana=(True,)), "dias_semana_invalidos"),
        (Disparador("programado", "mensual", hora=9), "dia_mes_invalido"),
        (Disparador("programado", "mensual", hora=9, dia_mes=0), "dia_mes_invalido"),
        (Disparador("programado", "mensual", hora=9, dia_mes=32), "dia_mes_invalido"),
        (Disparador("programado", "diaria", hora=9, dias_semana=(1,)), "campos_inconsistentes"),
        (Disparador("programado", "diaria", hora=9, dia_mes=1), "campos_inconsistentes"),
        (
            Disparador("programado", "semanal", hora=9, dias_semana=(1,), dia_mes=1),
            "campos_inconsistentes",
        ),
        (
            Disparador("programado", "diaria", hora=9, evento="correo_nuevo"),
            "campos_inconsistentes",
        ),
        (Disparador("evento", evento="pago_recibido"), "evento_desconocido"),
        (Disparador("evento"), "evento_desconocido"),
        (Disparador("evento", "diaria", evento="correo_nuevo"), "campos_inconsistentes"),
        (Disparador("evento", hora=9, evento="correo_nuevo"), "campos_inconsistentes"),
        (Disparador("evento", evento="correo_nuevo", dias_semana=(1,)), "campos_inconsistentes"),
        # Entradas no hasheables (p. ej. listas de JSON): inválidas, sin TypeError.
        (Disparador("evento", evento=["correo_nuevo"]), "evento_desconocido"),
        (Disparador("programado", ["diaria"], hora=9), "frecuencia_desconocida"),
        # "America" es un directorio de tzdata: IsADirectoryError, no excepción.
        (Disparador("programado", "diaria", hora=9, zona="America"), "zona_invalida"),
        (Disparador("evento", evento="correo_nuevo", zona="America"), "zona_invalida"),
        (Disparador("evento", evento="correo_nuevo", zona="Marte/Olimpo"), "zona_invalida"),
        ("diaria 9am", "disparador_no_reconocido"),
    ],
)
def test_disparadores_invalidos(disparador, razon):
    v = validar_disparador(disparador)
    assert v.valida is False
    assert v.razon == razon


@pytest.mark.parametrize("tipo", ["permisos", "autonomia", "credenciales"])
def test_rutina_no_puede_tocar_permisos_autonomia_ni_credenciales(tipo):
    v = validar_rutina(_rutina(tipo_accion=tipo))
    assert (v.valida, v.razon) == (False, "tipo_no_permitido_en_rutina")


@pytest.mark.parametrize(
    "cambios, razon",
    [
        ({"id": ""}, "id_invalido"),
        ({"id": "  "}, "id_invalido"),
        ({"id": "a:b"}, "id_invalido"),
        ({"id": 7}, "id_invalido"),
        ({"tipo_accion": ""}, "tipo_accion_invalido"),
        ({"clase_accion": "magia"}, "clase_accion_desconocida"),
        ({"clase_accion": ["gasto"]}, "clase_accion_desconocida"),
        # F1 auto-ejecuta lectura/borrador sin mirar el tope diario: con costo
        # serían gasto sin tope.
        ({"clase_accion": "borrador", "cotizacion_creditos": 1}, "clase_sin_gasto_con_costo"),
        ({"clase_accion": "lectura", "cotizacion_creditos": 500}, "clase_sin_gasto_con_costo"),
        ({"cotizacion_creditos": -1}, "cotizacion_invalida"),
        ({"cotizacion_creditos": 1.5}, "cotizacion_invalida"),
        ({"cotizacion_creditos": True}, "cotizacion_invalida"),
        ({"fallos_consecutivos": -1}, "fallos_invalidos"),
        ({"activa": "si"}, "activa_invalida"),
        ({"disparador": Disparador("cron")}, "tipo_desconocido"),
    ],
)
def test_rutinas_invalidas(cambios, razon):
    v = validar_rutina(_rutina(**cambios))
    assert (v.valida, v.razon) == (False, razon)


def test_validar_rutina_rechaza_otro_tipo():
    assert validar_rutina({"id": "r1"}).razon == "rutina_no_reconocida"


def test_tope_de_rutinas_activas():
    assert puede_crear_rutina(0) is True
    assert puede_crear_rutina(pol.MAX_RUTINAS_ACTIVAS - 1) is True
    assert puede_crear_rutina(pol.MAX_RUTINAS_ACTIVAS) is False
    assert puede_crear_rutina(-1) is False
    assert puede_crear_rutina(True) is False
    assert puede_crear_rutina("3") is False


# ── Próxima ejecución ─────────────────────────────────────────────────────


def test_diaria_mismo_dia_y_siguiente():
    d = _diaria(9, 0)
    assert proxima_ejecucion(d, _utc(2026, 12, 2, 13, 59)) == SLOT
    # Estrictamente posterior: en el propio horario salta al día siguiente.
    assert proxima_ejecucion(d, SLOT) == SLOT + timedelta(days=1)


def test_resultado_en_utc():
    r = proxima_ejecucion(_diaria(), _utc(2026, 12, 2, 0, 0))
    assert r.tzinfo is UTC


def test_zona_por_delante_de_utc():
    # 07:00 en Tokio = 22:00 UTC del día anterior.
    d = _diaria(7, 0, zona="Asia/Tokyo")
    assert proxima_ejecucion(d, _utc(2026, 12, 2, 21, 0)) == _utc(2026, 12, 2, 22, 0)


def test_despues_de_en_otra_zona():
    from zoneinfo import ZoneInfo

    madrid = datetime(2026, 12, 2, 14, 0, tzinfo=ZoneInfo("Europe/Madrid"))  # 13:00 UTC
    assert proxima_ejecucion(_diaria(), madrid) == SLOT


def test_semanal():
    # 2 dic 2026 es miércoles. Lunes(0) y jueves(3) a las 8:30 NY.
    d = Disparador("programado", "semanal", hora=8, minuto=30, dias_semana=(0, 3))
    assert proxima_ejecucion(d, _utc(2026, 12, 2, 12, 0)) == _utc(2026, 12, 3, 13, 30)
    assert proxima_ejecucion(d, _utc(2026, 12, 3, 13, 30)) == _utc(2026, 12, 7, 13, 30)


def test_mensual_dia_que_no_existe_usa_el_ultimo():
    d = Disparador("programado", "mensual", hora=10, dia_mes=31, zona="UTC")
    assert proxima_ejecucion(d, _utc(2026, 4, 1)) == _utc(2026, 4, 30, 10, 0)
    assert proxima_ejecucion(d, _utc(2026, 4, 30, 10, 0)) == _utc(2026, 5, 31, 10, 0)
    assert proxima_ejecucion(d, _utc(2027, 2, 1)) == _utc(2027, 2, 28, 10, 0)
    assert proxima_ejecucion(d, _utc(2028, 2, 1)) == _utc(2028, 2, 29, 10, 0)


def test_mensual_dia_15():
    d = Disparador("programado", "mensual", hora=10, dia_mes=15, zona="UTC")
    assert proxima_ejecucion(d, _utc(2026, 12, 16)) == _utc(2027, 1, 15, 10, 0)


def test_hora_que_no_existe_corre_una_hora_despues():
    # 8 mar 2026: en NY el reloj salta de 02:00 a 03:00. 02:30 no existe.
    d = _diaria(2, 30)
    r = proxima_ejecucion(d, _utc(2026, 3, 7, 12, 0))
    assert r == _utc(2026, 3, 8, 7, 30)  # 03:30 EDT
    assert proxima_ejecucion(d, r) == _utc(2026, 3, 9, 6, 30)  # 02:30 EDT


def test_hora_repetida_corre_una_sola_vez():
    # 1 nov 2026: en NY 01:30 ocurre dos veces. Solo la primera (EDT).
    d = _diaria(1, 30)
    primera = proxima_ejecucion(d, _utc(2026, 10, 31, 12, 0))
    assert primera == _utc(2026, 11, 1, 5, 30)
    siguiente = proxima_ejecucion(d, primera)
    assert siguiente == _utc(2026, 11, 2, 6, 30)  # no la de 06:30 UTC del día 1


def test_hora_local_estable_a_traves_del_cambio_de_horario():
    d = _diaria(9, 0)
    antes = proxima_ejecucion(d, _utc(2026, 10, 30, 0, 0))
    despues = proxima_ejecucion(d, _utc(2026, 11, 2, 0, 0))
    assert antes.hour == 13 and despues.hour == 14  # 9:00 EDT y 9:00 EST


def test_proxima_ejecucion_rechaza_entradas_malas():
    with pytest.raises(ValueError):
        proxima_ejecucion(_diaria(), datetime(2026, 12, 2, 9, 0))  # sin zona
    with pytest.raises(ValueError):
        proxima_ejecucion(Disparador("programado", "diaria"), SLOT)
    with pytest.raises(ValueError):
        proxima_ejecucion(Disparador("evento", evento="correo_nuevo"), SLOT)


# ── Claves ────────────────────────────────────────────────────────────────


def test_clave_disparo_normaliza_a_utc():
    from zoneinfo import ZoneInfo

    local = SLOT.astimezone(ZoneInfo(NY))
    assert clave_disparo("r1", local) == clave_disparo("r1", SLOT) == "rutina:r1:2026-12-02T14:00Z"
    with pytest.raises(ValueError):
        clave_disparo("r1", datetime(2026, 12, 2, 14, 0))


def test_clave_evento():
    assert clave_disparo_evento("r1", "msg-9") == "rutina:r1:evento:msg-9"


# ── Decisión: horario ─────────────────────────────────────────────────────


def test_borrador_en_su_horario_se_ejecuta(flag_on):
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT + timedelta(minutes=2), slot=SLOT)
    assert d.accion == ACCION_EJECUTAR
    assert d.razon == "clase_lectura_o_borrador"
    assert d.clave == "rutina:r1:2026-12-02T14:00Z"


def test_ya_disparado_no_repite(flag_on):
    clave = clave_disparo("r1", SLOT)
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=SLOT, claves_ya_disparadas={clave})
    assert (d.accion, d.razon, d.clave) == (ACCION_OMITIR, "ya_disparado", clave)


def test_slot_que_no_corresponde_no_fabrica_clave_nueva(flag_on):
    for falso in (
        SLOT + timedelta(minutes=1),
        SLOT + timedelta(seconds=30),
        SLOT - timedelta(hours=1),
    ):
        d = decidir_disparo(rutina=_rutina(), ahora=SLOT + timedelta(minutes=5), slot=falso)
        assert (d.accion, d.razon, d.clave) == (ACCION_OMITIR, "slot_no_corresponde", None)


def test_slot_futuro(flag_on):
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT - timedelta(minutes=1), slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "slot_futuro")


def test_sin_recuperacion_en_lote(flag_on):
    limite = SLOT + pol.TOLERANCIA_RETRASO
    assert decidir_disparo(rutina=_rutina(), ahora=limite, slot=SLOT).accion == ACCION_EJECUTAR
    d = decidir_disparo(rutina=_rutina(), ahora=limite + timedelta(seconds=1), slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "slot_vencido")
    assert d.clave == clave_disparo("r1", SLOT)


@pytest.mark.parametrize("slot", [None, datetime(2026, 12, 2, 14, 0)])
def test_slot_ausente_o_sin_zona(flag_on, slot):
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=slot)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "slot_invalido")


def test_ahora_sin_zona(flag_on):
    d = decidir_disparo(rutina=_rutina(), ahora=datetime(2026, 12, 2, 14, 0), slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "ahora_sin_zona")


def test_programada_con_evento_id(flag_on):
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=SLOT, evento_id="x")
    assert d.razon == "evento_en_rutina_programada"


def test_pausada_y_pausada_por_fallos(flag_on):
    assert (
        decidir_disparo(rutina=_rutina(activa=False), ahora=SLOT, slot=SLOT).razon
        == "rutina_pausada"
    )
    r = _rutina(fallos_consecutivos=pol.MAX_FALLOS_CONSECUTIVOS)
    assert decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT).razon == "pausada_por_fallos"


def test_rutina_invalida_se_omite(flag_on):
    d = decidir_disparo(rutina=_rutina(tipo_accion="autonomia"), ahora=SLOT, slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "rutina_invalida:tipo_no_permitido_en_rutina")


def test_borrador_con_costo_no_salta_el_tope_diario(flag_on):
    # Antes: F1 devolvía `clase_lectura_o_borrador` y la rutina cobraba 500
    # créditos al día sin aprobación ni tope. Ahora la rutina es inválida.
    r = _rutina(clase_accion="borrador", cotizacion_creditos=500)
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT, consumo_periodo_creditos=10_000)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "rutina_invalida:clase_sin_gasto_con_costo")


# ── Decisión: delegación en F1 ────────────────────────────────────────────


def test_gasto_con_f1_apagado_pide_aprobacion(flag_on, f1_off):
    r = _rutina(clase_accion="gasto", cotizacion_creditos=5)
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_PEDIR_APROBACION, "autonomia_desactivada")
    assert d.clave == clave_disparo("r1", SLOT)


def test_borrador_con_f1_apagado_tambien_pide_aprobacion(flag_on, f1_off):
    # F1 apagado = todo humano, también para rutinas de borrador.
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=SLOT)
    assert (d.accion, d.razon) == (ACCION_PEDIR_APROBACION, "autonomia_desactivada")


def test_envio_siempre_pide_aprobacion(flag_on):
    cfg = SimpleNamespace(nivel=4, tope_por_accion=None, tope_periodo=None, umbral_creditos=None)
    r = _rutina(clase_accion="envio", tipo_accion="seguimiento_lead", cotizacion_creditos=1)
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT, config_autonomia=cfg)
    assert (d.accion, d.razon) == (ACCION_PEDIR_APROBACION, "envio_siempre_humano")


@pytest.mark.parametrize("tipo", ["destructiva", "envio_tercero"])
def test_tipos_siempre_humanos_piden_aprobacion(flag_on, tipo):
    cfg = SimpleNamespace(nivel=4, tope_por_accion=None, tope_periodo=None, umbral_creditos=None)
    r = _rutina(tipo_accion=tipo, clase_accion="lectura")
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT, config_autonomia=cfg)
    assert (d.accion, d.razon) == (ACCION_PEDIR_APROBACION, "tipo_siempre_humano")


def test_gasto_l2_bajo_umbral_se_ejecuta(flag_on):
    cfg = SimpleNamespace(nivel=2, tope_por_accion=None, tope_periodo=None, umbral_creditos=None)
    r = _rutina(clase_accion="gasto", cotizacion_creditos=5)
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT, config_autonomia=cfg)
    assert (d.accion, d.razon, d.notificar) == (ACCION_EJECUTAR, "l2_bajo_umbral", False)


def test_gasto_supera_tope_diario_pide_aprobacion(flag_on):
    cfg = SimpleNamespace(nivel=4, tope_por_accion=None, tope_periodo=None, umbral_creditos=None)
    r = _rutina(clase_accion="gasto", cotizacion_creditos=10)
    d = decidir_disparo(
        rutina=r, ahora=SLOT, slot=SLOT, config_autonomia=cfg, consumo_periodo_creditos=95
    )
    assert (d.accion, d.razon) == (ACCION_PEDIR_APROBACION, "supera_tope_diario")


def test_l3_ejecuta_y_notifica(flag_on):
    cfg = SimpleNamespace(nivel=3, tope_por_accion=None, tope_periodo=None, umbral_creditos=None)
    r = _rutina(clase_accion="gasto", cotizacion_creditos=20)
    d = decidir_disparo(rutina=r, ahora=SLOT, slot=SLOT, config_autonomia=cfg)
    assert (d.accion, d.notificar) == (ACCION_EJECUTAR, True)
    assert proposito_canal(d) == "aviso"


def test_delega_en_f1_con_los_mismos_argumentos(flag_on, monkeypatch):
    vistos = {}

    def falso(**kw):
        vistos.update(kw)
        return pol.DecisionPolitica(True, "humana", "espia")

    monkeypatch.setattr(pol, "evaluar_politica", falso)
    cfg = object()
    r = _rutina(clase_accion="gasto", cotizacion_creditos=7, tipo_accion="x")
    d = decidir_disparo(
        rutina=r,
        ahora=SLOT,
        slot=SLOT,
        config_autonomia=cfg,
        consumo_periodo_creditos=3,
        destinatario_autorizado=False,
    )
    assert d.razon == "espia"
    assert vistos == dict(
        tipo_accion="x",
        cotizacion_creditos=7,
        config=cfg,
        consumo_periodo_creditos=3,
        destinatario_autorizado=False,
        clase_accion="gasto",
    )


def test_f1_no_se_consulta_si_se_omite(flag_on, monkeypatch):
    def explota(**kw):
        raise AssertionError("no debía llamarse")

    monkeypatch.setattr(pol, "evaluar_politica", explota)
    clave = clave_disparo("r1", SLOT)
    d = decidir_disparo(rutina=_rutina(), ahora=SLOT, slot=SLOT, claves_ya_disparadas={clave})
    assert d.accion == ACCION_OMITIR


# ── Decisión: eventos ─────────────────────────────────────────────────────


def _rutina_evento(**kw):
    return _rutina(disparador=Disparador("evento", evento="correo_nuevo"), **kw)


def test_evento_se_ejecuta_y_reentrega_no_duplica(flag_on):
    d = decidir_disparo(rutina=_rutina_evento(), ahora=SLOT, evento_id=" msg-1 ")
    assert (d.accion, d.clave) == (ACCION_EJECUTAR, "rutina:r1:evento:msg-1")
    d2 = decidir_disparo(
        rutina=_rutina_evento(), ahora=SLOT, evento_id="msg-1", claves_ya_disparadas={d.clave}
    )
    assert (d2.accion, d2.razon) == (ACCION_OMITIR, "ya_disparado")


@pytest.mark.parametrize("evento_id", [None, "", "   ", 5])
def test_evento_sin_id(flag_on, evento_id):
    d = decidir_disparo(rutina=_rutina_evento(), ahora=SLOT, evento_id=evento_id)
    assert (d.accion, d.razon) == (ACCION_OMITIR, "evento_sin_id")


def test_evento_con_slot(flag_on):
    d = decidir_disparo(rutina=_rutina_evento(), ahora=SLOT, slot=SLOT, evento_id="m")
    assert d.razon == "slot_en_rutina_de_evento"


def test_tope_de_disparos_por_evento(flag_on):
    tope = pol.MAX_DISPAROS_EVENTO_DIA
    ok = decidir_disparo(
        rutina=_rutina_evento(), ahora=SLOT, evento_id="m", disparos_evento_hoy=tope - 1
    )
    assert ok.accion == ACCION_EJECUTAR
    d = decidir_disparo(
        rutina=_rutina_evento(), ahora=SLOT, evento_id="m", disparos_evento_hoy=tope
    )
    assert (d.accion, d.razon) == (ACCION_OMITIR, "tope_disparos_evento")


@pytest.mark.parametrize("contador", [-1, "3", True, None])
def test_contador_de_eventos_invalido(flag_on, contador):
    d = decidir_disparo(
        rutina=_rutina_evento(), ahora=SLOT, evento_id="m", disparos_evento_hoy=contador
    )
    assert (d.accion, d.razon) == (ACCION_OMITIR, "contador_invalido")


# ── Canal F35 ─────────────────────────────────────────────────────────────


def test_proposito_canal():
    D = pol.DecisionDisparo
    assert proposito_canal(D(ACCION_PEDIR_APROBACION, "x")) == "aprobacion"
    assert proposito_canal(D(ACCION_EJECUTAR, "x", notificar=True)) == "aviso"
    assert proposito_canal(D(ACCION_EJECUTAR, "x")) is None
    assert proposito_canal(D(ACCION_OMITIR, "x")) is None


def test_propositos_existen_en_f35():
    from agent.canales import PROPOSITOS_WHATSAPP

    assert {"aprobacion", "aviso"} <= PROPOSITOS_WHATSAPP


# ── Resultado y pausa por fallos ──────────────────────────────────────────


def test_exito_reinicia_contador():
    r, pausada = registrar_resultado(_rutina(fallos_consecutivos=2), True)
    assert (r.fallos_consecutivos, r.activa, pausada) == (0, True, False)


def test_fallos_pausan_una_sola_vez():
    r = _rutina()
    avisos = []
    for _ in range(pol.MAX_FALLOS_CONSECUTIVOS + 2):
        r, pausada = registrar_resultado(r, False)
        avisos.append(pausada)
    assert r.activa is False
    assert avisos.count(True) == 1
    assert avisos[pol.MAX_FALLOS_CONSECUTIVOS - 1] is True


def test_exito_no_estricto_cuenta_como_fallo():
    r, _ = registrar_resultado(_rutina(), "ok")
    assert r.fallos_consecutivos == 1


def test_registrar_no_muta_la_original():
    original = _rutina()
    registrar_resultado(original, False)
    assert original.fallos_consecutivos == 0


# ── Copy ──────────────────────────────────────────────────────────────────


def test_copy_programado():
    assert describir_disparador(_diaria(9, 5)) == f"Todos los días a las 09:05 ({NY})."
    semanal = Disparador("programado", "semanal", hora=8, minuto=30, dias_semana=(3, 0))
    assert describir_disparador(semanal) == f"Cada lunes y jueves a las 08:30 ({NY})."
    tres = Disparador("programado", "semanal", hora=8, dias_semana=(4, 0, 2))
    assert describir_disparador(tres) == f"Cada lunes, miércoles y viernes a las 08:00 ({NY})."
    uno = Disparador("programado", "semanal", hora=8, dias_semana=(5,))
    assert describir_disparador(uno) == f"Cada sábado a las 08:00 ({NY})."
    todos = Disparador("programado", "semanal", hora=8, dias_semana=tuple(range(7)))
    assert describir_disparador(todos) == f"Todos los días a las 08:00 ({NY})."
    assert (
        describir_disparador(Disparador("programado", "mensual", hora=10, dia_mes=15))
        == f"El día 15 de cada mes a las 10:00 ({NY})."
    )
    assert "último" in describir_disparador(
        Disparador("programado", "mensual", hora=10, dia_mes=30)
    )


def test_copy_evento_e_invalido():
    assert describir_disparador(Disparador("evento", evento="correo_nuevo")) == (
        "Cuando llegue un correo nuevo."
    )
    assert describir_disparador(Disparador("cron")) == "Rutina sin horario válido."


def test_copy_sin_tono_marketinero():
    textos = [describir_disparador(Disparador("evento", evento=e)) for e in EVENTOS]
    textos.append(describir_disparador(_diaria()))
    for t in textos:
        assert "¡" not in t
        assert "recomendamos" not in t.lower()
        assert "te sugerimos" not in t.lower()


# ── Aislamiento ───────────────────────────────────────────────────────────

_PROHIBIDOS = (
    "agent.scheduler",
    "agent.automation",
    "agent.memory",
    "agent.main",
    "agent.brain",
    "agent.billing",
    "agent.envio_gate",
    "agent.providers",
    "agent.canales",
    "apscheduler",
    "sqlalchemy",
    "httpx",
)


def test_no_importa_scheduler_db_envio_ni_billing():
    raiz = Path(rutinas.__file__).parent
    for archivo in raiz.glob("*.py"):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            nombres = []
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                nombres = [nodo.module]
            for n in nombres:
                assert not n.startswith(_PROHIBIDOS), f"{archivo.name} importa {n}"


def test_importar_no_arrastra_modulos_pesados():
    codigo = (
        "import sys, agent.rutinas;"
        "print(sorted(m for m in sys.modules if m.startswith(('agent', 'sqlalchemy', 'apscheduler'))))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[1],
    ).stdout
    assert "sqlalchemy" not in salida
    assert "apscheduler" not in salida
    assert "agent.memory" not in salida
    assert "agent.scheduler" not in salida


def test_main_no_cablea_rutinas():
    raiz = Path(__file__).resolve().parents[1] / "agent"
    for nombre in ("main.py", "scheduler.py", "brain.py"):
        assert "rutinas" not in (raiz / nombre).read_text(encoding="utf-8")
