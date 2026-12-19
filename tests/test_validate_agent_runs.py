from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts.validate_agent_runs import validar_agent_runs


def copiar_agent_runs(tmp_path: Path) -> Path:
    origen = Path("docs/ops/agent-runs")
    destino = tmp_path / "agent-runs"
    shutil.copytree(origen, destino)
    return destino


def test_valida_index_y_ledgers_actuales() -> None:
    resultado = validar_agent_runs(Path("docs/ops/agent-runs"))

    assert resultado.ok is True
    assert resultado.total_runs >= 4
    assert resultado.errores == []


def run_minimo(run_id: str) -> dict[str, object]:
    return {
        "run_id": run_id,
        "fecha": "2026-05-25",
        "riesgo": "MEDIUM",
        "estado": "merged",
        "objetivo": "Probar que los runs nuevos requieren carpeta y ledgers mínimos.",
        "branch": "docs/test",
        "pr": 99,
        "commit": "abc1234",
        "agentes": ["Hermes"],
        "archivos_resumen": ["docs/ops/agent-runs/index.json"],
        "verificaciones": ["pytest: esperado"],
        "costo_estimado": "bajo",
        "riesgos_residuales": ["ninguno para test"],
        "proxima_accion": "Corregir ledgers faltantes.",
    }


def test_falla_si_un_run_del_index_no_tiene_carpeta(tmp_path: Path) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    data["runs"].append(run_minimo("2026-05-25-pr99-run-sin-carpeta"))
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("falta carpeta" in error for error in resultado.errores)


def test_falla_si_un_run_nuevo_no_tiene_ledgers_minimos(tmp_path: Path) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    data["runs"].append(run_minimo("2026-05-25-pr99-run-sin-ledgers"))
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (agent_runs / "2026-05-25-pr99-run-sin-ledgers").mkdir()

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("run-ledger.md" in error for error in resultado.errores)
    assert any("cost-ledger.md" in error for error in resultado.errores)
    assert any("tool-ledger.md" in error for error in resultado.errores)


def test_falla_si_index_contiene_patron_de_secret(tmp_path: Path) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    index_path = agent_runs / "index.json"
    texto = index_path.read_text(encoding="utf-8")
    nombre_campo = "api" + "_key"
    valor = "live" + "_credential_" + "1234567890"
    index_path.write_text(texto.replace("Indice estatico", f"{nombre_campo}: {valor}"), encoding="utf-8")

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("posible secret" in error.lower() for error in resultado.errores)


def test_falla_si_falta_campo_requerido_en_index(tmp_path: Path) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    del data["runs"][0]["proxima_accion"]
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("proxima_accion" in error for error in resultado.errores)


def test_falla_si_hay_run_id_duplicado(tmp_path: Path) -> None:
    """Dos entradas con el mismo run_id corrompen el ledger (evidencia
    ambigua). Propuesto por el scout autónomo de Phase 4 (2026-06-12)."""
    agent_runs = copiar_agent_runs(tmp_path)
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    # Duplicar un run EXISTENTE: su carpeta/ledgers ya existen, así que el
    # único error nuevo posible es el run_id duplicado.
    data["runs"].append(dict(data["runs"][0]))
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("run_id duplicado" in error for error in resultado.errores)


def _reescribir_primer_run(agent_runs: Path, **cambios: object) -> None:
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    data["runs"][0].update(cambios)
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_run_id_que_sale_del_directorio_no_valida_ledgers_ajenos(tmp_path: Path) -> None:
    """Un run_id con '..' apuntaba a una carpeta fuera de agent-runs: el
    validador aceptaba sus ledgers y el escaneo de secretos (solo subcarpetas
    directas) no los recorría. Debe rechazarse antes de tocar el disco."""
    agent_runs = copiar_agent_runs(tmp_path)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    nombre_campo = "api" + "_key"
    valor = "live" + "_credential_" + "1234567890"
    for ledger in ("run-ledger.md", "cost-ledger.md", "tool-ledger.md"):
        (fuera / ledger).write_text(f"{nombre_campo}: {valor}\n", encoding="utf-8")
    index_path = agent_runs / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))
    data["runs"].append(run_minimo("../fuera"))
    index_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("run_id inválido" in error and "'../fuera'" in error for error in resultado.errores)


@pytest.mark.parametrize(
    "run_id",
    [
        "/tmp/run",
        "2026-05-25-pr99/../../fuera",
        "2026-05-25-pr99-Mayusculas",
        "2026-05-25-pr99_guion_bajo",
        "2026-05-25-",
        "pr99-sin-fecha",
        "",
    ],
)
def test_run_id_fuera_de_convencion_falla(tmp_path: Path, run_id: str) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    _reescribir_primer_run(agent_runs, run_id=run_id)

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("run_id inválido" in error for error in resultado.errores)


@pytest.mark.parametrize("run_id", [123, None, ["2026-05-24-pr48-next-required-action"]])
def test_run_id_no_string_falla_en_vez_de_saltarse_la_carpeta(
    tmp_path: Path, run_id: object
) -> None:
    """Antes, un run_id no-string no verificaba carpeta ni ledgers y el run
    pasaba sin error."""
    agent_runs = copiar_agent_runs(tmp_path)
    _reescribir_primer_run(agent_runs, run_id=run_id)

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("run_id debe ser string" in error for error in resultado.errores)


@pytest.mark.parametrize("pr", [True, False, "99", 99.0, None])
def test_pr_debe_ser_entero_y_no_booleano(tmp_path: Path, pr: object) -> None:
    agent_runs = copiar_agent_runs(tmp_path)
    _reescribir_primer_run(agent_runs, pr=pr)

    resultado = validar_agent_runs(agent_runs)

    assert resultado.ok is False
    assert any("pr debe ser entero" in error for error in resultado.errores)


def test_todas_las_carpetas_de_runs_cumplen_la_convencion() -> None:
    """Las carpetas existentes (indexadas o no) siguen YYYY-MM-DD-<tipo>-<slug>;
    si no, el patrón del validador rechazaría runs legítimos al indexarlos."""
    from scripts.validate_agent_runs import PATRON_RUN_ID

    carpetas = [p.name for p in Path("docs/ops/agent-runs").iterdir() if p.is_dir()]

    assert carpetas
    assert [c for c in carpetas if not PATRON_RUN_ID.fullmatch(c)] == []
