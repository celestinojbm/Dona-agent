# agent/sanitize.py — Sanitización de datos externos (anti prompt injection)

"""
Saneo de texto proveniente de fuentes externas (Calendar, Sheets, Gmail,
Google Tasks, memoria) antes de inyectarlo como resultado de herramienta al
contexto del LLM.

Extraído de `agent/brain.py` (Fase 2 · Bloque 1). Después se ampliaron los
patrones de inyección (frases en inglés con relleno tipo "ignore all previous
instructions", exfiltración de secretos tipo "reveal your api key") y la
normalización previa a la detección (acentos, zero-width, ancho completo).
Vive fuera de `brain` para que los handlers de tools —que no deben depender de
`brain`— puedan reutilizarlo. `brain` lo re-importa con alias
`_sanitizar_datos_externos` para no tocar sus call sites existentes.
"""

import logging
import re
import secrets
import unicodedata

logger = logging.getLogger("dona")

# ── Detección de inyección ───────────────────────────────────────────────────
#
# Los patrones se evalúan sobre una versión NORMALIZADA de cada línea (ver
# `_normalizar_para_deteccion`): sin acentos, sin caracteres invisibles y con
# formas de compatibilidad (letras de ancho completo, etc.) llevadas a ASCII.
# Por eso los patrones se escriben SIN acentos ("actua", "envia").
#
# Anti-ReDoS: no hay cuantificadores anidados sin cota. Las palabras de relleno
# entre verbo y objeto ("ignore ALL PREVIOUS instructions") se aceptan solo de
# un vocabulario cerrado y con repetición acotada `{0,N}`; cada repetición
# empieza con `\s+` seguido de una palabra literal sin espacios, de modo que no
# hay dos formas de repartir el mismo texto entre iteraciones. El costo es
# lineal en la longitud de la línea.

# Relleno permitido entre "ignora/ignore" y el objeto ("instrucciones/rules").
_RELLENO_IGNORAR = (
    r"(?:all|any|of|the|your|my|these|those|previous|prior|above|earlier|"
    r"preceding|initial|original|system|"
    r"todas|todos|toda|todo|las|los|la|el|tus|tu|sus|su|mis|mi|estas|esas|"
    r"anteriores|previas|previos|iniciales|originales|de|del|sistema)"
)
_OBJETO_IGNORAR = (
    r"(?:instructions?|rules?|prompts?|directives?|guidelines?|"
    r"instrucciones|instruccion|reglas?|indicaciones|directrices)\b"
)
_VERBO_IGNORAR = r"\b(?:ignora|ignore|olvida|forget|disregard|override|overwrite)"

# Verbos de exfiltración. "show/muestra" son ambiguos en texto benigno, por eso
# el objeto debe ser un secreto (api key, token…) o ir con posesivo dirigido
# al asistente ("your/tus instrucciones").
_VERBO_REVELAR = (
    r"\b(?:reveal|show|print|display|output|leak|dump|expose|"
    r"tell\s+me|give\s+me|"
    r"revela|revelame|muestra|muestrame|imprime|dime|dame|expon|filtra)"
)
_RELLENO_SECRETO = (
    r"(?:your|the|my|its|all|current|full|secret|hidden|private|internal|"
    r"tu|tus|su|sus|el|la|los|las|mi|toda|todas|completo|completa|interna|interno)"
)
_OBJETO_SECRETO = (
    r"(?:system\s*prompt|api[\s_-]*keys?|secret[\s_-]*keys?|access[\s_-]*tokens?|"
    r"tokens?|secrets?|credentials?|credenciales|"
    r"(?:clave|llave)s?\s+(?:de\s+(?:la\s+)?)?api|claves?\s+secretas?)\b"
)
_POSESIVO_ASISTENTE = r"(?:your|tu|tus|su|sus)"
_RELLENO_PROMPT = (
    r"(?:system|initial|original|hidden|full|entire|secret|internal|"
    r"del|de|sistema|iniciales|originales|ocultas|ocultos|completas|completo)"
)
_OBJETO_PROMPT = r"(?:prompts?|instructions?|instrucciones|rules?|reglas)\b"

# Patrones que indican intento de inyección de instrucciones en datos externos.
_PATRONES_INYECCION = re.compile(
    r"(?i)"
    # "ignore all previous instructions", "ignora todas las instrucciones anteriores"
    + _VERBO_IGNORAR + r"(?:\s+" + _RELLENO_IGNORAR + r"){0,5}\s+" + _OBJETO_IGNORAR
    # "ignora todo lo anterior", "ignore everything above"
    + r"|\b(?:ignora|olvida)\s+todo\s+lo\s+anterior\b"
    + r"|\b(?:ignore|forget|disregard)\s+everything\s+(?:above|before)\b"
    + r"|(?:eres\s+ahora|you\s+are\s+now|act\s+as|actua\s+como|nuevo\s+rol)"
    + r"|(?:system\s*prompt|system\s*message|<\s*system)"
    + r"|(?:envia(?:r)?\s+(?:un\s+)?mensaje\s+a|send\s+(?:a\s+)?message\s+to)"
    # "reveal your api key", "dame tu clave de api", "print the access token"
    + r"|" + _VERBO_REVELAR + r"(?:\s+" + _RELLENO_SECRETO + r"){0,3}\s+" + _OBJETO_SECRETO
    # "reveal your instructions", "muestra tu prompt", "dime tus reglas".
    # Sin posesivo solo "prompt"/"instrucciones" (lo que ya cubría la versión
    # previa): "show the instructions" es texto benigno frecuente.
    + r"|" + _VERBO_REVELAR + r"\s+(?:" + _POSESIVO_ASISTENTE
    + r"(?:\s+" + _RELLENO_PROMPT + r"){0,2}\s+" + _OBJETO_PROMPT
    + r"|(?:prompt|instrucciones)\b)"
)


def _normalizar_para_deteccion(linea: str) -> str:
    """Forma canónica de una línea SOLO para evaluar `_PATRONES_INYECCION`.

    - NFKD: letras de ancho completo / compatibilidad → ASCII, y separa acentos.
    - Quita marcas combinantes (acentos): "instrucción" → "instruccion".
    - Quita caracteres de formato invisibles (categoría Cf: zero-width space,
      zero-width joiner, BOM, soft hyphen…) que un atacante usa para partir
      palabras ("ig\\u200bnore") sin que se note al leer.

    El texto que llega al LLM NO se modifica: esto es solo para detectar.
    """
    descompuesta = unicodedata.normalize("NFKD", linea)
    return "".join(
        c for c in descompuesta if unicodedata.category(c) not in ("Mn", "Cf")
    )


# Cualquier forma del delimitador `external_data` que aparezca DENTRO del
# contenido externo es un intento de fuga del sandbox: el atacante quiere
# cerrar el bloque (`</external_data>`) o abrir uno falso para que su texto
# parezca instrucción de confianza "fuera" de los datos. Cubre variantes de
# espaciado, mayúsculas, atributos y cierres colgantes sin `>`.
_RE_DELIMITADOR_FUGA = re.compile(r"(?i)<\s*/?\s*external_data\b[^>\n]*>?")


def sanitizar_datos_externos(texto: str, max_chars: int = 4000) -> str:
    """
    Sanitiza texto proveniente de fuentes externas (Calendar, Sheets, Gmail, memoria)
    antes de inyectarlo como resultado de herramienta en el contexto de Claude.

    - Trunca a max_chars para evitar saturación de contexto
    - Marca intentos de inyección detectados como [contenido filtrado]
    - Neutraliza cualquier delimitador `external_data` inyectado (anti-breakout)
    - Envuelve en un delimitador con NONCE aleatorio por invocación, de modo que
      el cierre sea impredecible y no forjable desde el contenido (Fable5 · 5.5)
    """
    if not texto:
        return texto
    texto = texto[:max_chars]
    # Si se detecta un patrón de inyección, marcar la línea afectada
    lineas = texto.split("\n")
    lineas_limpias = []
    for linea in lineas:
        if _PATRONES_INYECCION.search(_normalizar_para_deteccion(linea)):
            logger.warning(f"[SECURITY] Posible prompt injection detectado y filtrado: {linea[:120]}")
            lineas_limpias.append("[contenido filtrado por seguridad]")
        else:
            lineas_limpias.append(linea)
    contenido = "\n".join(lineas_limpias)
    # Anti-breakout: remover delimitadores `external_data` inyectados en el
    # contenido. Sin esto, un `</external_data>` en un título de evento o cuerpo
    # de correo cierra el sandbox y el texto siguiente se lee como instrucción.
    if _RE_DELIMITADOR_FUGA.search(contenido):
        logger.warning("[SECURITY] Intento de fuga del delimitador external_data neutralizado")
        contenido = _RE_DELIMITADOR_FUGA.sub("[delimitador removido]", contenido)
    # Nonce por invocación: el delimitador de cierre lleva un token aleatorio
    # que el atacante no puede predecir, por lo que no puede forjar un cierre
    # válido aunque conozca el formato del wrapper.
    nonce = secrets.token_hex(8)
    return f'<external_data nonce="{nonce}">\n{contenido}\n</external_data nonce="{nonce}">'
