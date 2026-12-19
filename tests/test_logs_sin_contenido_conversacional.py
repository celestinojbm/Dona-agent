"""Guardia de CI: ningún log INFO+ nuevo con contenido conversacional.

Roadmap de lanzamiento, Fase 2 · TEMA 7 · 7.4. El criterio de salida pide
"cero teléfonos completos ni contenido conversacional en logs, verificado con
grep automatizado en CI". Los teléfonos ya los enmascara `JsonFormatter`
(`agent/logging_config.py`, cubierto por `tests/test_logging.py`). El
contenido conversacional no: `redactar_pii` quita teléfonos, correos y claves,
pero el texto que escribe el usuario, lo que responde Dona o un prompt pasan
tal cual al log de Render.

Este test recorre el AST de `agent/` y marca cada llamada
`logger.info/warning/error/exception/critical(...)` que interpola una variable
cuyo nombre indica contenido (`texto`, `mensaje`, `respuesta`, `prompt`,
`titulo`, `idea`, `body`…). DEBUG queda fuera: en producción el nivel por
defecto es INFO y DEBUG solo se enciende a mano con `LOG_LEVEL`.

Funciona como trinquete:
  - Las fugas que ya existen están en `_DEUDA_CONOCIDA`. Varias viven en
    archivos de zona roja (`agent/main.py`, `agent/brain.py`,
    `agent/sanitize.py`, `agent/providers/whapi.py`), así que su arreglo va en
    una PR con revisión humana, no aquí.
  - Una fuga nueva rompe el test.
  - Si una fuga de la lista desaparece, el test también falla y pide sacarla de
    la lista: la deuda solo baja.

Escape para un falso positivo: un comentario `# log-sin-contenido: <motivo>`
en cualquier línea de la llamada. Sin motivo no cuenta.

Fuera de alcance, a propósito:
  - `resp.text` de errores HTTP de proveedores (Google, Meta, Whapi): es el
    cuerpo de error del proveedor, no conversación.
  - Teléfonos: los cubre el formatter.

Política pura: sin red, sin DB, 0 USD.
"""

from __future__ import annotations

import ast
import textwrap
from collections import Counter
from pathlib import Path

import pytest

_RAIZ_REPO = Path(__file__).resolve().parent.parent
_DIR_AGENTE = _RAIZ_REPO / "agent"

_NIVELES = frozenset({"info", "warning", "warn", "error", "exception", "critical"})

# Raíces (tokens de snake_case) que delatan contenido escrito por el usuario,
# por Dona o por un LLM.
_RAICES_CONTENIDO = frozenset(
    {
        "texto",
        "mensaje",
        "respuesta",
        "contenido",
        "body",
        "cuerpo",
        "prompt",
        "transcripcion",
        "transcrito",
        "caption",
        "titulo",
        "tema",
        "idea",
        "descripcion",
        "historial",
        "conversacion",
        "linea",
    }
)

# Nombres propios del código actual que llevan contenido sin una raíz clara.
# `msg` y `consulta` van por nombre exacto, no como raíz: `msg` es el mensaje
# entrante completo (payload de Whapi), pero `_e_msg` es una excepción.
_NOMBRES_CONTENIDO = frozenset({"resp_biz", "_ultimo_msg_usuario", "msg", "consulta"})

# Métodos que, llamados sobre un objeto con contenido, solo devuelven su forma:
# `list(body.keys())` loguea los nombres de campo, no el contenido.
_METODOS_METADATO = frozenset({"keys"})

# Tokens que convierten el nombre en metadato (id, conteo, tipo…), estén donde
# estén: `mensaje_id`, `tipo_contenido`, `n_mensajes`.
_TOKENS_METADATO = frozenset(
    {
        "id",
        "ids",
        "len",
        "largo",
        "longitud",
        "count",
        "total",
        "hoy",
        "n",
        "tipo",
        "key",
        "hash",
        "sha",
        "url",
        "ruta",
        "path",
    }
)

# Envolturas que reducen el valor a un metadato sin contenido.
_ENVOLTURAS_SEGURAS = frozenset(
    {
        "len",
        "bool",
        "type",
        "id",
        "hash",
        "isinstance",
        "sha256",
        "hexdigest",
    }
)

_MARCA_ESCAPE = "# log-sin-contenido:"


def _nombre(nodo: ast.AST) -> str | None:
    if isinstance(nodo, ast.Name):
        return nodo.id
    if isinstance(nodo, ast.Attribute):
        return nodo.attr
    return None


def _es_contenido(nombre: str | None) -> bool:
    if not nombre:
        return False
    if nombre in _NOMBRES_CONTENIDO:
        return True
    if nombre.isupper():
        # Constante del módulo (`_MAX_LONGITUD_MENSAJE`): es un número fijo.
        return False
    tokens = [t for t in nombre.lower().split("_") if t]
    if not tokens or any(t in _TOKENS_METADATO for t in tokens):
        return False
    if "error" in tokens:
        # `error_body`: cuerpo de error HTTP del proveedor, como `resp.text`.
        return False
    return any(t in _RAICES_CONTENIDO for t in tokens)


def _es_llamada_log(llamada: ast.Call) -> bool:
    func = llamada.func
    if not (isinstance(func, ast.Attribute) and func.attr in _NIVELES):
        return False
    receptor = func.value
    if isinstance(receptor, ast.Call):
        return _nombre(receptor.func) == "getLogger"
    nombre = (_nombre(receptor) or "").lower().lstrip("_")
    return nombre in {"log", "logger", "logging"} or nombre.endswith("logger")


def _tiene_escape(lineas: list[str], llamada: ast.Call) -> bool:
    fin = llamada.end_lineno or llamada.lineno
    for i in range(llamada.lineno - 1, min(fin, len(lineas))):
        linea = lineas[i]
        pos = linea.find(_MARCA_ESCAPE)
        if pos != -1 and linea[pos + len(_MARCA_ESCAPE) :].strip():
            return True
    return False


def _funcion_envolvente(nodo: ast.AST, padres: dict[ast.AST, ast.AST]) -> str:
    partes: list[str] = []
    actual = padres.get(nodo)
    while actual is not None:
        if isinstance(actual, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            partes.append(actual.name)
        actual = padres.get(actual)
    return ".".join(reversed(partes)) or "<modulo>"


def detectar_fugas(fuente: str, ruta: str) -> list[tuple[str, str, str]]:
    """Devuelve `(ruta, funcion, expresion)` por cada fuga en `fuente`.

    La clave no lleva número de línea para que la lista de deuda no se rompa
    cada vez que alguien añade una línea arriba.
    """
    arbol = ast.parse(fuente, filename=ruta)
    lineas = fuente.splitlines()
    padres = {h: n for n in ast.walk(arbol) for h in ast.iter_child_nodes(n)}
    fugas: list[tuple[str, str, str]] = []

    for llamada in ast.walk(arbol):
        if not (isinstance(llamada, ast.Call) and _es_llamada_log(llamada)):
            continue
        if _tiene_escape(lineas, llamada):
            continue
        funcion = _funcion_envolvente(llamada, padres)
        for arg in llamada.args:
            for nodo in ast.walk(arg):
                if not isinstance(nodo, (ast.Name, ast.Attribute)):
                    continue
                padre = padres.get(nodo)
                # `msg.texto`: lo que se loguea es `.texto`; `msg` es solo la
                # base. Pero en `body.decode(...)` sí se loguea `body`, salvo
                # que el método solo devuelva la forma (`body.keys()`).
                if isinstance(padre, ast.Attribute) and padre.value is nodo:
                    es_metodo = isinstance(padres.get(padre), ast.Call) and (
                        padres[padre].func is padre
                    )
                    if not es_metodo or padre.attr in _METODOS_METADATO:
                        continue
                # `getattr(msg, "telefono", "?")`: igual que `msg.telefono`, lo
                # que se loguea es el atributo nombrado, no `msg`.
                if _es_base_de_getattr(nodo, padre):
                    atributo = padre.args[1]
                    if (
                        isinstance(atributo, ast.Constant)
                        and isinstance(atributo.value, str)
                        and _es_contenido(atributo.value)
                        and not _bajo_envoltura_segura(padre, arg, padres)
                    ):
                        fugas.append((ruta, funcion, ast.unparse(padre)))
                    continue
                if not _es_contenido(_nombre(nodo)):
                    continue
                if _bajo_envoltura_segura(nodo, arg, padres):
                    continue
                fugas.append((ruta, funcion, ast.unparse(nodo)))
    return fugas


def _es_base_de_getattr(nodo: ast.AST, padre: ast.AST | None) -> bool:
    return (
        isinstance(padre, ast.Call)
        and _nombre(padre.func) == "getattr"
        and len(padre.args) >= 2
        and padre.args[0] is nodo
    )


def _bajo_envoltura_segura(nodo: ast.AST, tope: ast.AST, padres: dict[ast.AST, ast.AST]) -> bool:
    actual = nodo
    while actual is not tope:
        actual = padres[actual]
        if isinstance(actual, ast.Call) and _nombre(actual.func) in _ENVOLTURAS_SEGURAS:
            return True
    return False


def _fugas_del_repo() -> Counter[tuple[str, str, str]]:
    total: Counter[tuple[str, str, str]] = Counter()
    for archivo in sorted(_DIR_AGENTE.rglob("*.py")):
        ruta = archivo.relative_to(_RAIZ_REPO).as_posix()
        total.update(detectar_fugas(archivo.read_text(encoding="utf-8"), ruta))
    return total


# ── Deuda conocida (solo puede bajar) ────────────────────────────────────────
#
# Clave: (archivo, función envolvente, expresión logueada) → apariciones.
# Para arreglar una: quitar el contenido del log (dejar len(), un id o el
# tipo) y borrar su entrada de aquí en la misma PR.
_DEUDA_CONOCIDA: dict[tuple[str, str, str], int] = {
    # Endpoint /debug: solo dev/test (404 con es_entorno_estricto), pero
    # vuelca el body crudo del webhook.
    ("agent/main.py", "debug_handler", "body"): 1,
    # Pipeline de entrada: texto del usuario, transcripciones y respuestas.
    ("agent/main.py", "procesar_webhook", "mensaje_rec"): 1,
    ("agent/main.py", "procesar_webhook", "msg.texto"): 3,
    ("agent/main.py", "procesar_webhook", "resp_biz"): 1,
    ("agent/main.py", "procesar_webhook", "respuesta"): 1,
    ("agent/main.py", "procesar_webhook", "respuesta_onboarding"): 1,
    ("agent/main.py", "procesar_webhook", "texto_imagen"): 1,
    ("agent/main.py", "procesar_webhook", "texto_transcrito"): 1,
    # Payload completo de cada nota de voz: nombre del remitente y link al audio.
    ("agent/providers/whapi.py", "ProveedorWhapi.parsear_webhook", "msg"): 1,
    ("agent/transcriber.py", "_transcribir_con_groq", "texto"): 1,
    ("agent/transcriber.py", "_transcribir_con_openai", "texto"): 1,
    ("agent/vision.py", "analizar_imagen_con_claude", "texto"): 1,
    # Herramientas del brain y datos de negocio del usuario.
    ("agent/brain.py", "_manejar_tool_use", "_ultimo_msg_usuario"): 1,
    ("agent/brain.py", "_manejar_tool_use", "consulta"): 1,
    ("agent/brain.py", "_manejar_tool_use", "descripcion"): 1,
    ("agent/brain.py", "_manejar_tool_use", "titulo"): 2,
    ("agent/business/contenido.py", "generar_contenido", "tema"): 1,
    ("agent/business/crm.py", "crear_seguimiento", "descripcion"): 1,
    ("agent/business/finanzas.py", "registrar_gasto", "descripcion"): 1,
    ("agent/business/finanzas.py", "registrar_venta", "descripcion"): 1,
    ("agent/business/pedidos.py", "crear_pedido", "descripcion"): 1,
    ("agent/google_calendar.py", "crear_evento", "titulo"): 1,
    ("agent/google_tasks.py", "crear_tarea", "titulo"): 1,
    ("agent/tool_handlers/gmail.py", "handle_buscar_correos", "consulta"): 1,
    ("agent/vector_memory.py", "guardar_en_memoria_vectorial", "texto"): 1,
    # Creativos: idea y prompt del usuario.
    ("agent/creativos/imagen.py", "ajustar_imagen", "nueva_idea"): 1,
    ("agent/creativos/prompt_imagen.py", "optimizar_prompt_imagen", "idea"): 1,
    ("agent/creativos/prompt_imagen.py", "optimizar_prompt_imagen", "prompt_en"): 1,
    ("agent/creativos/prompt_imagen.py", "optimizar_prompt_imagen", "prompt_es"): 1,
    ("agent/creativos/prompt_video.py", "optimizar_prompt_video", "idea"): 1,
    ("agent/creativos/prompt_video.py", "optimizar_prompt_video", "prompt_en"): 1,
    ("agent/creativos/prompt_video.py", "optimizar_prompt_video", "prompt_es"): 1,
    ("agent/creativos/video.py", "ajustar_video", "nueva_idea"): 1,
    # Envíos programados: el texto del recordatorio o del seguimiento.
    ("agent/scheduler.py", "_verificar_recordatorios_google_calendar_impl", "titulo"): 1,
    ("agent/scheduler.py", "_verificar_seguimientos_vencidos", "seg.descripcion"): 1,
    ("agent/scheduler.py", "_verificar_y_enviar_recordatorios_impl", "r.mensaje"): 1,
    # Línea sospechosa de inyección: dato externo, se loguea a propósito para
    # auditoría de seguridad. Decidir en la PR de zona roja si se deja.
    ("agent/sanitize.py", "sanitizar_datos_externos", "linea"): 1,
}


# ── Guardia sobre el repo ────────────────────────────────────────────────────


def test_no_hay_fugas_nuevas_de_contenido_en_logs():
    actuales = _fugas_del_repo()
    nuevas = {
        clave: n - _DEUDA_CONOCIDA.get(clave, 0)
        for clave, n in actuales.items()
        if n > _DEUDA_CONOCIDA.get(clave, 0)
    }
    assert not nuevas, (
        "Log INFO+ con contenido conversacional (TEMA 7 · 7.4). Loguea len(), un "
        "id o el tipo en vez del texto; si es un falso positivo, añade "
        f"'{_MARCA_ESCAPE} <motivo>' en la llamada.\n"
        + "\n".join(f"  {r} · {f} · {e} (+{n})" for (r, f, e), n in sorted(nuevas.items()))
    )


def test_la_deuda_conocida_solo_baja():
    actuales = _fugas_del_repo()
    sobrantes = {
        clave: n - actuales.get(clave, 0)
        for clave, n in _DEUDA_CONOCIDA.items()
        if actuales.get(clave, 0) < n
    }
    assert not sobrantes, (
        "Estas fugas ya no existen: bájalas de _DEUDA_CONOCIDA para que no "
        "vuelvan a entrar sin que nadie lo note.\n"
        + "\n".join(f"  {r} · {f} · {e} (-{n})" for (r, f, e), n in sorted(sobrantes.items()))
    )


def test_la_deuda_apunta_a_archivos_que_existen():
    for ruta, _, _ in _DEUDA_CONOCIDA:
        assert (_RAIZ_REPO / ruta).is_file(), ruta


# ── Detector sobre fuentes sintéticas ────────────────────────────────────────


def _fugas(fuente: str) -> list[str]:
    return [expr for _, _, expr in detectar_fugas(textwrap.dedent(fuente), "x.py")]


@pytest.mark.parametrize(
    ("fuente", "esperado"),
    [
        ('logger.info(f"Mensaje: {texto}")', ["texto"]),
        ('logger.info(f"Mensaje: {msg.texto[:120]}")', ["msg.texto"]),
        ('logger.warning("Prompt %s", prompt_es)', ["prompt_es"]),
        ('logger.error(f"body={body.decode()}")', ["body"]),
        ('logger.exception(f"falló con {respuesta_llm}")', ["respuesta_llm"]),
        ('logger.critical(f"{r.mensaje}")', ["r.mensaje"]),
        ('log.info(f"{titulo}")', ["titulo"]),
        ('logging.info(f"{texto_transcrito}")', ["texto_transcrito"]),
        ('logging.getLogger("x").info(f"{idea}")', ["idea"]),
        ('self._logger.info(f"{contenido}")', ["contenido"]),
        ('logger.info(f"{resp_biz}")', ["resp_biz"]),
        ('logger.info(f"AUDIO MSG completo: {msg}")', ["msg"]),
        ('logger.info(f"Búsqueda: {consulta!r}")', ["consulta"]),
        ("logger.info(f\"{getattr(msg, 'texto', '')}\")", ["getattr(msg, 'texto', '')"]),
    ],
)
def test_detecta_contenido_en_logs_info_o_mas(fuente, esperado):
    assert _fugas(fuente) == esperado


@pytest.mark.parametrize(
    "fuente",
    [
        # Metadatos: largo, ids, conteos, tipos.
        'logger.info(f"{len(mensaje)} chars")',
        'logger.info(f"id={mensaje_id} n={mensajes_hoy}")',
        'logger.info(f"{texto_len} {prompt_hash} {tipo_contenido}")',
        # Constantes del módulo y cuerpos de error del proveedor.
        'logger.info(f"máx {_MAX_LONGITUD_MENSAJE_USUARIO}")',
        'logger.error(f"OpenAI {status}: {error_body}")',
        'logger.info(f"sha={hashlib.sha256(texto.encode()).hexdigest()}")',
        # Teléfono y otros atributos de un objeto con contenido.
        'logger.info(f"de {msg.telefono} ({msg.tipo})")',
        "logger.error(f\"de {getattr(msg, 'telefono', '?')}: {_e_msg}\")",
        "logger.info(f\"{len(getattr(msg, 'texto', ''))} chars\")",
        # Solo la forma: nombres de campo y longitudes.
        'logger.warning(f"Formato desconocido: {list(body.keys())}")',
        'logger.info(f"{longitud_mensaje} chars")',
        # Cuerpo de error HTTP de un proveedor: fuera de alcance.
        'logger.error(f"Google {resp.status_code}: {resp.text[:200]}")',
        # DEBUG no se emite en producción salvo LOG_LEVEL=DEBUG.
        'logger.debug(f"Mensaje: {texto}")',
        # No es un logger.
        'print(f"{texto}")',
        "resultados.info(texto)",
        "catalog.info(texto)",
    ],
)
def test_no_marca_metadatos_ni_debug(fuente):
    assert _fugas(fuente) == []


def test_escape_con_motivo_exime_la_llamada_entera():
    fuente = """
    logger.info(
        "Plantilla fija: %s",
        texto,  # log-sin-contenido: constante del código, no del usuario
    )
    """
    assert _fugas(fuente) == []


def test_escape_sin_motivo_no_exime():
    assert _fugas('logger.info(f"{texto}")  # log-sin-contenido:') == ["texto"]


def test_escape_en_otra_llamada_no_exime():
    fuente = """
    logger.info("ok")  # log-sin-contenido: nada que ver
    logger.info(f"{texto}")
    """
    assert _fugas(fuente) == ["texto"]


def test_la_clave_lleva_funcion_y_no_numero_de_linea():
    fuente = """
    class Proveedor:
        async def recibir(self, body):
            logger.info(f"{body}")
    """
    assert detectar_fugas(textwrap.dedent(fuente), "agent/x.py") == [
        ("agent/x.py", "Proveedor.recibir", "body")
    ]
    con_lineas_extra = "\n\n\n" + textwrap.dedent(fuente)
    assert detectar_fugas(con_lineas_extra, "agent/x.py") == [
        ("agent/x.py", "Proveedor.recibir", "body")
    ]


def test_cuenta_cada_aparicion():
    fuente = """
    def f():
        logger.info(f"{texto}")
        logger.info(f"{texto}")
    """
    assert Counter(detectar_fugas(textwrap.dedent(fuente), "x.py")) == {("x.py", "f", "texto"): 2}
