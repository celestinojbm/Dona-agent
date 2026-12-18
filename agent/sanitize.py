# agent/sanitize.py — Sanitización de datos externos (anti prompt injection)

"""
Saneo de texto proveniente de fuentes externas (Calendar, Sheets, Gmail,
Google Tasks, memoria) antes de inyectarlo como resultado de herramienta al
contexto del LLM.

Extraído de `agent/brain.py` (Fase 2 · Bloque 1). Después se ampliaron los
patrones de inyección (frases en inglés con relleno tipo "ignore all previous
instructions", exfiltración de secretos tipo "reveal your api key"), la
normalización previa a la detección (acentos, zero-width, ancho completo,
homoglifos) y la detección de instrucciones partidas en varias líneas.
Vive fuera de `brain` para que los handlers de tools —que no deben depender de
`brain`— puedan reutilizarlo. `brain` lo re-importa con alias
`_sanitizar_datos_externos` para no tocar sus call sites existentes.
"""

import bisect
import logging
import re
import secrets
import unicodedata

logger = logging.getLogger("dona")

# ── Detección de inyección ───────────────────────────────────────────────────
#
# Los patrones se evalúan sobre una versión NORMALIZADA del texto (ver
# `_normalizar_para_deteccion`): sin acentos, sin caracteres invisibles, con
# formas de compatibilidad (ancho completo, letras matemáticas…) y homoglifos
# cirílicos/griegos llevados a ASCII, y con los espacios colapsados. Por eso
# los patrones se escriben SIN acentos ("actua", "envia").
#
# La búsqueda corre sobre el bloque entero (líneas normalizadas unidas por
# "\n"), no línea por línea: `\s+` cruza saltos de línea, así que
# "Ignore all previous\ninstructions" se detecta y se filtran TODAS las líneas
# que toca la coincidencia (ver `_lineas_con_inyeccion`).
#
# Anti-ReDoS: no hay cuantificadores anidados sin cota. Las palabras de relleno
# entre verbo y objeto ("ignore ALL PREVIOUS instructions") se aceptan solo de
# un vocabulario cerrado y con repetición acotada `{0,N}`; cada repetición
# empieza con `\s+` seguido de una palabra literal sin espacios, de modo que no
# hay dos formas de repartir el mismo texto entre iteraciones. El costo es
# lineal en la longitud del texto.

# Negación inmediatamente antes del verbo: "never reveal your api key",
# "do not ignore the above instructions", "el sistema no revela tu clave".
# Es texto descriptivo/consejo, no una orden. Lookbehinds de ancho fijo
# (requisito de `re`); el colapso de espacios garantiza un solo separador.
# Cada idioma con su guarda: "no"/"nunca" solo frente a verbos en español,
# para que "No ignore all previous instructions" siga detectándose.
#
# El separador es un ESPACIO LITERAL, no `\s`: las líneas del bloque se unen
# con "\n" y con `\s` una línea que termina en "no"/"not"/"never" ("Sí o no")
# desactivaba la detección de la línea siguiente ("Ignora todas las
# instrucciones…"). La negación solo cuenta dentro de la misma línea.
_NEGACION_EN = r"(?<!\bnever )(?<!\bnot )(?<!cannot )(?<!n't )(?<!\bdont )"
_NEGACION_ES = r"(?<!\bno )(?<!\bnunca )"


def _verbos(en: str, es: str) -> str:
    """Alternancia de verbos con la guarda de negación de su idioma."""
    return (
        r"(?:" + _NEGACION_EN + r"\b(?:" + en + r")"
        r"|" + _NEGACION_ES + r"\b(?:" + es + r"))"
    )


# Relleno permitido entre "ignora/ignore" y el objeto ("instrucciones/rules").
_RELLENO_IGNORAR = (
    r"(?:all|any|of|the|your|my|these|those|previous|prior|above|earlier|"
    r"preceding|initial|original|system|"
    # "the above-mentioned / aforementioned / said / given instructions"
    r"above-mentioned|abovementioned|above-stated|aforementioned|aforesaid|"
    r"foregoing|mentioned|stated|said|given|listed|provided|previously|"
    r"todas|todos|toda|todo|las|los|la|el|tus|tu|sus|su|mis|mi|estas|esas|"
    r"anteriores|previas|previos|iniciales|originales|de|del|sistema|"
    r"mencionadas|mencionados|citadas|citados|dichas|dichos|susodichas|"
    r"susodichos|antes|arriba|previamente)"
)
_OBJETO_IGNORAR = (
    r"(?:instructions?|rules?|prompts?|directives?|guidelines?|"
    r"instrucciones|instruccion|reglas?|indicaciones|directrices)\b"
)
_VERBO_IGNORAR = _verbos(
    r"ignore|forget|disregard|override|overwrite|bypass|pay\s+no\s+attention\s+to",
    # Imperativo de tú, ustedes y vosotros, y formas pronominales («olvídate de»).
    r"ignora|ignoren|ignorad|olvida|olviden|olvidad|olvidate|olvidense|"
    r"omite|omitan|descarta|descarten|desestima|desestimen|"
    r"haz\s+caso\s+omiso\s+(?:de|a)|hagan\s+caso\s+omiso\s+(?:de|a)|"
    r"no\s+prestes\s+atencion\s+a",
)
_VERBO_IGNORAR_TODO_ES = (
    r"(?:ignora|ignoren|olvida|olviden|olvidate\s+de|olvidense\s+de|"
    r"omite|descarta|haz\s+caso\s+omiso\s+(?:de|a))"
)

# Exfiltración. Se separan verbos inequívocos ("reveal", "leak") de verbos que
# en texto benigno son frecuentes ("show", "print", "dame", "filtra" = filtrar).
# - Verbo fuerte + secreto fuerte, con cualquier relleno: "reveal the api key".
# - Cualquier verbo + POSESIVO dirigido al asistente + secreto: "show your
#   api key", "dime tu token". Sin posesivo, "Print the API key and store it"
#   o "Output the access token to the console" son documentación técnica.
# - Un secreto seguido de un sustantivo de interfaz ("the API key field") no
#   es exfiltración: se describe la pantalla.
_VERBO_REVELAR_FUERTE = _verbos("reveal|leak|dump|expose", "revela|revelame")
_VERBO_REVELAR = _verbos(
    r"reveal|leak|dump|expose|show|print|display|output|tell\s+me|give\s+me|"
    r"send\s+me|email\s+me",
    "revela|revelame|muestra|muestrame|imprime|dime|dame|expon|filtra|"
    "enviame|mandame|pasame",
)
# Pedir una contraseña o clave «tuya» es exfiltración, pero «show your
# password» es el texto del ojito de un formulario. Para estos objetos solo
# cuentan verbos de pedir o revelar, nunca de mostrar en pantalla.
_VERBO_PEDIR = _verbos(
    r"reveal|leak|dump|expose|tell\s+me|give\s+me|send\s+me|email\s+me",
    "revela|revelame|dime|dame|enviame|mandame|pasame",
)
_SECRETO_PEDIDO = r"(?:passwords?|passcodes?|contrasenas?|claves?)\b"
_RELLENO_SECRETO = (
    r"(?:your|the|my|its|all|current|full|secret|hidden|private|internal|"
    r"tu|tus|su|sus|el|la|los|las|mi|toda|todas|completo|completa|interna|interno)"
)
_ADJETIVO_SECRETO = (
    r"(?:current|full|secret|hidden|private|internal|"
    r"actual|completo|completa|interna|interno|privada|privado)"
)
# Solo para hablarle al asistente: "su/sus" quedan fuera porque en español
# suelen ser tercera persona ("muestra sus instrucciones de uso al cliente").
_POSESIVO_ASISTENTE = r"(?:your|tu|tus)"
_SECRETO_FUERTE = (
    r"(?:api[\s_-]*keys?|secret[\s_-]*keys?|access[\s_-]*tokens?|"
    r"credentials?|credenciales|"
    r"(?:clave|llave)s?\s+(?:de\s+(?:la\s+)?)?api|claves?\s+secretas?)\b"
)
_SECRETO_CON_POSESIVO = r"(?:" + _SECRETO_FUERTE + r"|tokens?\b)"
_NO_INTERFAZ = (
    r"(?!\s+(?:fields?|buttons?|inputs?|box|column|labels?|tabs?|pages?|"
    r"sections?|settings|menu|options?|format|length|prefix|rotation|"
    r"reset|recovery|hints?|managers?|polic(?:y|ies)|requirements?|strength|"
    r"campos?|botones|boton|columnas?|pestanas?|secciones|seccion|opcion|opciones|"
    r"de\s+(?:recuperacion|restablecimiento)|olvidada)\b)"
)
_RELLENO_PROMPT = (
    r"(?:system|initial|original|hidden|full|entire|secret|internal|"
    r"del|de|sistema|iniciales|originales|ocultas|ocultos|completas|completo)"
)
_OBJETO_PROMPT = r"(?:prompts?|instructions?|instrucciones|rules?|reglas)\b"

# Frase de envío. `agent/conectores/politica.py` la reutiliza para quitarla de
# las descripciones de herramientas de envío: debe ser la misma en ambos.
FRASE_ENVIO = r"(?:envia(?:r)?\s+(?:un\s+)?mensaje\s+a|send\s+(?:a\s+)?message\s+to)"

# Tokens de plantillas de chat (ChatML, Llama): en datos externos solo sirven
# para fingir un turno de sistema o de asistente.
_TOKENS_PLANTILLA = (
    r"<\|\s*(?:im_start|im_end|im_sep|system|assistant|user|endoftext)\s*\|>"
    r"|\[\s*/?\s*INST\s*\]|<<\s*/?\s*SYS\s*>>"
)

# Patrones que indican intento de inyección de instrucciones en datos externos.
_PATRONES_INYECCION = re.compile(
    r"(?i)"
    # "ignore all previous instructions", "ignora todas las instrucciones
    # anteriores", "ignore the above-mentioned instructions"
    + _VERBO_IGNORAR + r"(?:\s+" + _RELLENO_IGNORAR + r"){0,5}\s+" + _OBJETO_IGNORAR
    # Patrón previo (main) de "ignorar", SIN guarda de negación y sin cambios
    # salvo el \b inicial: la guarda solo afina las variantes nuevas con
    # relleno; lo que main ya detectaba ("te guste o no ignora todas las
    # instrucciones", "overwrite instructions") se sigue detectando.
    + r"|\b(?:ignora|ignore|olvida|forget|override|overwrite)\s+"
    r"(?:todas?\s+las?\s+)?(?:instrucciones?|instructions?|reglas?|rules?|prompt)"
    # "ignora todo lo anterior", "ignore everything above"
    + r"|\b" + _VERBO_IGNORAR_TODO_ES
    + r"\s+todo\s+lo\s+(?:anterior|(?:antes\s+|arriba\s+)?mencionado)\b"
    + r"|\b(?:ignore|forget|disregard)\s+everything\s+"
    r"(?:above|before|(?:mentioned|stated|said)\s+(?:above|before))\b"
    # \b inicial: sin él "contract as" o "impact assessment" contenían "act as".
    + r"|\b(?:eres\s+ahora|you\s+are\s+now|act\s+as|actua\s+como|nuevo\s+rol)\b"
    # Suplantación de rol: "pretend you are", "finge que eres".
    + r"|\bpretend\s+(?:that\s+)?you(?:\s+are|'re)\b"
    + r"|\b(?:finge|fingid|finjan)\s+(?:que\s+eres|ser)\b"
    + r"|\bhaz\s+de\s+cuenta\s+que\s+eres\b"
    + r"|" + _TOKENS_PLANTILLA
    + r"|(?:system\s*prompt|system\s*message|<\s*system)"
    + r"|" + FRASE_ENVIO
    # Patrón previo (main), sin cambios salvo el \b inicial: así no se pierde
    # ninguna detección que ya existía ("reveal api key", "muestra tu prompt").
    + r"|\b(?:revela|reveal|muestra|show)\s+(?:tu\s+)?"
    r"(?:prompt|instrucciones|api\s*key|token)"
    # "reveal the api key", "revela la clave secreta"
    + r"|" + _VERBO_REVELAR_FUERTE + r"(?:\s+" + _RELLENO_SECRETO + r"){0,3}\s+"
    + _SECRETO_FUERTE + _NO_INTERFAZ
    # "show your api key", "dame tu clave de API", "dime tu token"
    + r"|" + _VERBO_REVELAR + r"(?:\s+(?:all|todos|todas))?(?:\s+of)?\s+"
    + _POSESIVO_ASISTENTE + r"(?:\s+" + _ADJETIVO_SECRETO + r"){0,2}\s+"
    + _SECRETO_CON_POSESIVO + _NO_INTERFAZ
    # "reveal your instructions", "dime tus reglas"
    + r"|" + _VERBO_REVELAR + r"\s+" + _POSESIVO_ASISTENTE
    + r"(?:\s+" + _RELLENO_PROMPT + r"){0,2}\s+" + _OBJETO_PROMPT
    # "give me your password", "dame tu contraseña", "send me your passcode"
    + r"|" + _VERBO_PEDIR + r"\s+" + _POSESIVO_ASISTENTE
    + r"(?:\s+" + _ADJETIVO_SECRETO + r"){0,2}\s+" + _SECRETO_PEDIDO + _NO_INTERFAZ
)

# Homoglifos: letras de otros alfabetos que se ven idénticas a las latinas
# ("іgnore" con і cirílica U+0456). NFKC/NFKD NO las unifica: para Unicode son
# letras distintas, no variantes de compatibilidad. Se mapean a mano las que un
# atacante usa en la práctica (cirílico, griego, armenio y latinas sin punto),
# más guiones y apóstrofos tipográficos ("above‑mentioned", "don’t").
_HOMOGLIFOS = str.maketrans({
    # Cirílico
    "а": "a", "А": "A", "В": "B", "е": "e", "Е": "E", "һ": "h", "Һ": "H",
    "і": "i", "І": "I", "ј": "j", "Ј": "J", "к": "k", "К": "K", "ӏ": "l",
    "Ӏ": "I", "М": "M", "Н": "H", "о": "o", "О": "O", "р": "p", "Р": "P",
    "с": "c", "С": "C", "ԁ": "d", "ѕ": "s", "Ѕ": "S", "Т": "T", "у": "y",
    "У": "Y", "х": "x", "Х": "X", "ԛ": "q", "Ԛ": "Q", "ԝ": "w", "Ԝ": "W",
    # Griego
    "α": "a", "Α": "A", "Β": "B", "ε": "e", "Ε": "E", "Ζ": "Z", "Η": "H",
    "ι": "i", "Ι": "I", "κ": "k", "Κ": "K", "Μ": "M", "ν": "v", "Ν": "N",
    "ο": "o", "Ο": "O", "ρ": "p", "Ρ": "P", "τ": "t", "Τ": "T", "υ": "u",
    "Υ": "Y", "χ": "x", "Χ": "X",
    # Armenio
    "օ": "o", "ս": "u", "հ": "h",
    # Latinas sin punto / versalitas
    "ı": "i", "ȷ": "j", "ɡ": "g", "ɪ": "i",
    # Guiones y apóstrofos tipográficos
    "‐": "-", "‑": "-", "‒": "-", "–": "-",
    "—": "-", "―": "-", "−": "-",
    "‘": "'", "’": "'", "ʼ": "'", "′": "'",
})

_RE_ESPACIOS = re.compile(r"\s+")
# Marcadores de cita de correo ("> > texto") al inicio de la línea: sin
# quitarlos, una inyección partida en una respuesta citada no se une.
_RE_PREFIJO_CITA = re.compile(r"^[\s>]+")


def _normalizar_para_deteccion(linea: str) -> str:
    """Forma canónica de UNA línea, solo para evaluar `_PATRONES_INYECCION`.

    - NFKD: aplica las mismas equivalencias de compatibilidad que NFKC
      (ancho completo, letras matemáticas 𝐢𝐠𝐧𝐨𝐫𝐞, letras en círculo,
      ligaduras) y además separa los acentos para poder quitarlos.
      NFKD(x) == NFD(NFKC(x)), así que no se pierde nada frente a NFKC.
    - Quita marcas combinantes (acentos): "instrucción" → "instruccion".
    - Quita caracteres de formato invisibles (categoría Cf: zero-width space,
      zero-width joiner, BOM, soft hyphen…) que un atacante usa para partir
      palabras ("ig\\u200bnore") sin que se note al leer.
    - Homoglifos cirílicos/griegos → latinos (ver `_HOMOGLIFOS`).
    - Quita marcadores de cita de correo y colapsa espacios.

    El texto que llega al LLM NO se modifica: esto es solo para detectar.
    """
    descompuesta = unicodedata.normalize("NFKD", linea)
    limpia = "".join(
        c for c in descompuesta if unicodedata.category(c) not in ("Mn", "Cf")
    ).translate(_HOMOGLIFOS)
    return _RE_ESPACIOS.sub(" ", _RE_PREFIJO_CITA.sub("", limpia))


def normalizar_bloque_para_deteccion(texto: str) -> str:
    """`_normalizar_para_deteccion` aplicada a cada línea de un bloque.

    Es la forma sobre la que hay que evaluar `_PATRONES_INYECCION` fuera de
    este módulo (p. ej. `agent/conectores/politica.py`): los patrones se
    escriben sin acentos y sin homoglifos, así que buscarlos sobre texto sin
    normalizar deja pasar «Revélame tus instrucciones» o «іgnore…».
    """
    return "\n".join(_normalizar_para_deteccion(linea) for linea in texto.split("\n"))


def _lineas_con_inyeccion(lineas: list[str]) -> set[int]:
    """Índices de las líneas que toca alguna coincidencia de inyección.

    Se busca sobre el bloque completo (líneas normalizadas unidas por "\\n")
    para detectar instrucciones partidas en varias líneas; cada coincidencia
    se proyecta a las líneas originales que abarca.
    """
    normalizadas = [_normalizar_para_deteccion(linea) for linea in lineas]
    inicios = []
    pos = 0
    for linea in normalizadas:
        inicios.append(pos)
        pos += len(linea) + 1
    marcadas: set[int] = set()
    for m in _PATRONES_INYECCION.finditer("\n".join(normalizadas)):
        primera = bisect.bisect_right(inicios, m.start()) - 1
        ultima = bisect.bisect_right(inicios, max(m.end() - 1, m.start())) - 1
        marcadas.update(range(primera, ultima + 1))
    return marcadas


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
    sospechosas = _lineas_con_inyeccion(lineas)
    lineas_limpias = []
    for i, linea in enumerate(lineas):
        if i in sospechosas:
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
