"""F34 · Registro de auditoría y replay exportable (política pura).

Cubre: flag, validación, solo el dueño, atribución por acción (dos teléfonos con
el mismo truncado), lista blanca del detalle, cadena sha256, CSV, replay con
avisos, filas reales de `audit_log_automatizacion` y que no está cableada.
"""

from __future__ import annotations

import ast
import csv
import importlib
import io
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.auditoria import politica as p
from agent.auditoria.politica import EventoAuditoria, SolicitudExportacion

RAIZ = Path(__file__).resolve().parent.parent
MODULO = RAIZ / "agent" / "auditoria"

DUENO = "13055550199"
# Otra cuenta con el mismo truncado: 13****0199.
VECINO = "13128880199"
AHORA = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
T0 = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _flag_encendido(monkeypatch):
    monkeypatch.setenv("DONA_AUDITORIA_EXPORTABLE_ENABLED", "true")


def _ev(id_: int, evento: str = "action_created", **cambios) -> EventoAuditoria:
    base = {
        "id": id_,
        "evento": evento,
        "momento": T0 + timedelta(seconds=id_),
        "telefono_short": "13****0199",
        "accion_id": 7,
        "riesgo": "low",
        "detalle": {},
    }
    return EventoAuditoria(**{**base, **cambios})


def _sol(**cambios) -> SolicitudExportacion:
    base = {
        "propietario": DUENO,
        "solicitante": DUENO,
        "desde": T0 - timedelta(days=1),
        "hasta": T0 + timedelta(days=1),
    }
    return SolicitudExportacion(**{**base, **cambios})


def _exportar(eventos, solicitud=None, propias=frozenset({7})):
    return p.construir_exportacion(
        eventos, solicitud or _sol(), acciones_propias=propias, ahora=AHORA
    )


def _replay(eventos, **cambios):
    base = {
        "accion_id": 7,
        "propietario": DUENO,
        "solicitante": DUENO,
        "acciones_propias": frozenset({7}),
    }
    return p.replay_accion(eventos, **{**base, **cambios})


# ── Flag y decisión ───────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["", "false", "0", "si", "enabled"])
def test_flag_apagado_bloquea_todo(monkeypatch, valor):
    monkeypatch.setenv("DONA_AUDITORIA_EXPORTABLE_ENABLED", valor)
    assert p.decidir_exportacion(_sol(), AHORA).razon == "flag_apagado"
    assert _replay([_ev(1)]) is None
    with pytest.raises(PermissionError, match="flag_apagado"):
        _exportar([_ev(1)])


def test_flag_ausente_es_apagado(monkeypatch):
    monkeypatch.delenv("DONA_AUDITORIA_EXPORTABLE_ENABLED")
    assert not p.auditoria_exportable_habilitada()


@pytest.mark.parametrize("valor", ["true", " TRUE ", "1", "yes", "on"])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv("DONA_AUDITORIA_EXPORTABLE_ENABLED", valor)
    assert p.auditoria_exportable_habilitada()


def test_dueno_permitido():
    decision = p.decidir_exportacion(_sol(), AHORA)
    assert (decision.accion, decision.razon) == (p.ACCION_PERMITIR, "dueno")


@pytest.mark.parametrize(
    ("cambios", "razon"),
    [
        ({"solicitante": VECINO}, "no_es_el_dueno"),
        ({"propietario": ""}, "identidad_invalida"),
        ({"solicitante": None}, "identidad_invalida"),
        ({"propietario": "123456", "solicitante": "123456"}, "identidad_invalida"),
        ({"desde": T0.replace(tzinfo=None)}, "fecha_sin_zona"),
        ({"hasta": "2026-12-11"}, "fecha_sin_zona"),
        ({"desde": T0, "hasta": T0}, "rango_vacio"),
        ({"hasta": AHORA + timedelta(seconds=1)}, "rango_futuro"),
        ({"desde": AHORA - timedelta(days=367), "hasta": AHORA}, "rango_largo"),
        ({"accion_id": 0}, "accion_invalida"),
        ({"accion_id": True}, "accion_invalida"),
    ],
)
def test_solicitudes_bloqueadas(cambios, razon):
    solicitud = _sol(**cambios)
    decision = p.decidir_exportacion(solicitud, AHORA)
    assert (decision.accion, decision.razon) == (p.ACCION_BLOQUEAR, razon)
    with pytest.raises(PermissionError, match=razon):
        _exportar([_ev(1)], solicitud)


def test_reloj_sin_zona_bloquea():
    assert p.decidir_exportacion(_sol(), AHORA.replace(tzinfo=None)).razon == "reloj_sin_zona"


def test_rango_maximo_exacto_permitido():
    solicitud = _sol(desde=AHORA - timedelta(days=p.MAX_DIAS_RANGO), hasta=AHORA)
    assert p.decidir_exportacion(solicitud, AHORA).accion == p.ACCION_PERMITIR


# ── Atribución ────────────────────────────────────────────────────────────


def test_telefono_truncado_igual_no_filtra_eventos_de_otra_cuenta():
    assert p._short_telefono(DUENO) == p._short_telefono(VECINO)
    doc = _exportar([_ev(1), _ev(2, accion_id=99)])
    assert [e["id"] for e in doc["eventos"]] == [1]
    assert doc["excluidos"]["accion_ajena"] == 1


def test_no_atribuibles_se_excluyen_y_se_cuentan():
    doc = _exportar([_ev(1), _ev(2, accion_id=None), _ev(3, telefono_short="52****7890")])
    assert doc["total"] == 1
    assert doc["excluidos"] == {"sin_accion": 1, "accion_ajena": 0, "telefono_distinto": 1}


def test_rango_semiabierto_y_filtro_por_accion():
    solicitud = _sol(desde=T0 + timedelta(seconds=1), hasta=T0 + timedelta(seconds=3), accion_id=7)
    eventos = [_ev(0), _ev(1), _ev(2, accion_id=8), _ev(2), _ev(3)]
    doc = _exportar(eventos, solicitud, frozenset({7, 8}))
    assert [e["id"] for e in doc["eventos"]] == [1, 2]
    assert sum(doc["excluidos"].values()) == 0


@pytest.mark.parametrize("eventos", [[], [_ev(1, accion_id=99), _ev(2, accion_id=99)]])
def test_pedir_una_accion_ajena_no_revela_si_existe(eventos):
    with pytest.raises(PermissionError, match="^accion_no_encontrada$"):
        _exportar(eventos, _sol(accion_id=99))


def test_orden_por_momento_y_luego_id():
    eventos = [_ev(5, momento=T0), _ev(9, momento=T0 - timedelta(minutes=1)), _ev(3, momento=T0)]
    assert [e["id"] for e in _exportar(eventos)["eventos"]] == [9, 3, 5]


def test_id_repetido_es_error():
    with pytest.raises(ValueError, match="evento_duplicado"):
        _exportar([_ev(1), _ev(1, "action_failed")])


def test_demasiados_eventos_es_error_y_no_recorte(monkeypatch):
    monkeypatch.setattr(p, "MAX_EVENTOS", 2)
    assert _exportar([_ev(1), _ev(2)])["total"] == 2
    with pytest.raises(ValueError, match="demasiados_eventos"):
        _exportar([_ev(1), _ev(2), _ev(3)])


# ── Detalle ───────────────────────────────────────────────────────────────


def test_detalle_solo_lista_blanca():
    detalle = {
        "tipo_accion": "enviar_whatsapp",
        "creditos": 5,
        "requires_approval": True,
        "destino_masked": "13****0101",
        "clave_nueva": "ok",
    }
    fila = _exportar([_ev(1, detalle=detalle)])["eventos"][0]
    assert fila["detalle"] == {
        "creditos": 5,
        "requires_approval": True,
        "tipo_accion": "enviar_whatsapp",
    }
    assert fila["campos_omitidos"] == 2


def test_creditos_cobrados_y_devueltos_salen():
    # Claves que escriben execution.py (action_completed) y credits.py (credits_released).
    detalle = {"creditos_descontados": 5, "creditos_reembolsados": 3}
    fila = _exportar([_ev(1, "credits_released", detalle=detalle)])["eventos"][0]
    assert (fila["detalle"], fila["campos_omitidos"]) == (detalle, 0)


@pytest.mark.parametrize(
    ("clave", "valor"),
    [
        ("error", "No se pudo enviar a Ana Pérez"),
        ("razon", "ana@cafeluna.com"),
        ("motivo", "13055550199"),
        ("motivo", "tel_13055550101"),
        ("motivo", "tel:305-555-0101"),
        ("motivo", "tel_1.305.555.0101"),
        ("razon", "=HYPERLINK(1)"),
        ("error", "fallo\n"),
        ("error", "sk-abcdefghijklmnopqrstuvwx"),
        ("estado", "a" * 81),
        ("estado", ["running"]),
        ("creditos", 13055550199),
        ("creditos", True),
        ("creditos", 1.5),
        ("creditos", "5"),
        ("requires_approval", 1),
    ],
)
def test_valores_que_no_salen(clave, valor):
    fila = _exportar([_ev(1, detalle={clave: valor})])["eventos"][0]
    assert (fila["detalle"], fila["campos_omitidos"]) == ({}, 1)


def test_evento_y_riesgo_desconocidos():
    filas = _exportar([_ev(1, "algo_nuevo", riesgo="x y"), _ev(2, "Llamar a Ana")])["eventos"]
    assert [f["evento"] for f in filas] == ["algo_nuevo", "desconocido"]
    assert {f["texto"] for f in filas} == {p.TEXTO_NO_RECONOCIDO}
    assert filas[0]["riesgo"] == "desconocido"


def test_todos_los_eventos_validos_tienen_texto():
    from agent.automation.audit import EVENTOS_VALIDOS

    assert set(p.TEXTOS_EVENTO) == EVENTOS_VALIDOS


# ── Documento y verificación ──────────────────────────────────────────────


def _doc():
    return _exportar([_ev(1, detalle={"creditos": 5}), _ev(2, "action_started"), _ev(3)])


def test_cabecera_sin_telefono_completo():
    doc = _doc()
    assert doc["titular"] == "13****0199"
    assert DUENO not in p.exportacion_a_json(doc)
    assert doc["generado_en"] == "2026-12-20T12:00:00.000000+00:00"


def test_ida_y_vuelta_json_verifica():
    doc = _doc()
    texto = p.exportacion_a_json(doc)
    assert p.verificar_exportacion(texto) == p.Verificacion(True, "ok")
    assert p.verificar_exportacion(doc, huella_esperada=doc["huella_final"]).valida


def test_misma_entrada_misma_huella_en_cualquier_zona():
    et = timezone(timedelta(hours=-5))
    eventos = [_ev(1), _ev(2)]
    movidos = [replace(e, momento=e.momento.astimezone(et)) for e in reversed(eventos)]
    assert _exportar(eventos)["huella_final"] == _exportar(movidos)["huella_final"]


def test_exportacion_vacia_verifica():
    doc = _exportar([])
    assert (doc["total"], doc["eventos"]) == (0, [])
    assert p.verificar_exportacion(p.exportacion_a_json(doc)).valida


def test_editar_un_evento_rompe_la_cadena():
    doc = json.loads(p.exportacion_a_json(_doc()))
    doc["eventos"][1]["texto"] = "Otra cosa"
    assert p.verificar_exportacion(doc) == p.Verificacion(False, "cadena_rota", 2)


@pytest.mark.parametrize(
    "alterar",
    [
        lambda d: d.update(titular="52****7890"),
        lambda d: d["excluidos"].update(accion_ajena=9),
        lambda d: d.update(nota="añadida"),
        lambda d: d["eventos"].pop(0),
        lambda d: d["eventos"].reverse(),
        lambda d: d["eventos"][0].update(extra=1),
    ],
)
def test_alteraciones_detectadas(alterar):
    doc = json.loads(p.exportacion_a_json(_doc()))
    alterar(doc)
    assert p.verificar_exportacion(doc).razon == "cadena_rota"


def test_quitar_el_final_se_detecta():
    doc = _doc()
    doc["eventos"].pop()
    assert p.verificar_exportacion(doc).razon == "documento_incompleto"
    # Aunque se ajuste la huella final, el total sellado no cuadra.
    doc["huella_final"] = doc["eventos"][-1]["huella"]
    assert p.verificar_exportacion(doc).razon == "documento_incompleto"


def test_reescritura_completa_solo_se_detecta_con_huella_guardada():
    original = _doc()
    falso = _exportar([_ev(1)])
    assert p.verificar_exportacion(falso).valida
    resultado = p.verificar_exportacion(falso, huella_esperada=original["huella_final"])
    assert resultado.razon == "huella_distinta"


def test_clave_repetida_en_el_json_no_verifica():
    texto = p.exportacion_a_json(_doc())
    trampa = texto.replace('"texto":', '"texto": "Falso", "texto":', 1)
    assert json.loads(trampa) == json.loads(texto)
    assert p.verificar_exportacion(trampa).razon == "formato_invalido"


@pytest.mark.parametrize(
    ("documento", "razon"),
    [
        ("no es json", "formato_invalido"),
        ("[]", "formato_invalido"),
        ("[" * 200_000, "formato_invalido"),
        ({"formato": "otro"}, "formato_invalido"),
        ({"formato": "dona-auditoria", "version": 2}, "version_no_soportada"),
        ({"formato": "dona-auditoria", "version": 1}, "formato_invalido"),
        ({"formato": "dona-auditoria", "version": 1, "eventos": [3]}, "formato_invalido"),
        (
            {"formato": "dona-auditoria", "version": 1, "eventos": [], "x": float("nan")},
            "formato_invalido",
        ),
    ],
)
def test_documentos_invalidos(documento, razon):
    assert p.verificar_exportacion(documento).razon == razon


def test_verificar_no_depende_del_flag(monkeypatch):
    texto = p.exportacion_a_json(_doc())
    monkeypatch.delenv("DONA_AUDITORIA_EXPORTABLE_ENABLED")
    assert p.verificar_exportacion(texto).valida


def test_csv_legible_y_sin_formulas():
    eventos = [
        _ev(1, detalle={"razon": "=1+1", "creditos": -5}),
        _ev(2, "=cmd()", riesgo="@x"),
    ]
    filas = list(csv.DictReader(io.StringIO(p.exportacion_a_csv(_exportar(eventos)))))
    assert [f["n"] for f in filas] == ["1", "2"]
    assert json.loads(filas[0]["detalle"]) == {"creditos": -5}
    assert not any(v.startswith(("=", "+", "-", "@")) for f in filas for v in f.values())


# ── Replay ────────────────────────────────────────────────────────────────


def test_replay_en_orden_con_tiempos_y_sin_avisos():
    eventos = [
        _ev(10, "action_completed"),
        _ev(1, detalle={"requires_approval": True, "error": "texto libre"}),
        _ev(4, "action_approved"),
        _ev(6, "action_started"),
        _ev(7, accion_id=8),
    ]
    replay = _replay(eventos, acciones_propias=frozenset({7, 8}))
    assert [s.evento for s in replay.pasos] == [
        "action_created",
        "action_approved",
        "action_started",
        "action_completed",
    ]
    assert [s.segundos_desde_inicio for s in replay.pasos] == [0, 3, 5, 9]
    assert [s.n for s in replay.pasos] == [1, 2, 3, 4]
    assert replay.pasos[0].texto == "Dona propuso la acción"
    assert replay.pasos[0].detalle == {"requires_approval": True}
    assert replay.avisos == ()


@pytest.mark.parametrize(
    ("eventos", "avisos"),
    [
        ([_ev(1, "action_approved")], ("sin_creacion",)),
        ([_ev(1), _ev(2, "action_started")], ("sin_cierre",)),
        (
            [
                _ev(1, detalle={"requires_approval": True}),
                _ev(2, "action_started"),
                _ev(3, "action_approved"),
                _ev(4, "action_completed"),
            ],
            ("ejecutada_sin_aprobacion",),
        ),
        (
            [
                _ev(1, detalle={"requires_approval": True}),
                _ev(2, "high_confirmation_submitted"),
                _ev(3, "high_execution_claimed"),
                _ev(4, "high_execution_succeeded"),
            ],
            (),
        ),
        *(
            (
                [
                    _ev(1, detalle={"requires_approval": True}),
                    _ev(2, "high_confirmation_submitted"),
                    _ev(3, anulacion),
                    _ev(4, "action_started"),
                    _ev(5, "action_completed"),
                ],
                ("ejecutada_sin_aprobacion",),
            )
            for anulacion in ("high_confirmation_rejected", "high_send_blocked_policy")
        ),
        (
            # Flujo HIGH real: aprobada, confirmación mal escrita y luego bien.
            [
                _ev(1, detalle={"requires_approval": True}),
                _ev(2, "action_approved"),
                _ev(3, "high_confirmation_submitted"),
                _ev(4, "high_confirmation_rejected"),
                _ev(5, "high_confirmation_submitted"),
                _ev(6, "action_started"),
                _ev(7, "high_execution_claimed"),
                _ev(8, "action_completed"),
            ],
            (),
        ),
        (
            [
                _ev(1, detalle={"requires_approval": False}),
                _ev(2, "action_started"),
                _ev(3, "action_failed"),
            ],
            (),
        ),
    ],
)
def test_replay_avisos(eventos, avisos):
    assert _replay(eventos).avisos == avisos


@pytest.mark.parametrize(
    "cambios",
    [
        {"solicitante": VECINO},
        {"propietario": "", "solicitante": ""},
        {"acciones_propias": frozenset()},
        {"accion_id": 99},
        {"accion_id": True},
    ],
)
def test_replay_ajeno_o_inexistente_responde_igual(cambios):
    assert _replay([_ev(1)], **cambios) is None


# ── Filas reales ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("crudo", "detalle", "omitidos"),
    [("", {}, 0), ("{roto", {}, 1), ("[1]", {}, 1), ('{"creditos": 3}', {"creditos": 3}, 0)],
)
def test_evento_desde_fila(crudo, detalle, omitidos):
    fila = SimpleNamespace(
        id=1,
        evento="action_created",
        created_at=T0.replace(tzinfo=None),
        telefono_short="13****0199",
        accion_id=7,
        riesgo=None,
        payload_summary=crudo,
    )
    evento = p.evento_desde_fila(fila)
    assert (evento.momento, evento.riesgo, evento.detalle) == (T0, "", detalle)
    assert _exportar([evento])["eventos"][0]["campos_omitidos"] == omitidos


def test_evento_desde_fila_con_zona_se_pasa_a_utc():
    et = timezone(timedelta(hours=-5))
    fila = SimpleNamespace(
        id=1,
        evento="action_created",
        created_at=T0.astimezone(et),
        telefono_short="13****0199",
        accion_id=7,
        riesgo="low",
        payload_summary="{}",
    )
    assert p.evento_desde_fila(fila).momento.isoformat() == T0.isoformat()


async def test_con_filas_reales_de_dos_cuentas_con_el_mismo_truncado(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/f34.db")
    import agent.automation.audit as audit
    import agent.automation.models as modelos
    import agent.business.models as negocio
    import agent.memory as memory

    for modulo in (memory, negocio, modelos, audit):
        importlib.reload(modulo)
    from sqlalchemy import select

    await memory.inicializar_db()
    try:
        await audit.registrar_evento(
            evento="action_created",
            telefono=DUENO,
            accion_id=1,
            riesgo="low",
            payload={"tipo_accion": "crear_tarea", "error": "Llamar a Ana al 13055550101"},
        )
        await audit.registrar_evento(evento="action_created", telefono=VECINO, accion_id=2)
        async with memory.async_session() as sesion:
            filas = (await sesion.execute(select(modelos.AuditLogAutomatizacion))).scalars().all()
    finally:
        await memory.engine.dispose()

    assert len({f.telefono_short for f in filas}) == 1
    ahora = datetime.now(UTC) + timedelta(seconds=1)
    doc = p.construir_exportacion(
        [p.evento_desde_fila(f) for f in filas],
        _sol(desde=ahora - timedelta(days=1), hasta=ahora),
        acciones_propias={1},
        ahora=ahora,
    )
    assert [e["accion_id"] for e in doc["eventos"]] == [1]
    assert doc["eventos"][0]["detalle"] == {"tipo_accion": "crear_tarea"}
    assert "Ana" not in p.exportacion_a_json(doc)


# ── Sin cablear ───────────────────────────────────────────────────────────


def _imports(ruta: Path) -> set[str]:
    nombres: set[str] = set()
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres |= {a.name for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres |= {nodo.module} | {f"{nodo.module}.{a.name}" for a in nodo.names}
    return nombres


def test_no_esta_cableada():
    usuarios = [
        str(ruta.relative_to(RAIZ))
        for ruta in (RAIZ / "agent").rglob("*.py")
        if MODULO not in ruta.parents
        and any(f"{n}.".startswith("agent.auditoria.") for n in _imports(ruta))
    ]
    assert usuarios == []


def test_api_publica_exportada():
    import agent.auditoria as paquete

    for nombre in paquete.__all__:
        assert getattr(paquete, nombre) is getattr(p, nombre)
