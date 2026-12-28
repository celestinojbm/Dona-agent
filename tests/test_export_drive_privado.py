# tests/test_export_drive_privado.py — El export financiero no se publica (roadmap 7.6 · A10)

"""
El comando "dona exporta" sube el CSV de transacciones al Drive del usuario.
Antes lo compartía con "cualquiera con el enlace" sin preguntar (hallazgo A10).

Cubre:
  - El flujo real del webhook: el CSV se sube, NO se crea ningún permiso en
    Drive y el enlace que recibe el usuario es el privado de la subida.
  - Lo mismo cuando no se puede adjuntar por WhatsApp y solo queda el enlace.
  - Guardia sobre `agent/` y `enhanced/`: `confirmado_por_usuario` solo se
    puede pasar desde una función `confirmar_*` (CLAUDE.md §3.1).

No cubre el `preparar_/confirmar_` para compartir: todavía no existe (F27).
"""

import ast
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip(
    "apscheduler",
    reason="apscheduler no instalado: el flujo del webhook requiere main.py importable",
)

RAIZ = Path(__file__).resolve().parent.parent
TELEFONO = "5551234567"
ENLACE_PRIVADO = "https://drive.google.com/file/d/F1/view"
SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
CSV = b"fecha,tipo,monto\n2026-10-01,venta,100\n"


def _respuesta(status: int, datos: dict):
    r = MagicMock()
    r.status_code = status
    r.json = MagicMock(return_value=datos)
    r.text = str(datos)
    return r


def _cliente_drive():
    """AsyncClient falso: acepta cualquier llamada y las deja registradas."""
    cliente = MagicMock()
    subida = _respuesta(200, {"id": "F1", "name": "t.csv", "webViewLink": ENLACE_PRIVADO})
    cliente.post = AsyncMock(return_value=subida)
    cliente.get = AsyncMock(return_value=_respuesta(200, {"webViewLink": ENLACE_PRIVADO}))
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=cliente)
    ctx.__aexit__ = AsyncMock(return_value=None)
    return ctx, cliente


async def _exportar(adjunto_ok: bool):
    """Pasa "dona exporta" por el webhook real con Drive y proveedor simulados."""
    from agent.providers.base import MensajeEntrante

    msg = MensajeEntrante(
        telefono=TELEFONO, texto="dona exporta", mensaje_id="wamid.export.1", es_propio=False,
    )
    proveedor = MagicMock()
    proveedor.parsear_webhook = AsyncMock(return_value=[msg])
    proveedor.enviar_mensaje = AsyncMock(return_value=True)
    proveedor.enviar_documento = AsyncMock(return_value=adjunto_ok)
    ctx, cliente = _cliente_drive()

    with patch("agent.main.proveedor", proveedor), \
         patch("agent.main._mensaje_ya_procesado", new=AsyncMock(return_value=False)), \
         patch("agent.main._dentro_de_limite", return_value=True), \
         patch("agent.main.es_onboarding_activo", new=AsyncMock(return_value=False)), \
         patch("agent.reporting.exportar_transacciones_csv", new=AsyncMock(return_value=CSV)), \
         patch("agent.google_drive._token", new=AsyncMock(return_value="fake-token")), \
         patch("agent.google_drive.httpx.AsyncClient", return_value=ctx):
        from agent.main import procesar_webhook
        await procesar_webhook(MagicMock())

    textos = [llamada.args[1] for llamada in proveedor.enviar_mensaje.call_args_list]
    return cliente, textos


def _llamadas_a_drive(cliente) -> list[str]:
    """URLs de Drive que se llamaron, sea por POST o por GET."""
    llamadas = cliente.post.call_args_list + cliente.get.call_args_list
    return [c.args[0] for c in llamadas if "googleapis.com" in c.args[0] and "/drive/" in c.args[0]]


class TestExportNoSePublica:
    @pytest.mark.asyncio
    async def test_sube_el_csv_y_no_crea_permisos(self):
        cliente, textos = await _exportar(adjunto_ok=True)

        # La única llamada a Drive es la subida: nadie crea un permiso ni
        # vuelve a pedir el enlace "compartido".
        assert _llamadas_a_drive(cliente) == [SUBIDA]
        # El usuario recibe el enlace privado de su propia subida.
        assert f"También lo guardé en tu Drive: {ENLACE_PRIVADO}" in textos

    @pytest.mark.asyncio
    async def test_sin_adjunto_el_enlace_sigue_siendo_privado(self):
        """Si WhatsApp no deja adjuntar, el enlace de Drive es lo único que llega."""
        cliente, textos = await _exportar(adjunto_ok=False)

        assert _llamadas_a_drive(cliente) == [SUBIDA]
        assert any(ENLACE_PRIVADO in t and "lo subí a tu Drive" in t for t in textos)


# ── Guardia: quién puede confirmar un enlace público ───────────────────────


def _infracciones(fuente: str, ruta: str) -> list[str]:
    """Llamadas a `compartir_con_link` que publican fuera de un `confirmar_*`."""
    encontradas: list[str] = []

    def visitar(nodo: ast.AST, funcion: str) -> None:
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcion = nodo.name
        if isinstance(nodo, ast.Call):
            llamado = nodo.func
            nombre = getattr(llamado, "attr", None) or getattr(llamado, "id", None)
            # Cualquier argumento más allá de (telefono, file_id) puede ser la
            # confirmación: keyword explícito, `**kwargs` o un tercer posicional.
            if (
                nombre == "compartir_con_link"
                and (nodo.keywords or len(nodo.args) > 2)
                and not funcion.startswith("confirmar_")
            ):
                encontradas.append(f"{ruta}:{nodo.lineno} en {funcion or '<módulo>'}()")
        for hijo in ast.iter_child_nodes(nodo):
            visitar(hijo, funcion)

    visitar(ast.parse(fuente), "")
    return encontradas


class TestSoloConfirmarPublica:
    def test_el_codigo_no_publica_fuera_de_confirmar(self):
        infracciones: list[str] = []
        for carpeta in ("agent", "enhanced"):
            for archivo in sorted((RAIZ / carpeta).rglob("*.py")):
                infracciones += _infracciones(
                    archivo.read_text(encoding="utf-8"), str(archivo.relative_to(RAIZ))
                )
        assert infracciones == [], (
            "compartir_con_link solo puede recibir confirmado_por_usuario desde "
            f"una función confirmar_*: {infracciones}"
        )

    @pytest.mark.parametrize("llamada", [
        "await compartir_con_link(t, f, confirmado_por_usuario=True)",
        "await google_drive.compartir_con_link(t, f, confirmado_por_usuario=ok)",
        "await compartir_con_link(t, f, **opciones)",
        "await compartir_con_link(t, f, True)",
    ])
    def test_la_guardia_detecta_una_publicacion_fuera_de_confirmar(self, llamada):
        fuente = f"async def exportar(t, f, ok, opciones):\n    return {llamada}\n"
        assert _infracciones(fuente, "x.py") == ["x.py:2 en exportar()"]

    def test_la_guardia_permite_confirmar_y_la_llamada_sin_confirmacion(self):
        fuente = (
            "async def confirmar_compartir_entregable(t, f):\n"
            "    return await compartir_con_link(t, f, confirmado_por_usuario=True)\n"
            "async def exportar(t, f):\n"
            "    return await compartir_con_link(t, f)\n"
        )
        assert _infracciones(fuente, "x.py") == []
