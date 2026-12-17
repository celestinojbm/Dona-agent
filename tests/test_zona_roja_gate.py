"""Verificación del gate de CI «Zona roja (human-reviewed)».

Ejecuta el script REAL de `.github/workflows/zona-roja.yml` (el bloque `run`
del paso, leído del YAML) con un `gh` falso en el PATH que devuelve la lista de
archivos y etiquetas de una PR simulada. Así se prueba el gate tal como corre
en GitHub, no una copia de su lógica.

También comprueba que la lista ROJA del workflow y la §3 de
`docs/ops/zonificacion-autonomia.md` estén sincronizadas, como exige el
propio workflow.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
WORKFLOW = RAIZ / ".github" / "workflows" / "zona-roja.yml"
ZONIFICACION = RAIZ / "docs" / "ops" / "zonificacion-autonomia.md"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("jq") is None,
    reason="el gate necesita bash y jq (presentes en ubuntu-latest)",
)

GH_FALSO = """#!/usr/bin/env bash
# gh falso: responde lo que el gate pide por la API con datos de la PR simulada.
args="$*"
case "$args" in
  *"-X DELETE"*) echo "$args" >> "$FAKE_DIR/borrados.log" ;;
  *"/files"*) cat "$FAKE_DIR/archivos.jsonl" ;;
  *"/labels"*) cat "$FAKE_DIR/etiquetas.txt" ;;
  *) echo "gh falso: llamada no esperada: $args" >&2; exit 2 ;;
esac
"""


def _script_del_gate() -> str:
    datos = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    pasos = datos["jobs"]["zona-roja"]["steps"]
    return next(p["run"] for p in pasos if "run" in p)


def _rojos_del_workflow() -> list[str]:
    script = _script_del_gate()
    bloque = re.search(r"cat > rojos\.txt <<'EOF'\n(.*?)\n\s*EOF", script, re.S)
    assert bloque, "no se encontró la lista rojos.txt en el workflow"
    return [linea.strip() for linea in bloque.group(1).splitlines() if linea.strip()]


def _correr_gate(
    tmp_path: Path,
    archivos: list[dict],
    etiquetas: tuple[str, ...] = (),
    accion: str = "opened",
) -> subprocess.CompletedProcess:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(GH_FALSO, encoding="utf-8")
    gh.chmod(0o755)

    (tmp_path / "archivos.jsonl").write_text(
        "".join(json.dumps(a) + "\n" for a in archivos), encoding="utf-8"
    )
    (tmp_path / "etiquetas.txt").write_text(
        "".join(e + "\n" for e in etiquetas), encoding="utf-8"
    )
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()

    entorno = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "HOME": str(tmp_path),
        "FAKE_DIR": str(tmp_path),
        "GH_TOKEN": "falso",
        "REPO": "dueno/repo",
        "PR": "1",
        "ACCION": accion,
        "BASE_ANTERIOR": "",
    }
    return subprocess.run(
        ["bash", "-c", _script_del_gate()],
        cwd=trabajo,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _modificado(ruta: str, **extra) -> dict:
    return {"filename": ruta, "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b", **extra}


# --- Rutas nuevas en la zona roja -------------------------------------------


@pytest.mark.parametrize(
    "ruta",
    [
        "agent/sanitize.py",
        "agent/plantillas/politica.py",
        "agent/plantillas/__init__.py",
        "agent/plantillas/sub/nuevo.py",
    ],
)
def test_cambio_en_ruta_roja_nueva_exige_revision_humana(tmp_path, ruta):
    r = _correr_gate(tmp_path, [_modificado(ruta)])
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"::error file={ruta}::" in r.stdout
    assert "human-reviewed" in r.stdout


def test_archivo_nuevo_en_plantillas_tambien_es_rojo(tmp_path):
    r = _correr_gate(
        tmp_path, [{"filename": "agent/plantillas/politica.py", "status": "added", "patch": "+x"}]
    )
    assert r.returncode == 1
    assert "::error file=agent/plantillas/politica.py::" in r.stdout


def test_sacar_un_archivo_de_plantillas_con_renombre_es_rojo(tmp_path):
    r = _correr_gate(
        tmp_path,
        [
            {
                "filename": "agent/otro/politica.py",
                "previous_filename": "agent/plantillas/politica.py",
                "status": "renamed",
                "patch": "",
            }
        ],
    )
    assert r.returncode == 1
    assert "agent/plantillas/politica.py" in r.stdout


@pytest.mark.parametrize(
    "ruta",
    [
        "agent/plantillas.py",
        "agent/plantillas_extra/a.py",
        "agent/sanitize_helpers.py",
        "tests/agent/plantillas/a.py",
    ],
)
def test_prefijo_de_directorio_no_atrapa_rutas_vecinas(tmp_path, ruta):
    r = _correr_gate(tmp_path, [_modificado(ruta)])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no modifica archivos de la zona ROJA" in r.stdout


# --- Comportamiento de la etiqueta -------------------------------------------


@pytest.mark.parametrize("ruta", ["agent/sanitize.py", "agent/plantillas/politica.py"])
def test_etiqueta_human_reviewed_vigente_deja_pasar(tmp_path, ruta):
    r = _correr_gate(tmp_path, [_modificado(ruta)], etiquetas=("human-reviewed",))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Gate superado" in r.stdout
    assert not (tmp_path / "borrados.log").exists()


@pytest.mark.parametrize("ruta", ["agent/sanitize.py", "agent/plantillas/politica.py"])
def test_nuevo_push_retira_la_etiqueta_y_falla(tmp_path, ruta):
    r = _correr_gate(
        tmp_path, [_modificado(ruta)], etiquetas=("human-reviewed",), accion="synchronize"
    )
    assert r.returncode == 1
    borrados = (tmp_path / "borrados.log").read_text(encoding="utf-8")
    assert "labels/human-reviewed" in borrados


# --- Regresión: lo que ya cubría el gate sigue cubierto ----------------------


@pytest.mark.parametrize(
    "ruta",
    ["agent/billing.py", "agent/brain.py", ".github/workflows/tests.yml"],
)
def test_rutas_rojas_previas_siguen_exigiendo_revision(tmp_path, ruta):
    r = _correr_gate(tmp_path, [_modificado(ruta)])
    assert r.returncode == 1
    assert f"::error file={ruta}::" in r.stdout


def test_pr_solo_verde_pasa(tmp_path):
    r = _correr_gate(
        tmp_path,
        [_modificado("agent/observability.py"), _modificado("tests/test_algo_nuevo.py")],
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_quitar_assert_de_test_protegido_sigue_siendo_rojo(tmp_path):
    archivo = {
        "filename": "tests/test_billing.py",
        "status": "modified",
        "patch": "@@ -1,2 +1,1 @@\n-    assert saldo == 10\n+    pass",
    }
    r = _correr_gate(tmp_path, [archivo])
    assert r.returncode == 1


# --- Sincronía workflow ↔ §3 de la zonificación ------------------------------


def _seccion_3() -> str:
    texto = ZONIFICACION.read_text(encoding="utf-8")
    inicio = texto.index("## 3.")
    fin = texto.index("## 4.", inicio)
    return texto[inicio:fin]


def test_toda_ruta_roja_del_workflow_figura_en_la_seccion_3():
    seccion = _seccion_3()
    faltan = [r for r in _rojos_del_workflow() if f"`{r}`" not in seccion]
    assert not faltan, f"rutas del workflow ausentes en la §3: {faltan}"


def test_toda_ruta_de_la_seccion_3_figura_en_el_workflow():
    # Rutas de archivo/directorio en backticks: contienen '/', no empiezan por
    # '/' (endpoints) ni llevan comodines (`.github/workflows/*` se cubre aparte).
    candidatas = re.findall(r"`([^`\s]+)`", _seccion_3())
    rutas = {
        c
        for c in candidatas
        if "/" in c and not c.startswith("/") and "*" not in c
    }
    rojos = set(_rojos_del_workflow())
    faltan = sorted(rutas - rojos)
    assert not faltan, f"rutas de la §3 ausentes en el workflow: {faltan}"


def test_sanitize_y_plantillas_estan_en_la_lista_roja():
    rojos = _rojos_del_workflow()
    assert "agent/sanitize.py" in rojos
    assert "agent/plantillas/" in rojos
