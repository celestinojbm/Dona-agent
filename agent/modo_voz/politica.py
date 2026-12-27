"""Política del modo voz: dictado, conversación y llamadas (F31).

Qué decide: si una sesión de voz puede empezar y seguir, qué hacer con cada
frase transcrita, qué acciones admite la voz, si Dona puede llamar al usuario y
qué texto se puede leer en alto. No abre el micrófono, no transcribe, no
sintetiza, no marca números, no persiste y no está cableada a `transcriber.py`,
`tts.py`, `main.py` ni `brain.py`.

Modos:

- `dictado`: la voz se convierte en texto editable en la caja de mensaje. Nunca
  se envía solo, diga lo que diga la frase.
- `conversacion`: turnos hablados dentro de la app.
- `llamada`: Dona llama al teléfono del propio usuario.

Reglas de F31:

- **La voz pide, no autoriza.** Una transcripción puede equivocarse y no prueba
  quién habla (otra persona, un televisor). Decir «sí» o «confirmo» nunca
  aprueba nada: la aprobación se hace en la app. Ninguna herramienta
  `confirmar_*` se ejecuta desde la voz, aunque la pida el modelo.
- Por voz solo se ejecutan acciones de lectura y borrador, y solo si F1
  (`evaluar_politica`) también las permite. Gastos y envíos van a la app aunque
  el nivel L2–L4 los autorizara por escrito.
- Cancelar sí vale por voz: solo reduce lo que Dona hará.
- Solo se llama al número verificado del propio usuario. Nunca a terceros, y no
  se atienden llamadas entrantes: el identificador de llamada se falsifica.
- Una voz generada por IA cuenta como voz artificial para la TCPA. Hace falta un
  consentimiento propio para llamadas (el de WhatsApp no sirve), respetar STOP y
  la ventana 8:00–21:00 local. Lo que no se sabe (STOP, zona) bloquea.
- Pedir la baja funciona siempre, también con el flag apagado.
- No se guarda audio en ningún modo. `aviso_inicio_llamada` lo promete: quien
  cablee la llamada debe cumplirlo, también en el proveedor de telefonía.
- Tarjetas, SSN, claves y enlaces no se leen en alto; se remite a la app.

Al cablearla, las llamadas siguen el patrón de CLAUDE.md §3.1:
`preparar_llamada`, `confirmar_llamada` (en la app) y `cancelar_llamada`. Hay
que volver a consultar `decidir_llamada` justo antes de marcar.

Flag `DONA_MODO_VOZ_ENABLED` (apagado por defecto), leído en cada llamada. No
afecta a las notas de voz de WhatsApp y del chat web, que ya existen.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent.autonomia.politica import CLASES_SEGURAS_AUTO, evaluar_politica

_ENV_FLAG = "DONA_MODO_VOZ_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

MODO_DICTADO = "dictado"
MODO_CONVERSACION = "conversacion"
MODO_LLAMADA = "llamada"

# Duración máxima de una sesión, en segundos.
DURACION_MAXIMA = {
    MODO_DICTADO: 2 * 60,
    MODO_CONVERSACION: 15 * 60,
    MODO_LLAMADA: 10 * 60,
}
MODOS = frozenset(DURACION_MAXIMA)
# Tope por usuario y día sumando los tres modos: el audio se paga por minuto.
SEGUNDOS_MAXIMOS_DIA = 30 * 60
SEGUNDOS_MAXIMOS_SILENCIO = 30
LLAMADAS_MAXIMAS_DIA = 3

LARGO_MAXIMO_TRANSCRIPCION = 5000
# Igual que `_MAX_CHARS_TTS` en agent/tts.py (~45 s de audio).
LARGO_MAXIMO_HABLADO = 600

# Misma ventana que `agent/envio_gate.py`; un test comprueba que no divergen.
HORA_INICIO_LLAMADAS = 8
HORA_FIN_LLAMADAS = 21

# Versión del texto que acepta el usuario. Si el texto cambia, se sube y los
# consentimientos anteriores dejan de valer.
VERSION_CONSENTIMIENTO_LLAMADAS = 1

ACCION_PERMITIR = "permitir"
ACCION_BLOQUEAR = "bloquear"
ACCION_TERMINAR = "terminar"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_CONFIRMAR_EN_APP = "confirmar_en_app"
ACCION_BORRADOR = "borrador"
ACCION_RESPONDER = "responder"
ACCION_REPETIR = "pedir_repetir"
ACCION_CANCELAR = "cancelar_pendiente"
ACCION_BAJA = "procesar_baja"


@dataclass(frozen=True)
class DecisionVoz:
    """`razon` es un código estable. `segundos_maximos` solo se rellena al
    permitir una sesión o una llamada."""

    accion: str
    razon: str
    segundos_maximos: int = 0


@dataclass(frozen=True)
class SesionVoz:
    modo: str
    inicio: datetime
    ultima_actividad: datetime
    segundos_maximos: int


@dataclass(frozen=True)
class ConsentimientoLlamadas:
    """Permiso expreso del usuario para que Dona le llame con voz de IA."""

    telefono: str
    otorgado_en: datetime
    version: int


@dataclass(frozen=True)
class SolicitudLlamada:
    destino: str
    telefono_dueno: str
    telefono_verificado: bool
    consentimiento: ConsentimientoLlamadas | None
    # True = se dio de baja; None = no se pudo consultar. Solo False permite.
    opt_out: bool | None
    zona: str | None
    llamadas_hoy: int
    segundos_usados_hoy: int
    entrante: bool = False
    # Aprobación humana en la app, de uso único, ya verificada por F1.
    aprobada: bool = False


@dataclass(frozen=True)
class TextoHablado:
    texto: str
    # Algo se omitió o recortó: la app debe mostrar la respuesta completa.
    ver_en_app: bool


def modo_voz_habilitado() -> bool:
    """Interruptor maestro. Apagado (default) → no hay sesiones ni llamadas."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


def _es_conteo(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _utc(momento: object) -> datetime | None:
    """A UTC, o None si no es una fecha con zona. Restar dos fechas con la misma
    zona ignora el cambio de hora; en UTC no."""
    if not isinstance(momento, datetime) or momento.utcoffset() is None:
        return None
    return momento.astimezone(UTC)


# ── Sesión ────────────────────────────────────────────────────────────────


def decidir_inicio(
    *,
    modo: str,
    dueno: str,
    solicitante: str,
    microfono_autorizado: bool,
    segundos_usados_hoy: int,
    sesion_activa: bool,
) -> DecisionVoz:
    """¿Puede empezar una sesión en la app? Las llamadas van por
    `decidir_llamada`, que tiene más requisitos."""
    if not modo_voz_habilitado():
        return DecisionVoz(ACCION_BLOQUEAR, "flag_apagado")
    if modo == MODO_LLAMADA:
        return DecisionVoz(ACCION_BLOQUEAR, "usar_decidir_llamada")
    if modo not in (MODO_DICTADO, MODO_CONVERSACION):
        return DecisionVoz(ACCION_BLOQUEAR, "modo_desconocido")
    if not isinstance(dueno, str) or not dueno.strip() or solicitante != dueno:
        return DecisionVoz(ACCION_BLOQUEAR, "solo_dueno")
    if microfono_autorizado is not True:
        return DecisionVoz(ACCION_BLOQUEAR, "microfono_sin_permiso")
    if sesion_activa is not False:
        return DecisionVoz(ACCION_BLOQUEAR, "sesion_activa")
    return _con_tope_diario(modo, segundos_usados_hoy)


def _con_tope_diario(modo: str, segundos_usados_hoy: int) -> DecisionVoz:
    if not _es_conteo(segundos_usados_hoy):
        return DecisionVoz(ACCION_BLOQUEAR, "consumo_invalido")
    restante = SEGUNDOS_MAXIMOS_DIA - segundos_usados_hoy
    if restante <= 0:
        return DecisionVoz(ACCION_BLOQUEAR, "tope_diario")
    return DecisionVoz(ACCION_PERMITIR, "permitida", min(DURACION_MAXIMA[modo], restante))


def decidir_continuacion(sesion: SesionVoz, *, ahora: datetime) -> DecisionVoz:
    """¿Sigue abierta la sesión? Un micrófono olvidado se cierra solo. Ante
    fechas incoherentes también se cierra."""
    if not modo_voz_habilitado():
        return DecisionVoz(ACCION_TERMINAR, "flag_apagado")
    if sesion.modo not in MODOS or not _es_conteo(sesion.segundos_maximos):
        return DecisionVoz(ACCION_TERMINAR, "sesion_invalida")
    inicio, ultima, actual = _utc(sesion.inicio), _utc(sesion.ultima_actividad), _utc(ahora)
    if inicio is None or ultima is None or actual is None or not inicio <= ultima <= actual:
        return DecisionVoz(ACCION_TERMINAR, "reloj_invalido")
    maximo = min(sesion.segundos_maximos, DURACION_MAXIMA[sesion.modo])
    transcurrido = (actual - inicio).total_seconds()
    if transcurrido >= maximo:
        return DecisionVoz(ACCION_TERMINAR, "duracion_maxima")
    if (actual - ultima).total_seconds() >= SEGUNDOS_MAXIMOS_SILENCIO:
        return DecisionVoz(ACCION_TERMINAR, "silencio")
    return DecisionVoz(ACCION_PERMITIR, "en_curso", int(maximo - transcurrido))


# ── Turnos ────────────────────────────────────────────────────────────────

# Frases completas, ya normalizadas (minúsculas, sin acentos ni puntuación).
# El transcriptor puntúa («Sí.»), así que comparar el texto crudo no basta.
_CONFIRMACIONES = frozenset(
    {
        "si", "si si", "dale", "si dale", "ok", "okay", "vale", "claro", "de acuerdo",
        "adelante", "hazlo", "si hazlo", "confirmar", "confirma", "confirmo", "si confirmo",
        "confirmado", "apruebo", "aprobar", "aprobado", "autorizo", "yes",
    }
)
_CANCELACIONES = frozenset(
    {
        "no", "no no", "cancelar", "cancela", "cancelalo", "no lo hagas", "mejor no",
        "dejalo", "olvidalo", "no gracias",
    }
)
# Bajas propias de una llamada, que la lista TCPA de texto no recoge. La FCC
# acepta cualquier forma razonable de pedirlo, así que no se delegan al modelo.
_BAJAS_HABLADAS = frozenset(
    {
        "stop", "stop stop", "stop calling", "stop calling me", "don t call me",
        "don t call me again", "do not call me", "do not call me again",
        "no me llames", "no me llames mas", "no me llame", "no me llame mas",
        "no me llamen", "no me llamen mas", "no me vuelvas a llamar",
        "no me vuelva a llamar", "no me vuelvan a llamar", "no vuelvas a llamarme",
        "no vuelvas a llamar", "deja de llamarme", "deje de llamarme", "dejen de llamarme",
        "deja de llamar", "no mas llamadas", "no quiero mas llamadas",
        "no quiero recibir llamadas", "no quiero recibir mas llamadas",
        "no quiero que me llames", "no quiero que me llames mas",
    }
)
_DESPEDIDAS = frozenset(
    {
        "adios", "chao", "hasta luego", "cuelga", "colgar", "termina", "terminar",
        "termina la conversacion", "eso es todo",
    }
)


def _normalizar_frase(texto: str) -> str:
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    )
    palabras = re.sub(r"[\W_]+", " ", sin_acentos).split()
    if len(palabras) > 1 and palabras[0] == "dona":
        palabras = palabras[1:]
    if len(palabras) > 1 and palabras[-1] == "dona":
        palabras = palabras[:-1]
    return " ".join(palabras)


def _es_baja_hablada(transcripcion: object) -> bool:
    if not isinstance(transcripcion, str) or len(transcripcion) > LARGO_MAXIMO_TRANSCRIPCION:
        return False
    frase = _normalizar_frase(transcripcion)
    return frase.removeprefix("por favor ").removesuffix(" por favor") in _BAJAS_HABLADAS


def decidir_turno(
    *,
    modo: str,
    transcripcion: str | None,
    es_opt_out: bool,
    hay_pendiente: bool,
) -> DecisionVoz:
    """Qué hacer con una frase transcrita.

    `es_opt_out` lo calcula el llamador con `proactivity.es_comando_stop_tcpa`,
    la misma detección que usa el texto; aquí se suman las bajas propias de una
    llamada («no me llames más»). En conversación y llamada va antes que
    todo, también con el flag apagado. En dictado no: la frase es un borrador, y
    la baja se detecta al enviarlo, como en cualquier mensaje.

    `responder` pasa la frase al modelo, pero no le da permiso para nada: cada
    acción que proponga pasa por `decidir_accion`.
    """
    if modo != MODO_DICTADO and (es_opt_out or _es_baja_hablada(transcripcion)):
        return DecisionVoz(ACCION_BAJA, "opt_out")
    if not modo_voz_habilitado():
        return DecisionVoz(ACCION_BLOQUEAR, "flag_apagado")
    if modo not in MODOS:
        return DecisionVoz(ACCION_BLOQUEAR, "modo_desconocido")
    if not isinstance(transcripcion, str) or not transcripcion.strip():
        return DecisionVoz(ACCION_REPETIR, "transcripcion_vacia")
    if len(transcripcion) > LARGO_MAXIMO_TRANSCRIPCION:
        return DecisionVoz(ACCION_REPETIR, "transcripcion_larga")
    if modo == MODO_DICTADO:
        return DecisionVoz(ACCION_BORRADOR, "dictado_nunca_envia")

    frase = _normalizar_frase(transcripcion)
    if not frase:
        return DecisionVoz(ACCION_REPETIR, "transcripcion_vacia")
    if hay_pendiente and frase in _CANCELACIONES:
        return DecisionVoz(ACCION_CANCELAR, "cancelacion_por_voz")
    if hay_pendiente and frase in _CONFIRMACIONES:
        return DecisionVoz(ACCION_CONFIRMAR_EN_APP, "voz_no_autoriza")
    if frase in _DESPEDIDAS:
        return DecisionVoz(ACCION_TERMINAR, "despedida")
    return DecisionVoz(ACCION_RESPONDER, "turno_normal")


def decidir_accion(
    *,
    herramienta: str,
    tipo_accion: str,
    clase_accion: str,
    cotizacion_creditos: int = 0,
    config=None,
    consumo_periodo_creditos: int = 0,
) -> DecisionVoz:
    """¿Se puede ejecutar por voz una acción que propone el modelo?

    `tipo_accion` y `clase_accion` deben salir del catálogo, no del modelo.
    Más estricta que F1, nunca más laxa.
    """
    if not modo_voz_habilitado():
        return DecisionVoz(ACCION_BLOQUEAR, "flag_apagado")
    if not isinstance(herramienta, str) or not herramienta.strip():
        return DecisionVoz(ACCION_BLOQUEAR, "herramienta_invalida")
    # En cualquier posición: un prefijo («mcp__x__confirmar_envio») no la esconde.
    if "confirmar" in herramienta.lower():
        return DecisionVoz(ACCION_CONFIRMAR_EN_APP, "voz_no_autoriza")
    if clase_accion not in CLASES_SEGURAS_AUTO:
        return DecisionVoz(ACCION_CONFIRMAR_EN_APP, "solo_lectura_y_borrador")
    if not _es_conteo(cotizacion_creditos) or cotizacion_creditos > 0:
        # Una «lectura» con coste es un gasto mal clasificado.
        return DecisionVoz(ACCION_CONFIRMAR_EN_APP, "accion_con_coste")
    f1 = evaluar_politica(
        tipo_accion=tipo_accion,
        cotizacion_creditos=cotizacion_creditos,
        config=config,
        consumo_periodo_creditos=consumo_periodo_creditos,
        clase_accion=clase_accion,
    )
    if f1.requiere_humano:
        return DecisionVoz(ACCION_CONFIRMAR_EN_APP, f1.razon)
    return DecisionVoz(ACCION_PERMITIR, f1.razon)


# ── Llamadas ──────────────────────────────────────────────────────────────


def _telefono_canonico(telefono: object) -> str | None:
    """Solo dígitos con prefijo de país. Un número de 10 dígitos se toma como de
    EEUU, para que «305 555 0199» y «+1 305 555 0199» sean el mismo."""
    if not isinstance(telefono, str):
        return None
    digitos = re.sub(r"[^0-9]", "", telefono)
    if len(digitos) == 10 and not telefono.strip().startswith("+"):
        digitos = f"1{digitos}"
    return digitos if 11 <= len(digitos) <= 15 else None


def _consentimiento_vigente(
    consentimiento: ConsentimientoLlamadas | None, telefono: str, ahora: datetime
) -> bool:
    if not isinstance(consentimiento, ConsentimientoLlamadas):
        return False
    otorgado = _utc(consentimiento.otorgado_en)
    return (
        consentimiento.version == VERSION_CONSENTIMIENTO_LLAMADAS
        and _telefono_canonico(consentimiento.telefono) == telefono
        and otorgado is not None
        and otorgado <= ahora
    )


def _hora_local(zona: object, ahora: datetime) -> int | None:
    if not isinstance(zona, str) or not zona.strip():
        return None
    try:
        return ahora.astimezone(ZoneInfo(zona)).hour
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


def decidir_llamada(solicitud: SolicitudLlamada, *, ahora: datetime) -> DecisionVoz:
    """¿Puede Dona llamar? Bloquea, pide aprobación o permite.

    Una aprobación no salta ningún requisito: se comprueban todos antes de
    mirarla. No sustituye a `envio_gate`.
    """
    s = solicitud
    if not modo_voz_habilitado():
        return DecisionVoz(ACCION_BLOQUEAR, "flag_apagado")
    if s.entrante is not False:
        return DecisionVoz(ACCION_BLOQUEAR, "entrante_no_admitida")
    actual = _utc(ahora)
    if actual is None:
        return DecisionVoz(ACCION_BLOQUEAR, "reloj_invalido")
    destino, propio = _telefono_canonico(s.destino), _telefono_canonico(s.telefono_dueno)
    if destino is None or propio is None:
        return DecisionVoz(ACCION_BLOQUEAR, "telefono_invalido")
    if destino != propio:
        return DecisionVoz(ACCION_BLOQUEAR, "tercero_no_admitido")
    if s.telefono_verificado is not True:
        return DecisionVoz(ACCION_BLOQUEAR, "telefono_sin_verificar")
    if s.opt_out is not False:
        return DecisionVoz(ACCION_BLOQUEAR, "opt_out" if s.opt_out else "opt_out_desconocido")
    if not _consentimiento_vigente(s.consentimiento, destino, actual):
        return DecisionVoz(ACCION_BLOQUEAR, "sin_consentimiento_llamadas")
    hora = _hora_local(s.zona, actual)
    if hora is None:
        return DecisionVoz(ACCION_BLOQUEAR, "zona_desconocida")
    if not HORA_INICIO_LLAMADAS <= hora < HORA_FIN_LLAMADAS:
        return DecisionVoz(ACCION_BLOQUEAR, "fuera_de_horario")
    if not _es_conteo(s.llamadas_hoy):
        return DecisionVoz(ACCION_BLOQUEAR, "consumo_invalido")
    if s.llamadas_hoy >= LLAMADAS_MAXIMAS_DIA:
        return DecisionVoz(ACCION_BLOQUEAR, "tope_llamadas")
    tope = _con_tope_diario(MODO_LLAMADA, s.segundos_usados_hoy)
    if tope.accion != ACCION_PERMITIR:
        return tope
    if s.aprobada is not True:
        return DecisionVoz(ACCION_PEDIR_APROBACION, "llamada_requiere_aprobacion")
    return tope


def aviso_inicio_llamada() -> str:
    """Lo primero que se oye: quién llama, que es una IA y cómo darse de baja."""
    return (
        "Hola, soy Dona, un asistente de inteligencia artificial. "
        "Esta llamada no se graba. "
        "Di «stop» y no te vuelvo a llamar."
    )


# ── Texto que se lee en alto ──────────────────────────────────────────────

_SOLO_EN_APP = "Te dejo la respuesta en la app."
_BLOQUE_CODIGO = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
_ENLACE_MARKDOWN = re.compile(r"!?\[([^\[\]\n]{0,300})\]\([^()\s]{0,2000}\)")
_URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
# Dominio con ruta aunque falte el «https://»: los enlaces de pago llevan tokens.
_URL_SIN_ESQUEMA = re.compile(r"(?<![\w.@-])(?:[a-z0-9-]{1,63}\.){1,5}[a-z]{2,24}/\S*", re.IGNORECASE)
# El dato puede ir entre comillas y con espacios. Entre la etiqueta y el dato
# caben unas palabras: «la contraseña del wifi es …».
_VALOR = r"""(?:"[^"\n]{1,200}"|«[^»\n]{1,200}»|“[^”\n]{1,200}”|\S+)"""
_NEXO = r"[^.:=\n]{0,40}?\s{0,3}(?:(?:\b(?:es|is)\b\s{0,3})?[:=]|\b(?:es|is)\b)\s{0,3}(?:(?:el|la)\s)?"
_CONTRASENA = re.compile(
    rf"\b(contraseña|contrasena|password|clave de acceso|pin|cvv|cvc)\b{_NEXO}{_VALOR}",
    re.IGNORECASE,
)
# Etiquetas ambiguas («la clave del éxito es…»): solo si el dato lleva un dígito.
_CLAVE = re.compile(
    r"\b(clave|token|api key|c[oó]digo de (?:verificaci[oó]n|seguridad|acceso))\b"
    rf"{_NEXO}(?=\S*\d){_VALOR}",
    re.IGNORECASE,
)
_PIN_SIN_NEXO = re.compile(r"\b(pin|cvv|cvc)\b\s{0,3}\d{3,8}(?!\d)", re.IGNORECASE)
# Separadores de cifras que escribe un modelo: espacios (también el duro),
# guiones tipográficos y puntos.
_SEP = r"(?:[^\S\r\n]{1,3}|[-‐-―−.])"
_SSN = re.compile(rf"(?<!\d)\d{{3}}{_SEP}\d{{2}}{_SEP}\d{{4}}(?!\d)")
_SSN_ETIQUETADO = re.compile(r"\b(ssn|itin|seguro social)\b[^\d\n]{0,20}\d{9}(?!\d)", re.IGNORECASE)
# 13 dígitos o más, con o sin separadores: tarjetas y cuentas. Los teléfonos
# (hasta 12 dígitos en la práctica) se conservan: oírlos es útil. Los puntos solo
# cuentan en grupos de cuatro; si no, serían miles («3.400.000»).
_NUMERO_LARGO = re.compile(
    r"(?<!\d)(?:\d(?:(?:[^\S\r\n]{1,3}|[-‐-―−])?\d){12,}|\d{4}(?:\.\d{4}){3})(?!\d)"
)
# Claves de API y tokens: 20 o más caracteres seguidos con letras y dígitos.
_TOKEN = re.compile(r"(?<![\w-])[\w-]{20,}(?![\w-])")
_TABLA = re.compile(r"^[ \t]*\|.*$", re.MULTILINE)
_PREFIJO_LINEA = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|>+[ \t]*|[-*•][ \t]+)", re.MULTILINE)
_MARCADORES = re.compile(r"[*`~]|(?<!\w)_|_(?!\w)")


def _ocultar_token(m: re.Match[str]) -> str:
    valor = m.group()
    es_clave = any(c.isdigit() for c in valor) and any(c.isalpha() for c in valor)
    return "una clave que no leo en alto" if es_clave else valor


def preparar_texto_hablado(texto: str | None) -> TextoHablado:
    """Convierte una respuesta escrita en algo que se puede oír.

    Quita formato y sustituye lo que no debe sonar delante de otras personas.
    Es una red de seguridad por patrones, no una garantía: un dato sensible
    escrito de otra forma puede pasar.
    """
    if not isinstance(texto, str) or not texto.strip():
        return TextoHablado(_SOLO_EN_APP, True)

    # Sin caracteres invisibles, que partirían un número o una clave.
    texto = "".join(
        c for c in unicodedata.normalize("NFC", texto) if unicodedata.category(c) != "Cf"
    )
    limpio = _BLOQUE_CODIGO.sub(" ", texto)
    limpio = _ENLACE_MARKDOWN.sub(r"\1", limpio)
    limpio = _TABLA.sub(" ", limpio)
    limpio = _URL.sub("un enlace", limpio)
    limpio = _URL_SIN_ESQUEMA.sub("un enlace", limpio)
    # Sin marcadores antes de buscar datos: «**4111** 1111…» también cuenta.
    limpio = _PREFIJO_LINEA.sub("", limpio)
    limpio = _MARCADORES.sub("", limpio)
    for etiqueta in (_CONTRASENA, _CLAVE, _PIN_SIN_NEXO, _SSN_ETIQUETADO):
        limpio = etiqueta.sub(r"\1: un dato que no leo en alto", limpio)
    limpio = _NUMERO_LARGO.sub("un número que no leo en alto", limpio)
    limpio = _SSN.sub("un número que no leo en alto", limpio)
    limpio = _TOKEN.sub(_ocultar_token, limpio)

    omitido = (
        "no leo en alto" in limpio
        or _BLOQUE_CODIGO.search(texto) is not None
        or _ENLACE_MARKDOWN.search(texto) is not None
        or _TABLA.search(texto) is not None
        or _URL.search(texto) is not None
        or _URL_SIN_ESQUEMA.search(texto) is not None
    )
    limpio = " ".join(limpio.split())
    if not re.search(r"\w", limpio):
        return TextoHablado(_SOLO_EN_APP, True)
    if len(limpio) > LARGO_MAXIMO_HABLADO:
        limpio = _recortar_en_frase(limpio, LARGO_MAXIMO_HABLADO - len(_SOLO_EN_APP) - 1)
        return TextoHablado(f"{limpio} {_SOLO_EN_APP}", True)
    return TextoHablado(limpio, omitido)


def _recortar_en_frase(texto: str, maximo: int) -> str:
    """Corta tras la última frase completa que quepa; si no hay, tras una
    palabra."""
    trozo = texto[:maximo]
    fin = max(trozo.rfind(f"{signo} ") for signo in ".!?")
    if fin > 0:
        return trozo[: fin + 1]
    # Un carácter menos: se añade el punto final.
    return f"{trozo[:-1].rsplit(' ', 1)[0].rstrip(' ,;:')}."
