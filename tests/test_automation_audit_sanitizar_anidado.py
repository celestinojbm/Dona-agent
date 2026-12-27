# tests/test_automation_audit_sanitizar_anidado.py
#
# Sanitizado recursivo del audit log (roadmap Launch Readiness · 8.1, A12).
#
# `sanitizar_payload` solo miraba los dicts que estaban directamente dentro de
# una lista: en listas de listas, tuplas o sets, el teléfono, el correo o el
# token llegaban completos a `payload_summary`.

import importlib
import json
from collections import UserDict, deque
from enum import Enum

import pytest

import agent.memory
from agent.automation import audit

TEL = "5215551234567"
SENSIBLE = {"telefono": TEL, "token": "tok_secreto", "tipo": "x"}


@pytest.mark.parametrize(
    "valor",
    [
        [[SENSIBLE]],
        [[[SENSIBLE]]],
        (SENSIBLE,),
        [(SENSIBLE,)],
        {"filas": [[SENSIBLE]]},
        UserDict(SENSIBLE),
        [UserDict(SENSIBLE)],
        deque([SENSIBLE]),
        {"a": SENSIBLE}.values(),
    ],
    ids=[
        "lista2", "lista3", "tupla", "tupla_en_lista", "dict_lista2",
        "mapping", "mapping_en_lista", "deque", "dict_values",
    ],
)
def test_claves_prohibidas_se_descartan_en_cualquier_contenedor(valor):
    # Se serializa igual que registrar_evento: lo que importa es lo persistido.
    texto = json.dumps(audit.sanitizar_payload({"datos": valor}), default=str)
    assert TEL not in texto
    assert "tok_secreto" not in texto
    assert '"tipo": "x"' in texto  # lo no sensible sobrevive


class _CampoStr(str, Enum):
    TELEFONO = "telefono"


class _Campo(Enum):
    TELEFONO = "telefono"


@pytest.mark.parametrize("clave", [_CampoStr.TELEFONO, _Campo.TELEFONO, b"telefono"])
def test_clave_prohibida_se_descarta_aunque_no_sea_str_plano(clave):
    out = audit.sanitizar_payload({"filas": [{clave: TEL, "tipo": "x"}]})
    assert out == {"filas": [{"tipo": "x"}]}


def test_bytes_no_se_tratan_como_coleccion():
    assert audit.sanitizar_payload({"a": b"abc"}) == {"a": b"abc"}


def test_strings_largos_se_truncan_en_listas_anidadas_tuplas_y_sets():
    out = audit.sanitizar_payload(
        {"a": [["b" * 500]], "b": ("b" * 500,), "c": {"b" * 500}}
    )
    assert out == {"a": [["b" * 200]], "b": ["b" * 200], "c": ["b" * 200]}


def test_tope_de_20_elementos_en_listas_anidadas_y_tuplas():
    out = audit.sanitizar_payload({"a": [list(range(25))], "b": tuple(range(25))})
    assert out["a"] == [list(range(20))]
    assert out["b"] == list(range(20))


def test_lista_de_ids_se_trunca_como_un_id_suelto():
    out = audit.sanitizar_payload({"customer_id_short": ["cus_" + "a" * 30, "cus_b"]})
    assert out["customer_id_short"] == ["cus_aaaaaaaa...", "cus_b"]


def test_exceso_de_profundidad_se_omite_sin_filtrar():
    valor = SENSIBLE
    for _ in range(50):
        valor = [valor]
    texto = json.dumps(audit.sanitizar_payload({"datos": valor}))
    assert TEL not in texto
    assert audit._MARCA_PROFUNDIDAD in texto


def test_no_modifica_el_payload_original():
    payload = {"datos": [[dict(SENSIBLE)]]}
    audit.sanitizar_payload(payload)
    assert payload == {"datos": [[SENSIBLE]]}


@pytest.fixture
async def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'audit.db'}")
    import agent.automation.audit as _au
    import agent.automation.models as _am
    import agent.business.models as _bm
    importlib.reload(agent.memory)
    importlib.reload(_bm)
    importlib.reload(_am)
    importlib.reload(_au)
    await agent.memory.inicializar_db()
    return _au


async def _registrar_y_leer(db, payload) -> str:
    from agent.automation.models import AuditLogAutomatizacion

    log_id = await db.registrar_evento(
        evento="high_execution_failed", telefono=TEL, riesgo="high", payload=payload
    )
    assert log_id > 0
    async with agent.memory.async_session() as session:
        return (await session.get(AuditLogAutomatizacion, log_id)).payload_summary


async def test_payload_anidado_se_persiste_sin_pii(db):
    summary = await _registrar_y_leer(db, {"intentos": [[SENSIBLE], (SENSIBLE,)]})
    assert json.loads(summary) == {"intentos": [[{"tipo": "x"}], [{"tipo": "x"}]]}


async def test_referencia_circular_no_pierde_el_evento(db):
    ciclo: list = [{"tipo": "x"}]
    ciclo.append(ciclo)
    summary = await _registrar_y_leer(db, {"ciclo": ciclo, "ok": 1})
    assert json.loads(summary)["ok"] == 1


async def test_claves_no_string_no_pierden_el_evento(db):
    summary = await _registrar_y_leer(db, {1: "a", "b": 2, ("c", 3): "d"})
    assert json.loads(summary) == {"1": "a", "b": 2, "('c', 3)": "d"}
