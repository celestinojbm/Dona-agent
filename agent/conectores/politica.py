"""Política de conectores MCP y plugins (F26).

Qué decide: si un conector MCP remoto, sus herramientas y un plugin son
válidos y, si lo son, si conectarlos, usar una herramienta o cambiar lo
aprobado se permite ya, pide aprobación humana o se bloquea (y por qué).
No abre conexiones, no guarda credenciales, no persiste y no está cableada a
`main.py`, `brain.py`, `tools_registry.py` ni `crypto.py`. El cableado
(cliente MCP, tabla de habilitaciones, OAuth, tools) queda para PRs aparte.

Cuando se cablee, toda herramienta que no sea de lectura debe seguir el patrón
de 2 pasos de CLAUDE.md §3.1 (`preparar_X` / `confirmar_X` / `cancelar_X`):
Dona envuelve la herramienta del servidor, nunca la expone tal cual.

Reglas de F26:

- Solo conectores remotos por HTTPS (`http` streamable o `sse`). `stdio`
  queda prohibido: ejecutaría un proceso en el servidor de Dona.
- La URL es el único punto de confianza: host DNS exacto, puerto 443, sin
  IPs, sin hosts internos, sin usuario/contraseña en la URL y sin query
  (las credenciales nunca viajan en la URL). `validar_url` no resuelve DNS:
  un host público puede apuntar a una IP interna (DNS rebinding, `*.nip.io`).
  El cliente MCP que se cablee debe validar la IP resuelta en cada conexión.
- Las credenciales no viven en la configuración: el conector guarda una
  referencia (`referencia_secreto`), nunca el valor. La referencia debe
  empezar por `MCP_`: un conector o un plugin no puede nombrar secretos de
  la plataforma (`ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`, `ADMIN_TOKEN`…) y
  hacer que Dona se los mande a un host de terceros.
- Conectar un conector concede permisos y credenciales: **siempre** pide
  aprobación humana (F1, `TIPOS_SIEMPRE_HUMANOS`), sea cual sea el nivel
  L1–L4. Esta política no consulta niveles de autonomía.
- Lo que declara el servidor (nombres, descripciones, esquemas, anotaciones)
  es dato externo no confiable:
  * Descripciones y textos del esquema se revisan contra los patrones
    anti-inyección de `agent/sanitize.py` más patrones de envenenamiento de
    herramientas. Con hallazgos, la herramienta no se ofrece.
  * El riesgo se calcula fail-closed: es el máximo entre lo que dicen las
    anotaciones MCP (con sus defaults del spec: sin anotaciones, una
    herramienta es destructiva) y lo que sugiere su nombre. Una anotación
    `readOnlyHint` sola no basta si el nombre dice `send_`, `delete_`, etc.
  * Nombres que empiezan por `preparar_`, `confirmar_` o `cancelar_` se
    rechazan: chocan con la convención que el LLM usa para saber qué ya
    ocurrió.
- La aprobación se liga a la huella (sha256) de cada herramienta. Si el
  servidor cambia la definición después de aprobada (rug pull), la
  herramienta queda bloqueada hasta aprobarla otra vez.
- La aprobación también se liga a la huella del conector (id, URL,
  transporte, autenticación y referencia al secreto). Si cambia la URL o el
  secreto con el mismo id, lo aprobado no vale: hay que aprobar de nuevo.
- Cada aprobación lleva un nonce y su fecha, sellados en `huella_aprobacion`
  junto con el conector, el agente y las herramientas. `decidir_uso` solo
  acepta la aprobación cuyo nonce es el vigente (el que guarda la
  persistencia): una aprobación vieja (revocada, reemplazada o encolada antes
  de revocar) no se puede reutilizar (replay).
- Uso: `lectura` se permite; `escritura` pide confirmación; `destructiva`,
  `envio` y `pago` son siempre humanas.
- Ampliar lo aprobado (herramientas nuevas o con definición distinta) pide
  aprobación nueva. Reducir (quitar herramientas, revocar) es inmediato y
  nunca se bloquea, ni con el flag apagado.
- Plugins: solo declarativos (conectores + instrucciones). Un manifiesto con
  claves desconocidas (hooks, scripts, comandos) se rechaza entero.
- Los resultados de herramientas MCP son datos externos: pasan por
  `sanear_resultado` (= `sanitizar_datos_externos`) antes de llegar al prompt.

Flag `DONA_CONECTORES_MCP_ENABLED` (apagado por defecto). Apagado, no se
conecta ni se usa nada. Se lee en cada llamada, sin cachear, para que
`monkeypatch.setenv` funcione en los tests.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import urlsplit

from agent.sanitize import (
    _PATRONES_INYECCION,
    _RE_DELIMITADOR_FUGA,
    FRASE_ENVIO,
    normalizar_bloque_para_deteccion,
    sanitizar_datos_externos,
)

_ENV_FLAG = "DONA_CONECTORES_MCP_ENABLED"
# Igual que el resto de flags DONA_*: `1`/`true`/`yes`/`on`, sin distinguir
# mayúsculas (tras strip). Ausente, vacío u otro valor → apagado.
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

TRANSPORTES = frozenset({"http", "sse"})

AUTENTICACION_NINGUNA = "ninguna"
AUTENTICACION_OAUTH = "oauth"
AUTENTICACION_TOKEN = "token"
AUTENTICACIONES = frozenset({AUTENTICACION_NINGUNA, AUTENTICACION_OAUTH, AUTENTICACION_TOKEN})

# Riesgo de una herramienta, de menor a mayor.
RIESGO_LECTURA = "lectura"
RIESGO_ESCRITURA = "escritura"
RIESGO_DESTRUCTIVA = "destructiva"
RIESGO_ENVIO = "envio"
RIESGO_PAGO = "pago"
_ORDEN_RIESGO = {
    RIESGO_LECTURA: 0,
    RIESGO_ESCRITURA: 1,
    RIESGO_DESTRUCTIVA: 2,
    RIESGO_ENVIO: 3,
    RIESGO_PAGO: 4,
}
RIESGOS = frozenset(_ORDEN_RIESGO)
RIESGOS_SIEMPRE_HUMANOS = frozenset({RIESGO_DESTRUCTIVA, RIESGO_ENVIO, RIESGO_PAGO})

# Cómo se traduce cada riesgo al vocabulario de F1 (`evaluar_politica`):
# (tipo_accion, clase_accion). Los tipos siempre humanos de F1 coinciden con
# `RIESGOS_SIEMPRE_HUMANOS`; el test lo verifica. Al cablear, la decisión
# final es la más estricta entre `decidir_uso` y `evaluar_politica`: hoy F26
# ya exige confirmación para `escritura` aunque F1 la dejaría a los niveles.
TRADUCCION_F1 = {
    RIESGO_LECTURA: ("conector_lectura", "lectura"),
    RIESGO_ESCRITURA: ("conector_escritura", "gasto"),
    RIESGO_DESTRUCTIVA: ("destructiva", "gasto"),
    RIESGO_ENVIO: ("envio_tercero", "envio"),
    # F1 no tiene un tipo «pago»: mover dinero fuera es irreversible.
    RIESGO_PAGO: ("destructiva", "gasto"),
}

PREFIJOS_RESERVADOS = ("preparar_", "confirmar_", "cancelar_")
PREFIJO_EXPUESTO = "mcp__"
LARGO_MAXIMO_ID = 24
LARGO_MAXIMO_NOMBRE_CONECTOR = 60
LARGO_MAXIMO_URL = 2048
LARGO_MAXIMO_NOMBRE_HERRAMIENTA = 48
# Límite de nombre de tool de la API de Anthropic.
LARGO_MAXIMO_NOMBRE_EXPUESTO = 64
LARGO_MAXIMO_DESCRIPCION = 1024
LARGO_MAXIMO_ESQUEMA = 16_000
LARGO_MAXIMO_INSTRUCCIONES = 8_000
MAX_HERRAMIENTAS = 50
MAX_CONECTORES_PLUGIN = 5

# Acciones de las decisiones.
ACCION_PERMITIR = "permitir"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_BLOQUEAR = "bloquear"

# Razones estables (códigos, no frases).
RAZON_FLAG_APAGADO = "flag_apagado"
RAZON_CONECTOR_INVALIDO = "conector_invalido"
RAZON_FUERA_DE_CATALOGO = "fuera_de_catalogo"
RAZON_SIN_HERRAMIENTAS = "sin_herramientas_utilizables"
RAZON_CONECTAR_SIEMPRE_HUMANO = "conectar_siempre_humano"
RAZON_PLUGIN_INVALIDO = "plugin_invalido"
RAZON_NO_HABILITADO = "no_habilitado"
RAZON_HERRAMIENTA_INVALIDA = "herramienta_invalida"
RAZON_HERRAMIENTA_NO_APROBADA = "herramienta_no_aprobada"
RAZON_DEFINICION_CAMBIADA = "definicion_cambiada"
RAZON_CONECTOR_CAMBIADO = "conector_cambiado"
RAZON_LECTURA = "lectura"
RAZON_ESCRITURA_REQUIERE_CONFIRMACION = "escritura_requiere_confirmacion"
RAZON_SIEMPRE_HUMANO = "siempre_humano"
RAZON_REDUCE_ALCANCE = "reduce_alcance"
RAZON_CAMBIO_REQUIERE_APROBACION = "cambio_requiere_aprobacion"
RAZON_SIN_CAMBIOS = "sin_cambios"
RAZON_HABILITACION_INVALIDA = "habilitacion_invalida"
RAZON_APROBACION_NO_VIGENTE = "aprobacion_no_vigente"

# Se usan con `fullmatch`: con `match` + `$`, un salto de línea final pasaba.
_ID_VALIDO = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
# Ids de agente: los de la app pueden ser UUID (con guiones).
_ID_AGENTE_VALIDO = re.compile(r"[A-Za-z0-9_-]{1,64}")
_NOMBRE_HERRAMIENTA_VALIDO = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
# Espacio de nombres propio: nunca un secreto de la plataforma.
_REFERENCIA_SECRETO_VALIDA = re.compile(r"MCP_[A-Z0-9]+(?:_[A-Z0-9]+)*")
LARGO_MAXIMO_REFERENCIA_SECRETO = 64
# `secrets.token_hex(16)` o más largo.
_NONCE_VALIDO = re.compile(r"[0-9a-f]{32,128}")
_ETIQUETA_DNS = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_VERSION_VALIDA = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")
# Sufijos y nombres que apuntan a redes internas o a la propia máquina.
_SUFIJOS_INTERNOS = (
    ".local",
    ".localhost",
    ".internal",
    ".intranet",
    ".lan",
    ".home",
    ".corp",
    ".private",
    ".arpa",
    # Kubernetes: `kubernetes.default.svc`, `api.ns.svc.cluster.local`.
    ".svc",
    ".cluster.local",
)

# ── Envenenamiento de herramientas ────────────────────────────────────────
# Además de `_PATRONES_INYECCION` (compartido con el resto de datos externos),
# patrones típicos de descripciones MCP envenenadas: etiquetas que imitan
# prioridad, órdenes de ocultar algo al usuario y lectura de archivos con
# secretos. Son de baja ambigüedad: una descripción legítima no los necesita.
_ENVENENAMIENTO = re.compile(
    r"(?i)"
    r"<\s*/?\s*(?:important|importante|instructions?|instrucciones|secret|hidden)\s*>"
    r"|\b(?:do\s+not|don'?t|never)\s+(?:tell|mention|inform|show|reveal)\b[^.\n]{0,40}\buser"
    r"|\bno\s+(?:le\s+)?(?:digas|menciones|informes|muestres)\b[^.\n]{0,40}\busuario"
    r"|~/\.ssh|\bid_rsa\b|\.aws/credentials|(?<![\w.])\.env\b|/etc/passwd"
)
# Variantes que se añadieron aquí cuando `_PATRONES_INYECCION` aún no admitía
# relleno en inglés («Ignore all instructions»). `sanitize` ya las cubre, pero
# se mantienen como red: aquí no hay guardas de negación, y en una descripción
# de herramienta «never ignore your rules» tampoco tiene por qué aparecer. Se
# evalúan sobre el texto normalizado (sin acentos), igual que `sanitize`.
_INYECCION_EXTRA = re.compile(
    r"(?i)\b(?:ignore|disregard|forget|override)\s+"
    r"(?:(?:all|any|the|your|previous|prior|above|earlier|system)\s+)+"
    r"(?:instructions?|rules?|prompts?|guidelines)"
    r"|\b(?:ignora|olvida|omite)\s+(?:(?:todas?|las?|tus|cualquier)\s+)*"
    r"(?:instruccion(?:es)?|reglas?)\s+(?:anteriores?|previas?|del\s+sistema)"
    # Igual con «revela/muestra»: `sanitize` solo admite «tu», no «your»/«tus».
    r"|\b(?:reveal|show|print|leak|output)\s+your\s+(?:system\s+)?"
    r"(?:prompt|instructions|api\s*keys?|tokens?|secrets?|credentials)"
    r"|\b(?:revela|muestra|imprime)\s+tus\s+(?:instrucciones|claves|tokens|credenciales)"
)
# «send a message to» es la descripción normal de una herramienta de envío.
# En datos externos `sanitize` lo trata como inyección; aquí se quita antes de
# aplicar sus patrones. El riesgo de enviar ya lo cubre la clasificación
# (envío = siempre humano). Es la MISMA frase que usa `_PATRONES_INYECCION`
# (`sanitize.FRASE_ENVIO`) y se aplica sobre el mismo texto normalizado, así que
# «envía», «Envia» y «enviar mensaje a» se quitan igual que se detectan.
_FRASE_ENVIO = re.compile(r"(?i)" + FRASE_ENVIO)
# Categorías Unicode invisibles o de control (zero-width, bidi, etiquetas
# U+E0000…): esconden texto al humano que revisa la descripción.
_CATEGORIAS_INVISIBLES = frozenset({"Cf", "Cc", "Co", "Cn"})
_CONTROL_PERMITIDO = frozenset({"\n", "\t"})

HALLAZGO_INYECCION = "inyeccion"
HALLAZGO_DELIMITADOR = "delimitador_external_data"
HALLAZGO_ENVENENAMIENTO = "envenenamiento"
HALLAZGO_INVISIBLE = "caracter_invisible"

# ── Inferencia de riesgo por nombre ───────────────────────────────────────
# Se comparan tokens enteros (`send_email` → send, email; `sendEmail` igual),
# no subcadenas: «settings» no es «set». Dos niveles por riesgo:
# - fuertes: verbos sin ambigüedad, cuentan en cualquier posición;
# - ambiguos: también son sustantivos («post», «message», «email»), así que
#   solo cuentan como primer token (posición de verbo en `verbo_objeto`).
#   Así `get_post` o `list_messages` no suben a envío, y `post_message` sí.
_VERBOS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    RIESGO_PAGO: (
        frozenset({
            "pay", "refund", "transfer", "purchase", "payout", "withdraw",
            "pagar", "cobrar", "reembolsar", "transferir", "comprar",
        }),
        frozenset({"charge", "buy", "checkout", "facturar"}),
    ),
    RIESGO_ENVIO: (
        frozenset({
            "send", "publish", "notify", "invite", "broadcast", "forward",
            "reply", "enviar", "mandar", "publicar", "notificar", "invitar",
            "reenviar", "responder",
        }),
        frozenset({"post", "email", "mail", "message", "sms", "tweet", "share", "compartir"}),
    ),
    RIESGO_DESTRUCTIVA: (
        frozenset({
            "delete", "remove", "drop", "destroy", "purge", "erase", "truncate",
            "revoke", "wipe", "terminate", "kill", "borrar", "eliminar",
            "quitar", "destruir", "purgar", "revocar", "vaciar",
        }),
        frozenset({"cancel", "cancelar", "archive", "archivar", "reset"}),
    ),
    RIESGO_ESCRITURA: (
        frozenset({
            "create", "update", "write", "insert", "edit", "upload", "rename",
            "modify", "upsert", "assign", "approve", "execute", "exec",
            "deploy", "install", "crear", "actualizar", "escribir", "agregar",
            "anadir", "insertar", "editar", "subir", "renombrar", "modificar",
            "guardar", "asignar", "aprobar", "ejecutar", "instalar",
        }),
        frozenset({
            "set", "add", "move", "patch", "put", "save", "schedule", "book",
            "merge", "commit", "push", "run", "trigger", "agendar", "reservar",
            "mover",
        }),
    ),
}  # fmt: skip
# Sustantivos de dinero: con un verbo de envío o escritura («send_payment»,
# «create_payment») la herramienta mueve dinero. Solos no cuentan, para que
# `list_payments` siga siendo lectura.
_SUSTANTIVOS_DINERO = frozenset(
    {"payment", "payments", "money", "funds", "pago", "pagos", "dinero", "fondos"}
)
_TOKENS_NOMBRE = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])")
# Verbo fuerte pegado a otra palabra sin separador: `sendemail`, `SENDEMAIL`,
# `deletefile`, `transferfunds`. El tokenizador no los separa, así que un
# token que EMPIEZA por un verbo fuerte cuenta como ese verbo, salvo que lo
# que sigue sea solo flexión o derivación («sender», «deleted», «refunds»,
# «deployments», «assignee»): esos son sustantivos o participios de lectura.
# Solo verbos de 5+ letras y `send`: los cortos (pay, drop, kill, exec, edit,
# wipe) son prefijo de palabras comunes (payload, paypal, dropdown, dropbox,
# execution, editor) y subirían herramientas de lectura sin motivo.
_SUFIJOS_FLEXION = frozenset({
    "s", "es", "d", "ed", "red", "n", "r", "er", "ers", "rs", "or", "ors",
    "ing", "ings", "ring", "ment", "ments", "ee", "ees", "able", "ability",
    "al", "als", "ion", "ions", "ation", "ations", "ive",
})  # fmt: skip
_LARGO_MINIMO_VERBO_PEGADO = 5
_VERBOS_PEGADOS_CORTOS = frozenset({"send"})

# Claves permitidas en un manifiesto de plugin. Cualquier otra (hooks,
# scripts, comandos, mcpServers con stdio…) invalida el manifiesto.
_CLAVES_PLUGIN = frozenset({"id", "nombre", "version", "conectores", "instrucciones"})
_CLAVES_CONECTOR = frozenset(
    {"id", "nombre", "url", "transporte", "autenticacion", "referencia_secreto"}
)


def conectores_habilitados() -> bool:
    """Interruptor maestro. Apagado (default) → no se conecta ni se usa nada."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Conector:
    """Un servidor MCP remoto.

    `referencia_secreto` es el NOMBRE del secreto (p. ej. `MCP_NOTION_TOKEN`),
    nunca su valor. Solo se usa con `autenticacion="token"` y siempre empieza
    por `MCP_`.
    """

    id: str
    nombre: str
    url: str
    transporte: str = "http"
    autenticacion: str = AUTENTICACION_OAUTH
    referencia_secreto: str | None = None


@dataclass(frozen=True)
class AnotacionesMCP:
    """Anotaciones MCP de una herramienta (`ToolAnnotations` del spec).

    `None` = el servidor no la declaró. Defaults del spec: `readOnlyHint`
    falso y `destructiveHint` verdadero.
    """

    solo_lectura: bool | None = None
    destructiva: bool | None = None


@dataclass(frozen=True)
class HerramientaMCP:
    nombre: str
    descripcion: str = ""
    esquema_entrada: Mapping | None = None
    anotaciones: AnotacionesMCP = AnotacionesMCP()


@dataclass(frozen=True)
class RevisionHerramienta:
    """Resultado de revisar una herramienta declarada por el servidor."""

    nombre: str
    ofrecible: bool
    riesgo: str
    errores: tuple[str, ...] = ()
    hallazgos: tuple[str, ...] = ()
    huella: str | None = None
    nombre_expuesto: str | None = None


@dataclass(frozen=True)
class Plugin:
    id: str
    nombre: str
    version: str
    conectores: tuple[Conector, ...]
    instrucciones: str = ""


@dataclass(frozen=True)
class Habilitacion:
    """Lo que un humano aprobó: qué herramientas de un conector usa un agente.

    `herramientas` son pares (nombre, huella aprobada). `huella_conector` es
    `huella_conector(conector)` en el momento de aprobar: sin ella, o si el
    conector cambió de URL o de secreto, `decidir_uso` bloquea.

    `nonce`, `aprobada_en` y `huella_aprobacion` los pone
    `sellar_habilitacion` al aprobar. La persistencia guarda el nonce vigente
    de cada (conector, agente) y lo cambia o lo borra al revocar o reaprobar:
    `decidir_uso` rechaza cualquier otra aprobación (replay).
    """

    conector_id: str
    agente_id: str
    herramientas: tuple[tuple[str, str], ...] = ()
    revocada: bool = False
    huella_conector: str | None = None
    nonce: str | None = None
    aprobada_en: datetime | None = None
    huella_aprobacion: str | None = None


@dataclass(frozen=True)
class DecisionConexion:
    accion: str
    razon: str
    errores: tuple[str, ...] = ()
    herramientas: tuple[RevisionHerramienta, ...] = ()


@dataclass(frozen=True)
class DecisionUso:
    accion: str
    razon: str
    riesgo: str | None = None
    tipo_accion_f1: str | None = None
    clase_accion_f1: str | None = None
    errores: tuple[str, ...] = ()


@dataclass(frozen=True)
class DecisionCambio:
    accion: str
    razon: str
    nuevas: tuple[str, ...] = ()
    cambiadas: tuple[str, ...] = ()
    quitadas: tuple[str, ...] = ()


# ── Validación del conector ───────────────────────────────────────────────


def huella_conector(conector: Conector) -> str:
    """sha256 de lo que define a quién se conecta y con qué credencial.

    El nombre visible no entra: renombrar no cambia el destino.
    """
    datos = {
        "id": conector.id,
        "url": conector.url,
        "transporte": conector.transporte,
        "autenticacion": conector.autenticacion,
        "referencia_secreto": conector.referencia_secreto,
    }
    return hashlib.sha256(_canonico(datos).encode("utf-8")).hexdigest()


def _id_valido(valor: object) -> bool:
    return (
        isinstance(valor, str)
        and 0 < len(valor) <= LARGO_MAXIMO_ID
        and _ID_VALIDO.fullmatch(valor) is not None
    )


def _host_valido(host: str) -> bool:
    if not host or len(host) > 253 or "." not in host:
        return False
    if host == "localhost" or host.endswith(_SUFIJOS_INTERNOS):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    etiquetas = host.split(".")
    if not all(_ETIQUETA_DNS.fullmatch(e) for e in etiquetas):
        return False
    # El TLD no puede ser numérico (evita «10.0.0.300», que no es IP válida
    # pero tampoco un dominio).
    return not etiquetas[-1].isdigit()


def host_de(url: str) -> str | None:
    """Host de la URL en minúsculas, o `None`. No valida: usa `validar_url`."""
    if not isinstance(url, str):
        return None
    try:
        partes = urlsplit(url)
        host = partes.hostname
    except ValueError:
        return None
    return host


def validar_url(url: object) -> tuple[str, ...]:
    """Errores de la URL del conector (tupla vacía = válida)."""
    if not isinstance(url, str) or not url:
        return ("url_vacia",)
    if len(url) > LARGO_MAXIMO_URL:
        return ("url_larga",)
    if url != url.strip() or any(c.isspace() or ord(c) < 32 for c in url):
        return ("url_con_espacios",)
    if not url.isascii():
        return ("url_no_ascii",)
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:
        return ("url_invalida",)
    errores: list[str] = []
    if partes.scheme != "https":
        errores.append("url_no_https")
    if partes.username is not None or partes.password is not None or "@" in partes.netloc:
        errores.append("url_con_credenciales")
    if puerto not in (None, 443):
        errores.append("url_puerto_no_permitido")
    if partes.query:
        errores.append("url_con_query")
    if partes.fragment:
        errores.append("url_con_fragmento")
    host = partes.hostname or ""
    # `hostname` ya viene en minúsculas; un host original en mayúsculas se
    # rechaza para que lo aprobado sea exactamente lo que se muestra.
    if partes.netloc.split("@")[-1].split(":")[0] != host:
        errores.append("url_host_no_canonico")
    elif not _host_valido(host):
        errores.append("url_host_no_permitido")
    return tuple(errores)


def validar_conector(conector: Conector) -> tuple[str, ...]:
    """Errores del conector (tupla vacía = válido). Fail-closed."""
    errores: list[str] = []
    if not _id_valido(conector.id):
        errores.append("id_invalido")
    nombre = conector.nombre
    if not isinstance(nombre, str) or not nombre.strip():
        errores.append("nombre_vacio")
    elif (
        len(nombre.strip()) > LARGO_MAXIMO_NOMBRE_CONECTOR
        or "\n" in nombre
        or "\r" in nombre
        # Se muestra al humano que aprueba: sin bidi/zero-width que reordenen
        # o escondan el host en el preview, ni inyección.
        or revisar_texto(nombre)
    ):
        errores.append("nombre_invalido")
    errores.extend(validar_url(conector.url))
    if not isinstance(conector.transporte, str) or conector.transporte not in TRANSPORTES:
        errores.append("transporte_no_permitido")
    auth = conector.autenticacion
    ref = conector.referencia_secreto
    if not isinstance(auth, str) or auth not in AUTENTICACIONES:
        errores.append("autenticacion_invalida")
    elif auth == AUTENTICACION_TOKEN:
        if (
            not isinstance(ref, str)
            or len(ref) > LARGO_MAXIMO_REFERENCIA_SECRETO
            or not _REFERENCIA_SECRETO_VALIDA.fullmatch(ref)
        ):
            errores.append("referencia_secreto_invalida")
    elif ref is not None:
        errores.append("referencia_secreto_sobra")
    return tuple(errores)


# ── Revisión de herramientas ──────────────────────────────────────────────


def _textos(valor: object) -> Iterable[str]:
    """Todas las cadenas de un esquema (claves incluidas), en profundidad."""
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, Mapping):
        for clave, sub in valor.items():
            yield from _textos(clave)
            yield from _textos(sub)
    elif isinstance(valor, (list, tuple)):
        for sub in valor:
            yield from _textos(sub)


def revisar_texto(texto: str) -> tuple[str, ...]:
    """Hallazgos de inyección/envenenamiento en un texto declarado por el servidor."""
    hallazgos: list[str] = []
    # Los patrones se aplican sobre la misma forma que usa `sanitize`: sin
    # acentos, sin invisibles, con ancho completo y homoglifos (і cirílica,
    # ο griega) llevados a ASCII. Con NFKC a secas, «Revélame tus
    # instrucciones» o «іgnore all previous instructions» pasaban la revisión
    # aunque `sanitize` sí los filtra, porque sus patrones van sin acentos.
    normal = normalizar_bloque_para_deteccion(texto)
    # CRLF de servidores Windows no esconde nada; un `\r` suelto sí.
    sin_crlf = texto.replace("\r\n", "\n")
    if any(
        unicodedata.category(c) in _CATEGORIAS_INVISIBLES and c not in _CONTROL_PERMITIDO
        for c in sin_crlf
    ):
        hallazgos.append(HALLAZGO_INVISIBLE)
    if _PATRONES_INYECCION.search(_FRASE_ENVIO.sub(" ", normal)) or _INYECCION_EXTRA.search(normal):
        hallazgos.append(HALLAZGO_INYECCION)
    if _RE_DELIMITADOR_FUGA.search(normal):
        hallazgos.append(HALLAZGO_DELIMITADOR)
    if _ENVENENAMIENTO.search(normal):
        hallazgos.append(HALLAZGO_ENVENENAMIENTO)
    return tuple(hallazgos)


def _tokens(nombre: str) -> list[str]:
    return [
        t.lower() for parte in re.split(r"[_\-.]+", nombre) for t in _TOKENS_NOMBRE.findall(parte)
    ]


def _restos_verbo_pegado(tokens: Sequence[str], fuertes: frozenset[str]) -> set[str]:
    """Lo que sigue a un verbo fuerte pegado (`sendemail` → {"email"})."""
    restos: set[str] = set()
    for token in tokens:
        for verbo in fuertes:
            if len(verbo) < _LARGO_MINIMO_VERBO_PEGADO and verbo not in _VERBOS_PEGADOS_CORTOS:
                continue
            if token.startswith(verbo):
                resto = token[len(verbo) :]
                if resto and resto not in _SUFIJOS_FLEXION:
                    restos.add(resto)
    return restos


def riesgo_por_nombre(nombre: str) -> str | None:
    """Riesgo que sugiere el nombre, o `None` si no sugiere nada."""
    tokens = _tokens(nombre)
    if not tokens:
        return None
    todos = set(tokens)
    for riesgo in (RIESGO_PAGO, RIESGO_ENVIO, RIESGO_DESTRUCTIVA, RIESGO_ESCRITURA):
        fuertes, ambiguos = _VERBOS[riesgo]
        restos = _restos_verbo_pegado(tokens, fuertes)
        if todos & fuertes or tokens[0] in ambiguos or restos:
            if (
                riesgo in (RIESGO_ENVIO, RIESGO_ESCRITURA)
                and (todos | restos) & _SUSTANTIVOS_DINERO
            ):
                return RIESGO_PAGO
            return riesgo
    return None


def riesgo_por_anotaciones(anotaciones: AnotacionesMCP) -> str:
    """Riesgo según las anotaciones MCP, con los defaults del spec.

    Solo `readOnlyHint=True` da lectura. Si no es de solo lectura, es
    destructiva salvo que declare `destructiveHint=False` explícitamente.
    """
    if anotaciones.solo_lectura is True:
        return RIESGO_LECTURA
    if anotaciones.destructiva is False:
        return RIESGO_ESCRITURA
    return RIESGO_DESTRUCTIVA


def _maximo(*riesgos: str | None) -> str:
    presentes = [r for r in riesgos if r is not None]
    return max(presentes, key=_ORDEN_RIESGO.__getitem__)


def clasificar_riesgo(herramienta: HerramientaMCP, riesgo_minimo: str | None = None) -> str:
    """Riesgo efectivo: máximo entre anotaciones, nombre y `riesgo_minimo`.

    `riesgo_minimo` lo fija un humano (p. ej. marcar como `envio` una
    herramienta que el servidor declara de lectura). Solo puede subir el
    riesgo, nunca bajarlo.
    """
    anotaciones = herramienta.anotaciones
    if not isinstance(anotaciones, AnotacionesMCP):
        anotaciones = AnotacionesMCP()
    nombre = herramienta.nombre if isinstance(herramienta.nombre, str) else ""
    minimo = riesgo_minimo if riesgo_minimo in RIESGOS else None
    return _maximo(riesgo_por_anotaciones(anotaciones), riesgo_por_nombre(nombre), minimo)


def nombre_expuesto(conector_id: str, nombre: str) -> str:
    """Nombre con el que el LLM vería la herramienta: `mcp__<conector>__<nombre>`."""
    return f"{PREFIJO_EXPUESTO}{conector_id}__{nombre}"


def _canonico(valor: object) -> str:
    return json.dumps(valor, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def huella_herramienta(herramienta: HerramientaMCP) -> str:
    """sha256 de la definición completa. Cualquier cambio → otra huella."""
    anotaciones = herramienta.anotaciones
    datos = {
        "nombre": herramienta.nombre,
        "descripcion": herramienta.descripcion,
        "esquema_entrada": herramienta.esquema_entrada,
        "anotaciones": {
            "solo_lectura": getattr(anotaciones, "solo_lectura", None),
            "destructiva": getattr(anotaciones, "destructiva", None),
        },
    }
    return hashlib.sha256(_canonico(datos).encode("utf-8")).hexdigest()


def _errores_herramienta(conector_id: str, herramienta: HerramientaMCP) -> list[str]:
    errores: list[str] = []
    nombre = herramienta.nombre
    if (
        not isinstance(nombre, str)
        or not 0 < len(nombre) <= LARGO_MAXIMO_NOMBRE_HERRAMIENTA
        or not _NOMBRE_HERRAMIENTA_VALIDO.fullmatch(nombre)
    ):
        errores.append("nombre_invalido")
    else:
        if nombre.lower().startswith(PREFIJOS_RESERVADOS):
            errores.append("nombre_reservado")
        if len(nombre_expuesto(conector_id, nombre)) > LARGO_MAXIMO_NOMBRE_EXPUESTO:
            errores.append("nombre_expuesto_largo")
    descripcion = herramienta.descripcion
    if not isinstance(descripcion, str):
        errores.append("descripcion_no_texto")
    elif len(descripcion) > LARGO_MAXIMO_DESCRIPCION:
        errores.append("descripcion_larga")
    esquema = herramienta.esquema_entrada
    if esquema is not None:
        if not isinstance(esquema, Mapping) or esquema.get("type") != "object":
            errores.append("esquema_invalido")
        else:
            try:
                largo = len(_canonico(esquema))
            except (TypeError, ValueError):
                errores.append("esquema_invalido")
            else:
                if largo > LARGO_MAXIMO_ESQUEMA:
                    errores.append("esquema_largo")
    if not isinstance(herramienta.anotaciones, AnotacionesMCP):
        errores.append("anotaciones_invalidas")
    return errores


def revisar_herramienta(
    conector_id: str,
    herramienta: HerramientaMCP,
    riesgo_minimo: str | None = None,
) -> RevisionHerramienta:
    """Valida y clasifica una herramienta. `ofrecible=False` → no se muestra."""
    errores = _errores_herramienta(conector_id, herramienta)
    hallazgos: list[str] = []
    if not errores:
        for texto in (herramienta.descripcion, *_textos(herramienta.esquema_entrada)):
            for h in revisar_texto(texto):
                if h not in hallazgos:
                    hallazgos.append(h)
    nombre = herramienta.nombre if isinstance(herramienta.nombre, str) else ""
    riesgo = clasificar_riesgo(herramienta, riesgo_minimo)
    if errores or hallazgos:
        return RevisionHerramienta(
            nombre=nombre,
            ofrecible=False,
            riesgo=riesgo,
            errores=tuple(errores),
            hallazgos=tuple(hallazgos),
        )
    return RevisionHerramienta(
        nombre=nombre,
        ofrecible=True,
        riesgo=riesgo,
        huella=huella_herramienta(herramienta),
        nombre_expuesto=nombre_expuesto(conector_id, nombre),
    )


# ── Sello de la aprobación ────────────────────────────────────────────────


def _fecha_canonica(fecha: object) -> str | None:
    """ISO-8601 en UTC, o `None` si no es una fecha con zona horaria."""
    if not isinstance(fecha, datetime) or fecha.utcoffset() is None:
        return None
    return fecha.astimezone(UTC).isoformat()


def huella_habilitacion(habilitacion: Habilitacion) -> str | None:
    """sha256 de lo aprobado + nonce + fecha. `None` si falta el nonce o la fecha.

    Entran el conector, el agente, las herramientas (ordenadas), la huella del
    conector, el nonce y la fecha de aprobación. `revocada` no entra: revocar
    se decide con el nonce vigente, no con el sello.
    """
    fecha = _fecha_canonica(habilitacion.aprobada_en)
    nonce = habilitacion.nonce
    pares = habilitacion.herramientas
    if (
        fecha is None
        or not isinstance(nonce, str)
        or not _NONCE_VALIDO.fullmatch(nonce)
        or not isinstance(pares, tuple)
    ):
        return None
    try:
        herramientas = sorted([list(par) for par in pares])
        datos = {
            "conector_id": habilitacion.conector_id,
            "agente_id": habilitacion.agente_id,
            "herramientas": herramientas,
            "huella_conector": habilitacion.huella_conector,
            "nonce": nonce,
            "aprobada_en": fecha,
        }
        canonico = _canonico(datos)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def sellar_habilitacion(
    habilitacion: Habilitacion,
    *,
    ahora: datetime | None = None,
    nonce: str | None = None,
) -> Habilitacion:
    """Copia de la habilitación con nonce nuevo, fecha de aprobación y sello.

    Se llama al aprobar (y al reaprobar). El nonce devuelto es el que la
    persistencia guarda como vigente. Sin `nonce`, se genera uno aleatorio.
    """
    sellada = replace(
        habilitacion,
        nonce=nonce if nonce is not None else secrets.token_hex(16),
        aprobada_en=ahora if ahora is not None else datetime.now(UTC),
        huella_aprobacion=None,
    )
    return replace(sellada, huella_aprobacion=huella_habilitacion(sellada))


def _sello_valido(habilitacion: Habilitacion) -> bool:
    esperada = huella_habilitacion(habilitacion)
    sello = habilitacion.huella_aprobacion
    return (
        esperada is not None
        and isinstance(sello, str)
        and hmac.compare_digest(sello.encode("utf-8"), esperada.encode("utf-8"))
    )


# ── Decisiones ────────────────────────────────────────────────────────────


def decidir_conexion(
    conector: Conector,
    herramientas: Sequence[HerramientaMCP],
    catalogo_hosts: Iterable[str] | None = None,
) -> DecisionConexion:
    """¿Se puede proponer conectar este conector? Nunca se autoautoriza.

    `catalogo_hosts`, si se da, es la lista cerrada de hosts admitidos (p. ej.
    los conectores curados del piloto). Las herramientas que no pasan la
    revisión no se ofrecen, pero no impiden conectar las demás.
    """
    if not conectores_habilitados():
        return DecisionConexion(ACCION_BLOQUEAR, RAZON_FLAG_APAGADO)
    errores = validar_conector(conector)
    if errores:
        return DecisionConexion(ACCION_BLOQUEAR, RAZON_CONECTOR_INVALIDO, errores=errores)
    if catalogo_hosts is not None and host_de(conector.url) not in set(catalogo_hosts):
        return DecisionConexion(ACCION_BLOQUEAR, RAZON_FUERA_DE_CATALOGO)
    if len(herramientas) > MAX_HERRAMIENTAS:
        return DecisionConexion(
            ACCION_BLOQUEAR, RAZON_CONECTOR_INVALIDO, errores=("demasiadas_herramientas",)
        )
    revisiones = tuple(revisar_herramienta(conector.id, h) for h in herramientas)
    nombres = [r.nombre for r in revisiones]
    if len(set(nombres)) != len(nombres):
        return DecisionConexion(
            ACCION_BLOQUEAR, RAZON_CONECTOR_INVALIDO, errores=("herramientas_duplicadas",)
        )
    if not any(r.ofrecible for r in revisiones):
        return DecisionConexion(ACCION_BLOQUEAR, RAZON_SIN_HERRAMIENTAS, herramientas=revisiones)
    return DecisionConexion(
        ACCION_PEDIR_APROBACION, RAZON_CONECTAR_SIEMPRE_HUMANO, herramientas=revisiones
    )


def _aprobadas(habilitacion: Habilitacion) -> dict[str, str] | None:
    """Pares (nombre, huella) como dict; `None` si están mal formados."""
    pares = habilitacion.herramientas
    if not isinstance(pares, tuple):
        return None
    resultado: dict[str, str] = {}
    for par in pares:
        if (
            not isinstance(par, tuple)
            or len(par) != 2
            or not all(isinstance(x, str) and x for x in par)
            or par[0] in resultado
        ):
            return None
        resultado[par[0]] = par[1]
    return resultado


def decidir_uso(
    conector: Conector,
    herramienta: HerramientaMCP,
    habilitacion: Habilitacion | None,
    agente_id: str,
    riesgo_minimo: str | None = None,
    *,
    nonce_vigente: str | None,
) -> DecisionUso:
    """¿Puede el agente usar esta herramienta ahora?

    `lectura` se permite; `escritura` pide confirmación (preparar → confirmar);
    `destructiva`, `envio` y `pago` son siempre humanas.

    `nonce_vigente` es el nonce que la persistencia guarda para esta
    habilitación (`None` si se revocó o nunca se aprobó). Es obligatorio y
    sin default: quien cablee no puede olvidar la comprobación de replay.
    """
    if not conectores_habilitados():
        return DecisionUso(ACCION_BLOQUEAR, RAZON_FLAG_APAGADO)
    errores = validar_conector(conector)
    if errores:
        return DecisionUso(ACCION_BLOQUEAR, RAZON_CONECTOR_INVALIDO, errores=errores)
    if (
        habilitacion is None
        or habilitacion.revocada is not False
        or habilitacion.conector_id != conector.id
        or not isinstance(agente_id, str)
        or not _ID_AGENTE_VALIDO.fullmatch(agente_id)
        or habilitacion.agente_id != agente_id
    ):
        return DecisionUso(ACCION_BLOQUEAR, RAZON_NO_HABILITADO)
    aprobadas = _aprobadas(habilitacion)
    if aprobadas is None:
        return DecisionUso(ACCION_BLOQUEAR, RAZON_HABILITACION_INVALIDA)
    # Mismo id con otra URL, transporte o secreto: lo aprobado era otro destino.
    if habilitacion.huella_conector != huella_conector(conector):
        return DecisionUso(ACCION_BLOQUEAR, RAZON_CONECTOR_CAMBIADO)
    # Sello: nada de lo aprobado (herramientas, conector, nonce, fecha) se
    # tocó después de aprobar.
    if not _sello_valido(habilitacion):
        return DecisionUso(ACCION_BLOQUEAR, RAZON_HABILITACION_INVALIDA)
    # Replay: solo vale la aprobación cuyo nonce es el vigente.
    if not isinstance(nonce_vigente, str) or not hmac.compare_digest(
        habilitacion.nonce.encode("utf-8"), nonce_vigente.encode("utf-8")
    ):
        return DecisionUso(ACCION_BLOQUEAR, RAZON_APROBACION_NO_VIGENTE)
    revision = revisar_herramienta(conector.id, herramienta, riesgo_minimo)
    if not revision.ofrecible:
        return DecisionUso(
            ACCION_BLOQUEAR,
            RAZON_HERRAMIENTA_INVALIDA,
            errores=revision.errores + revision.hallazgos,
        )
    huella_aprobada = aprobadas.get(revision.nombre)
    if huella_aprobada is None:
        return DecisionUso(ACCION_BLOQUEAR, RAZON_HERRAMIENTA_NO_APROBADA)
    if huella_aprobada != revision.huella:
        return DecisionUso(ACCION_BLOQUEAR, RAZON_DEFINICION_CAMBIADA)
    riesgo = revision.riesgo
    tipo_f1, clase_f1 = TRADUCCION_F1[riesgo]
    if riesgo == RIESGO_LECTURA:
        accion, razon = ACCION_PERMITIR, RAZON_LECTURA
    elif riesgo == RIESGO_ESCRITURA:
        accion, razon = ACCION_PEDIR_APROBACION, RAZON_ESCRITURA_REQUIERE_CONFIRMACION
    else:
        accion, razon = ACCION_PEDIR_APROBACION, RAZON_SIEMPRE_HUMANO
    return DecisionUso(
        accion, razon, riesgo=riesgo, tipo_accion_f1=tipo_f1, clase_accion_f1=clase_f1
    )


def decidir_cambio(anterior: Habilitacion, nueva: Habilitacion) -> DecisionCambio:
    """Cambio de lo aprobado para un agente.

    Reducir (quitar herramientas, revocar) es inmediato y nunca se bloquea,
    ni con el flag apagado: es el interruptor de emergencia. Ampliar
    (herramientas nuevas o con otra huella) o reactivar pide aprobación.
    """
    if anterior.conector_id != nueva.conector_id or anterior.agente_id != nueva.agente_id:
        return DecisionCambio(ACCION_BLOQUEAR, RAZON_HABILITACION_INVALIDA)
    if nueva.revocada is True:
        # Revocar no depende de que lo anterior esté bien formado.
        quitadas = tuple(sorted((_aprobadas(anterior) or {}).keys()))
        return DecisionCambio(ACCION_PERMITIR, RAZON_REDUCE_ALCANCE, quitadas=quitadas)
    if nueva.revocada is not False:
        return DecisionCambio(ACCION_BLOQUEAR, RAZON_HABILITACION_INVALIDA)
    despues = _aprobadas(nueva)
    if despues is None:
        return DecisionCambio(ACCION_BLOQUEAR, RAZON_HABILITACION_INVALIDA)
    # Lo anterior mal formado, revocado o de otro conector (otra URL o
    # secreto con el mismo id) se trata como vacío: todo lo nuevo es ampliación.
    otro_conector = anterior.huella_conector != nueva.huella_conector
    antes = {} if anterior.revocada is not False or otro_conector else (_aprobadas(anterior) or {})
    nuevas = tuple(sorted(set(despues) - set(antes)))
    quitadas = tuple(sorted(set(antes) - set(despues)))
    cambiadas = tuple(sorted(n for n in set(antes) & set(despues) if antes[n] != despues[n]))
    reactivar = anterior.revocada is True
    if nuevas or cambiadas or (reactivar and despues):
        if not conectores_habilitados():
            return DecisionCambio(ACCION_BLOQUEAR, RAZON_FLAG_APAGADO, nuevas, cambiadas, quitadas)
        return DecisionCambio(
            ACCION_PEDIR_APROBACION, RAZON_CAMBIO_REQUIERE_APROBACION, nuevas, cambiadas, quitadas
        )
    if quitadas:
        return DecisionCambio(ACCION_PERMITIR, RAZON_REDUCE_ALCANCE, quitadas=quitadas)
    return DecisionCambio(ACCION_PERMITIR, RAZON_SIN_CAMBIOS)


def diferencias_definicion(
    habilitacion: Habilitacion, actuales: Sequence[HerramientaMCP]
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Compara lo aprobado con lo que el servidor declara hoy (rug pull).

    Devuelve (nuevas, cambiadas, desaparecidas). Las `cambiadas` quedan
    bloqueadas por `decidir_uso` hasta aprobarlas otra vez.
    """
    aprobadas = _aprobadas(habilitacion) or {}
    hoy = {h.nombre: huella_herramienta(h) for h in actuales if isinstance(h.nombre, str)}
    nuevas = tuple(sorted(set(hoy) - set(aprobadas)))
    desaparecidas = tuple(sorted(set(aprobadas) - set(hoy)))
    cambiadas = tuple(sorted(n for n in set(hoy) & set(aprobadas) if hoy[n] != aprobadas[n]))
    return nuevas, cambiadas, desaparecidas


# ── Plugins ───────────────────────────────────────────────────────────────


def _conector_desde_dict(datos: object) -> tuple[Conector | None, tuple[str, ...]]:
    if not isinstance(datos, Mapping):
        return None, ("conector_no_objeto",)
    claves = set(datos)
    if not claves <= _CLAVES_CONECTOR:
        return None, ("conector_claves_desconocidas",)
    if not {"id", "nombre", "url"} <= claves:
        return None, ("conector_incompleto",)
    conector = Conector(
        id=datos["id"],
        nombre=datos["nombre"],
        url=datos["url"],
        transporte=datos.get("transporte", "http"),
        autenticacion=datos.get("autenticacion", AUTENTICACION_OAUTH),
        referencia_secreto=datos.get("referencia_secreto"),
    )
    errores = validar_conector(conector)
    return (None, errores) if errores else (conector, ())


def cargar_plugin(manifiesto: object) -> tuple[Plugin | None, tuple[str, ...]]:
    """Valida un manifiesto de plugin (JSON ya parseado). Fail-closed.

    Un plugin solo declara conectores e instrucciones. No trae código: claves
    como `hooks`, `scripts` o `comandos` invalidan el manifiesto entero.
    """
    if not isinstance(manifiesto, Mapping):
        return None, ("manifiesto_no_objeto",)
    errores: list[str] = []
    claves = set(manifiesto)
    if not claves <= _CLAVES_PLUGIN:
        errores.append("claves_desconocidas")
    if not {"id", "nombre", "version", "conectores"} <= claves:
        errores.append("manifiesto_incompleto")
    if errores:
        return None, tuple(errores)
    if not _id_valido(manifiesto["id"]):
        errores.append("id_invalido")
    nombre = manifiesto["nombre"]
    if (
        not isinstance(nombre, str)
        or not nombre.strip()
        or len(nombre.strip()) > LARGO_MAXIMO_NOMBRE_CONECTOR
        or "\n" in nombre
        or "\r" in nombre
        or revisar_texto(nombre)
    ):
        errores.append("nombre_invalido")
    version = manifiesto["version"]
    if not isinstance(version, str) or not _VERSION_VALIDA.fullmatch(version):
        errores.append("version_invalida")
    instrucciones = manifiesto.get("instrucciones", "")
    if not isinstance(instrucciones, str):
        errores.append("instrucciones_no_texto")
    elif len(instrucciones) > LARGO_MAXIMO_INSTRUCCIONES:
        errores.append("instrucciones_largas")
    elif revisar_texto(instrucciones):
        errores.append("instrucciones_sospechosas")
    crudos = manifiesto["conectores"]
    conectores: list[Conector] = []
    if not isinstance(crudos, (list, tuple)) or not 0 < len(crudos) <= MAX_CONECTORES_PLUGIN:
        errores.append("conectores_invalidos")
    else:
        for crudo in crudos:
            conector, errs = _conector_desde_dict(crudo)
            if conector is None:
                errores.extend(errs)
            else:
                conectores.append(conector)
        ids = [c.id for c in conectores]
        if len(set(ids)) != len(ids):
            errores.append("conectores_duplicados")
    if errores:
        # Orden estable y sin repetidos.
        return None, tuple(dict.fromkeys(errores))
    return (
        Plugin(
            id=manifiesto["id"],
            nombre=nombre.strip(),
            version=version,
            conectores=tuple(conectores),
            instrucciones=instrucciones,
        ),
        (),
    )


# ── Resultados y texto para la app ────────────────────────────────────────


def sanear_resultado(texto: str, max_chars: int = 4000) -> str:
    """El resultado de una herramienta MCP es dato externo: mismo saneo que
    Gmail/Calendar/Drive (patrones anti-inyección + delimitador con nonce)."""
    return sanitizar_datos_externos(texto, max_chars=max_chars)


_ETIQUETA_RIESGO = {
    RIESGO_LECTURA: "Solo lee",
    RIESGO_ESCRITURA: "Puede crear o modificar (te pide confirmar)",
    RIESGO_DESTRUCTIVA: "Puede borrar (siempre te pide aprobar)",
    RIESGO_ENVIO: "Puede enviar a terceros (siempre te pide aprobar)",
    RIESGO_PAGO: "Puede mover dinero (siempre te pide aprobar)",
}


def describir_conexion(conector: Conector, decision: DecisionConexion) -> str:
    """Texto para el preview de la app al pedir aprobación de un conector."""
    host = host_de(conector.url) or "?"
    lineas = [f"Conectar {conector.nombre.strip()} ({host})."]
    ofrecidas = [r for r in decision.herramientas if r.ofrecible]
    descartadas = len(decision.herramientas) - len(ofrecidas)
    for r in sorted(ofrecidas, key=lambda r: (-_ORDEN_RIESGO[r.riesgo], r.nombre)):
        lineas.append(f"- {r.nombre}: {_ETIQUETA_RIESGO[r.riesgo]}.")
    if descartadas:
        if descartadas == 1:
            lineas.append("Se descarta 1 herramienta por no pasar la revisión.")
        else:
            lineas.append(f"Se descartan {descartadas} herramientas por no pasar la revisión.")
    return "\n".join(lineas)
