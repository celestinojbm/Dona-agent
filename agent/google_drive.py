# agent/google_drive.py — Subir archivos al Google Drive del usuario

"""
Permite a Dona crear/subir archivos (PDFs, CSVs, imágenes) al Drive del usuario.
Reutiliza el token OAuth de Google Calendar.

Lo que se sube queda privado: solo lo abre el dueño de la cuenta. Hacerlo
público ("cualquiera con el enlace") exige la confirmación explícita del
usuario; ver `compartir_con_link` (roadmap 7.6 · hallazgo A10).

Requiere scope: https://www.googleapis.com/auth/drive.file
(solo da acceso a archivos creados por Dona, no al resto del Drive del usuario).
"""

import json
import logging

import httpx

logger = logging.getLogger("dona")

_DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
_DRIVE_API = "https://www.googleapis.com/drive/v3/files"


async def _token(telefono: str) -> str | None:
    """Token OAuth válido (con refresh automático)."""
    from agent.google_calendar import _obtener_token_valido
    return await _obtener_token_valido(telefono)


async def subir_archivo(
    telefono: str,
    nombre: str,
    contenido: bytes,
    mime_type: str = "application/octet-stream",
    carpeta_id: str | None = None,
    descripcion: str = "",
) -> dict | None:
    """
    Sube un archivo al Drive del usuario usando multipart upload.

    Args:
        telefono: usuario dueño del Drive
        nombre: nombre del archivo (ej: "cotizacion_123.pdf")
        contenido: bytes del archivo
        mime_type: MIME type (ej: "application/pdf", "text/csv")
        carpeta_id: si se indica, sube dentro de esa carpeta; si no, raíz
        descripcion: descripción opcional del archivo

    Returns:
        dict con {id, name, webViewLink, webContentLink} o None si falló.
    """
    tok = await _token(telefono)
    if not tok:
        return None
    if not contenido:
        return None

    metadata: dict = {"name": nombre, "mimeType": mime_type}
    if carpeta_id:
        metadata["parents"] = [carpeta_id]
    if descripcion:
        metadata["description"] = descripcion[:2048]

    # Multipart upload: boundary en RFC 2387 / Google multipart
    boundary = "dona-drive-upload-boundary"
    cuerpo = (
        f"--{boundary}\r\n"
        f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(metadata)}\r\n"
        f"--{boundary}\r\n"
        f"Content-Type: {mime_type}\r\n\r\n"
    ).encode() + contenido + f"\r\n--{boundary}--".encode()

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                _DRIVE_UPLOAD,
                params={
                    "uploadType": "multipart",
                    "fields": "id,name,webViewLink,webContentLink,mimeType",
                },
                content=cuerpo,
                headers={
                    "Authorization": f"Bearer {tok}",
                    "Content-Type": f"multipart/related; boundary={boundary}",
                },
            )
            if resp.status_code == 403:
                logger.warning("[DRIVE] 403 — falta scope drive.file (re-autorizar)")
                return None
            if resp.status_code not in (200, 201):
                logger.error(f"[DRIVE] Upload falló {resp.status_code}: {resp.text[:300]}")
                return None
            data = resp.json()
            logger.info(f"[DRIVE] Subido '{nombre}' → id={data.get('id')}")
            return data
    except Exception as e:
        logger.error(f"[DRIVE] Excepción subiendo ({type(e).__name__}): {e}")
        return None


async def compartir_con_link(
    telefono: str, file_id: str, *, confirmado_por_usuario: bool = False
) -> str | None:
    """
    Da permiso de lectura a "cualquiera con el enlace" y devuelve el webViewLink.

    Fail-closed (roadmap 7.6 · A10): publicar un archivo expone datos del
    usuario a quien tenga el enlace, sin vencimiento. Por eso solo se ejecuta
    con `confirmado_por_usuario=True`, y ese valor solo lo puede pasar un
    `confirmar_*` que ya validó la confirmación humana (CLAUDE.md §3.1);
    `tests/test_export_drive_privado.py` lo comprueba en todo `agent/`.

    Sin confirmación no se llama a Drive y se devuelve None: el archivo sigue
    privado y el llamador usa el `webViewLink` de `subir_archivo`, que solo
    abre el dueño.
    """
    # `is not True` y no `not ...`: un "false", un 1 o un dict no cuentan
    # como confirmación.
    if confirmado_por_usuario is not True:
        logger.info("[DRIVE] Enlace público omitido: falta la confirmación del usuario")
        return None
    tok = await _token(telefono)
    if not tok:
        return None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            # 1) Crear permiso "anyone with link"
            r_perm = await client.post(
                f"{_DRIVE_API}/{file_id}/permissions",
                json={"role": "reader", "type": "anyone"},
                headers={
                    "Authorization": f"Bearer {tok}",
                    "Content-Type": "application/json",
                },
            )
            if r_perm.status_code not in (200, 201, 204):
                logger.error(f"[DRIVE] Permiso falló {r_perm.status_code}: {r_perm.text[:200]}")
                return None
            # 2) Obtener webViewLink actualizado
            r_meta = await client.get(
                f"{_DRIVE_API}/{file_id}",
                params={"fields": "webViewLink"},
                headers={"Authorization": f"Bearer {tok}"},
            )
            if r_meta.status_code != 200:
                return None
            return r_meta.json().get("webViewLink")
    except Exception as e:
        logger.error(f"[DRIVE] Excepción compartiendo ({type(e).__name__}): {e}")
        return None


async def listar_sheets(telefono: str, limite: int = 20) -> list[dict]:
    """
    Lista los Google Sheets del usuario (top `limite` más recientes).
    Usa scope drive.readonly. Devuelve [{id, name, modifiedTime}, ...].
    """
    tok = await _token(telefono)
    if not tok:
        return []
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                _DRIVE_API,
                params={
                    "q": "mimeType='application/vnd.google-apps.spreadsheet' and trashed=false",
                    "orderBy": "modifiedTime desc",
                    "pageSize": min(limite, 100),
                    "fields": "files(id,name,modifiedTime)",
                },
                headers={"Authorization": f"Bearer {tok}"},
            )
            if resp.status_code != 200:
                logger.error(f"[DRIVE] listar_sheets {resp.status_code}: {resp.text[:200]}")
                return []
            return resp.json().get("files", [])
    except Exception as e:
        logger.error(f"[DRIVE] Excepción listando sheets ({type(e).__name__}): {e}")
        return []
