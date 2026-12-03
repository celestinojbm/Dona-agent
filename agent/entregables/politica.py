"""Política de entregables compartibles (F27).

Qué decide: si un entregable (página, documento, presentación u hoja) y su
forma de compartirlo son válidos y, si lo son, si se puede compartir ya, si
hace falta aprobación humana o si se bloquea (y por qué). No genera enlaces,
no firma tokens, no persiste, no publica, no envía correos y no está cableada a
`storage.py`, `google_drive.py`, `main.py` ni `brain.py`. El cableado (tabla de
entregables, enlaces firmados, página pública, tools) queda para PRs aparte.

Cuando se cablee, las tools deben seguir el patrón de 2 pasos de CLAUDE.md
§3.1: `preparar_compartir_entregable` (devuelve `describir_compartido` y la
huella), `confirmar_compartir_entregable` (solo si `aprobacion_vigente`) y
`cancelar_compartir_entregable`.

Reglas de F27:

- Visibilidades, de menor a mayor alcance: `privado` (solo el dueño),
  `destinatarios` (correos concretos) y `enlace` (cualquiera con el enlace).
- Compartir fuera del dueño **nunca** se autoautoriza: es un envío a terceros
  y, como en F1 (`TIPOS_SIEMPRE_HUMANOS`), pide aprobación humana sea cual sea
  el nivel L1–L4. Esta política no consulta niveles de autonomía.
- Un enlace abierto es solo lectura: nadie sin identificar puede comentar.
- Todo lo que sale del dueño vence: por defecto a los
  `VENCIMIENTO_DEFECTO_DIAS` días y como máximo a los
  `VENCIMIENTO_MAXIMO_DIAS`. No hay "sin vencimiento".
- Antes de compartir se revisa el contenido: con tarjetas, SSN, secretos de
  API, claves privadas o contraseñas, se bloquea. Hay que editarlo primero.
- La aprobación se liga a la huella (sha256) del contenido y de la forma de
  compartir. Si cambia cualquiera de las dos, la aprobación deja de valer.
- Ampliar el alcance pide una aprobación nueva. Reducirlo (revocar, quitar
  destinatarios, pasar de comentar a ver) es inmediato y nunca se bloquea,
  ni con el flag apagado.
- Validación fail-closed: un campo que no cuadra con la visibilidad invalida
  el compartido entero.

Flag `DONA_ENTREGABLES_COMPARTIBLES_ENABLED` (apagado por defecto). Apagado,
no se comparte nada (no existe hoy una forma de compartir que preservar). Se
lee en cada llamada, sin cachear, para que `monkeypatch.setenv` funcione en
los tests.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

_ENV_FLAG = "DONA_ENTREGABLES_COMPARTIBLES_ENABLED"
# Igual que el resto de flags DONA_*: `1`/`true`/`yes`/`on`, sin distinguir
# mayúsculas (tras strip). Ausente, vacío u otro valor → apagado.
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

TIPOS_ENTREGABLE = frozenset({"pagina", "documento", "presentacion", "hoja"})

VISIBILIDAD_PRIVADO = "privado"
VISIBILIDAD_DESTINATARIOS = "destinatarios"
VISIBILIDAD_ENLACE = "enlace"
# Rango de alcance: más alto = más gente puede verlo.
_ALCANCE = {VISIBILIDAD_PRIVADO: 0, VISIBILIDAD_DESTINATARIOS: 1, VISIBILIDAD_ENLACE: 2}
VISIBILIDADES = frozenset(_ALCANCE)

PERMISO_VER = "ver"
PERMISO_COMENTAR = "comentar"
_ALCANCE_PERMISO = {PERMISO_VER: 0, PERMISO_COMENTAR: 1}
PERMISOS = frozenset(_ALCANCE_PERMISO)

MAX_DESTINATARIOS = 20
VENCIMIENTO_DEFECTO_DIAS = 7
VENCIMIENTO_MAXIMO_DIAS = 30
LARGO_MAXIMO_ID = 64
LARGO_MAXIMO_TITULO = 120
LARGO_MAXIMO_CONTENIDO = 200_000

# Acciones de `DecisionCompartir.accion`.
ACCION_PERMITIR = "permitir"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_BLOQUEAR = "bloquear"

# Razones estables (códigos, no frases).
RAZON_FLAG_APAGADO = "flag_apagado"
RAZON_ENTREGABLE_INVALIDO = "entregable_invalido"
RAZON_COMPARTIDO_INVALIDO = "compartido_invalido"
RAZON_SOLO_DUENO = "solo_dueno"
RAZON_CONTENIDO_SENSIBLE = "contenido_sensible"
RAZON_SIEMPRE_HUMANO = "compartir_siempre_humano"
RAZON_REDUCE_ALCANCE = "reduce_alcance"
RAZON_CAMBIO_REQUIERE_APROBACION = "cambio_requiere_aprobacion"

# Se usan con `fullmatch`: con `match` + `$`, un salto de línea final
# («abc\n») pasaba la validación.
_ID_VALIDO = re.compile(r"[A-Za-z0-9_-]+")
# Validación de forma, no de entregabilidad: un correo raro pero bien formado
# pasa; lo que no tenga `usuario@dominio.tld` se rechaza.
_CORREO_VALIDO = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}")

# ── Detección de contenido sensible ───────────────────────────────────────
# Patrones de alto riesgo y baja ambigüedad. Teléfonos y correos NO cuentan:
# una página de negocio los publica a propósito. Salud y datos de pago que no
# sean tarjetas no se detectan aquí (no hay patrón fiable); queda en manos de
# la revisión humana que exige compartir.
_CANDIDATO_TARJETA = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")
# Racha de grupos de dígitos separados por espacio o guion. Sirve para hallar
# una tarjeta pegada a otros números («4111 1111 1111 1111 123» con el CVV, o
# con el vencimiento), que `_CANDIDATO_TARJETA` toma entera y no pasa Luhn.
_RACHA_DIGITOS = re.compile(r"\d+(?:[ -]\d+)*")
_SSN = re.compile(r"(?<![\d-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])")
_SECRETOS = re.compile(
    r"\bsk-[A-Za-z0-9_-]{20,}"  # Anthropic (sk-ant-…), OpenAI (sk-…)
    r"|\b(?:sk|rk|whsec)_(?:live_|test_)?[A-Za-z0-9]{16,}"  # Stripe secretas y de webhook
    r"|\bAKIA[0-9A-Z]{16}\b"  # AWS access key
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"  # GitHub
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"  # Slack
    r"|\bAIza[0-9A-Za-z_-]{35}"  # Google API key
    r"|\bBearer\s+[A-Za-z0-9._~+/-]{20,}=*",
)
_CLAVE_PRIVADA = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")
# "clave" sola no cuenta («la clave del éxito: …»); "clave de acceso" sí.
_CONTRASENA = re.compile(
    r"\b(?:contraseña|contrasena|password|passwd|clave de acceso|pin)\s*[:=]\s*\S+",
    re.IGNORECASE,
)
# Prefijos de red de tarjeta (Visa 4, Mastercard 2/5, Amex 3, Discover 6): un
# número de pedido que casualmente pase Luhn pero empiece por 1, 7, 8, 9 o 0
# se conserva.
_PREFIJOS_TARJETA = frozenset("23456")

HALLAZGO_TARJETA = "tarjeta"
HALLAZGO_SSN = "ssn"
HALLAZGO_SECRETO = "secreto"
HALLAZGO_CLAVE_PRIVADA = "clave_privada"
HALLAZGO_CONTRASENA = "contrasena"


def entregables_habilitados() -> bool:
    """Interruptor maestro. Apagado (default) → no se comparte nada."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Entregable:
    id: str
    tipo: str
    titulo: str
    contenido: str


@dataclass(frozen=True)
class Compartido:
    """Cómo se comparte un entregable.

    - `privado`: sin destinatarios y sin vencimiento.
    - `destinatarios`: 1–`MAX_DESTINATARIOS` correos; permiso `ver` o
      `comentar`.
    - `enlace`: sin destinatarios; solo `ver`.

    `vencimiento_dias=None` en `destinatarios`/`enlace` significa el valor por
    defecto (`VENCIMIENTO_DEFECTO_DIAS`), nunca "sin vencimiento".
    """

    visibilidad: str
    destinatarios: tuple[str, ...] = ()
    permiso: str = PERMISO_VER
    vencimiento_dias: int | None = None


@dataclass(frozen=True)
class DecisionCompartir:
    """Resultado de la política. `razon` es un código estable, no frase libre."""

    accion: str
    razon: str
    errores: tuple[str, ...] = ()
    hallazgos: tuple[str, ...] = ()
    huella: str | None = None


# ── Validación ────────────────────────────────────────────────────────────


def validar_entregable(entregable: Entregable) -> tuple[str, ...]:
    """Errores del entregable (tupla vacía = válido)."""
    errores: list[str] = []
    ident = entregable.id
    if (
        not isinstance(ident, str)
        or not ident
        or len(ident) > LARGO_MAXIMO_ID
        or not _ID_VALIDO.fullmatch(ident)
    ):
        errores.append("id_invalido")
    if not isinstance(entregable.tipo, str) or entregable.tipo not in TIPOS_ENTREGABLE:
        errores.append("tipo_invalido")
    titulo = entregable.titulo
    if not isinstance(titulo, str) or not titulo.strip():
        errores.append("titulo_vacio")
    elif len(titulo.strip()) > LARGO_MAXIMO_TITULO:
        errores.append("titulo_largo")
    elif "\n" in titulo or "\r" in titulo:
        errores.append("titulo_multilinea")
    contenido = entregable.contenido
    if not isinstance(contenido, str):
        errores.append("contenido_no_texto")
    elif len(contenido) > LARGO_MAXIMO_CONTENIDO:
        errores.append("contenido_largo")
    return tuple(errores)


def _normalizar_correo(correo: object) -> str | None:
    if not isinstance(correo, str):
        return None
    normalizado = correo.strip().lower()
    return normalizado if _CORREO_VALIDO.fullmatch(normalizado) else None


def validar_compartido(compartido: Compartido) -> tuple[str, ...]:
    """Errores de la forma de compartir (tupla vacía = válido). Fail-closed."""
    errores: list[str] = []
    visibilidad = compartido.visibilidad
    if not isinstance(visibilidad, str) or visibilidad not in VISIBILIDADES:
        return ("visibilidad_invalida",)

    destinatarios = compartido.destinatarios
    if not isinstance(destinatarios, tuple):
        errores.append("destinatarios_no_tupla")
        destinatarios = ()

    if not isinstance(compartido.permiso, str) or compartido.permiso not in PERMISOS:
        errores.append("permiso_invalido")

    vence = compartido.vencimiento_dias

    if visibilidad == VISIBILIDAD_PRIVADO:
        if destinatarios:
            errores.append("destinatarios_en_privado")
        if vence is not None:
            errores.append("vencimiento_en_privado")
        if compartido.permiso != PERMISO_VER and "permiso_invalido" not in errores:
            errores.append("permiso_en_privado")
        return tuple(errores)

    # destinatarios o enlace: siempre vence.
    if vence is not None and (
        isinstance(vence, bool)
        or not isinstance(vence, int)
        or not 1 <= vence <= VENCIMIENTO_MAXIMO_DIAS
    ):
        errores.append("vencimiento_invalido")

    if visibilidad == VISIBILIDAD_ENLACE:
        if destinatarios:
            errores.append("destinatarios_en_enlace")
        if compartido.permiso == PERMISO_COMENTAR:
            errores.append("enlace_solo_lectura")
        return tuple(errores)

    # VISIBILIDAD_DESTINATARIOS
    if not destinatarios:
        errores.append("sin_destinatarios")
    elif len(destinatarios) > MAX_DESTINATARIOS:
        errores.append("demasiados_destinatarios")
    vistos: set[str] = set()
    for correo in destinatarios:
        normalizado = _normalizar_correo(correo)
        if normalizado is None:
            if "destinatario_invalido" not in errores:
                errores.append("destinatario_invalido")
            continue
        if normalizado in vistos and "destinatario_duplicado" not in errores:
            errores.append("destinatario_duplicado")
        vistos.add(normalizado)
    return tuple(errores)


def normalizar_compartido(compartido: Compartido) -> Compartido:
    """Forma canónica: correos en minúsculas y ordenados, vencimiento por
    defecto explícito. Lanza `ValueError` si el compartido no es válido."""
    errores = validar_compartido(compartido)
    if errores:
        raise ValueError(f"compartido inválido: {', '.join(errores)}")
    if compartido.visibilidad == VISIBILIDAD_PRIVADO:
        return compartido
    destinatarios = tuple(sorted(_normalizar_correo(c) or "" for c in compartido.destinatarios))
    vence = (
        compartido.vencimiento_dias
        if compartido.vencimiento_dias is not None
        else VENCIMIENTO_DEFECTO_DIAS
    )
    return replace(compartido, destinatarios=destinatarios, vencimiento_dias=vence)


# ── Contenido sensible ────────────────────────────────────────────────────


def _pasa_luhn(digitos: str) -> bool:
    total = 0
    for i, caracter in enumerate(reversed(digitos)):
        n = int(caracter)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _parece_tarjeta(digitos: str) -> bool:
    return 13 <= len(digitos) <= 19 and digitos[0] in _PREFIJOS_TARJETA and _pasa_luhn(digitos)


def _hay_tarjeta(texto: str) -> bool:
    for candidato in _CANDIDATO_TARJETA.finditer(texto):
        if _parece_tarjeta(re.sub(r"[ -]", "", candidato.group())):
            return True
    # Tarjeta agrupada (4-4-4-4, 4-6-5…) seguida o precedida de otros números.
    # Solo ventanas que empiezan en un grupo de 4 y cuyos grupos tienen 3–6
    # dígitos: así una lista de precios («30 45 120 300») no dispara.
    for racha in _RACHA_DIGITOS.finditer(texto):
        grupos = re.split(r"[ -]", racha.group())
        if len(grupos) < 2:
            continue
        for inicio, primero in enumerate(grupos):
            if len(primero) != 4:
                continue
            digitos = ""
            # Como mucho 5 grupos (≥3 dígitos cada uno, ≤19 en total). Sin
            # tope, `grupos[inicio:]` copiaba la lista entera: O(n²).
            for grupo in grupos[inicio : inicio + 6]:
                if not 3 <= len(grupo) <= 6:
                    break
                digitos += grupo
                if len(digitos) > 19:
                    break
                if _parece_tarjeta(digitos):
                    return True
    return False


def revisar_contenido(texto: str) -> tuple[str, ...]:
    """Hallazgos de datos sensibles en `texto`, ordenados y sin repetir.

    No modifica el texto ni lo redacta: compartir algo con estos datos se
    bloquea y el usuario decide qué quitar.
    """
    if not isinstance(texto, str) or not texto:
        return ()
    hallazgos: set[str] = set()
    if _hay_tarjeta(texto):
        hallazgos.add(HALLAZGO_TARJETA)
    if _SSN.search(texto):
        hallazgos.add(HALLAZGO_SSN)
    if _SECRETOS.search(texto):
        hallazgos.add(HALLAZGO_SECRETO)
    if _CLAVE_PRIVADA.search(texto):
        hallazgos.add(HALLAZGO_CLAVE_PRIVADA)
    if _CONTRASENA.search(texto):
        hallazgos.add(HALLAZGO_CONTRASENA)
    return tuple(sorted(hallazgos))


# ── Huella de la aprobación ───────────────────────────────────────────────


def huella_compartido(entregable: Entregable, compartido: Compartido) -> str:
    """sha256 del entregable y del compartido canónico. Cambiar el contenido,
    el título, un destinatario, el permiso o el vencimiento cambia la huella.
    Lanza `ValueError` si cualquiera de los dos es inválido."""
    errores = validar_entregable(entregable)
    if errores:
        raise ValueError(f"entregable inválido: {', '.join(errores)}")
    canonico = normalizar_compartido(compartido)
    carga = {
        "entregable": {
            "id": entregable.id,
            "tipo": entregable.tipo,
            "titulo": entregable.titulo.strip(),
            "contenido": entregable.contenido,
        },
        "compartido": {
            "visibilidad": canonico.visibilidad,
            "destinatarios": list(canonico.destinatarios),
            "permiso": canonico.permiso,
            "vencimiento_dias": canonico.vencimiento_dias,
        },
    }
    serializado = json.dumps(carga, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def aprobacion_vigente(
    huella_aprobada: str, entregable: Entregable, compartido: Compartido
) -> bool:
    """True solo si lo que se va a compartir es exactamente lo aprobado.
    Cualquier invalidez → False (fail-closed)."""
    if not isinstance(huella_aprobada, str) or not huella_aprobada:
        return False
    try:
        actual = huella_compartido(entregable, compartido)
    except ValueError:
        return False
    return hmac.compare_digest(huella_aprobada, actual)


# ── Decisiones ────────────────────────────────────────────────────────────


def decidir_compartir(
    entregable: Entregable, compartido: Compartido, *, flag: bool | None = None
) -> DecisionCompartir:
    """Decide si se comparte ya, si pide aprobación o si se bloquea.

    Orden: flag → entregable válido → compartido válido → privado (permitir)
    → contenido sensible (bloquear) → aprobación humana con huella.
    `flag=None` lee el entorno; `True`/`False` lo fuerza (tests y llamadores).
    """
    activo = entregables_habilitados() if flag is None else bool(flag)
    if not activo:
        return DecisionCompartir(ACCION_BLOQUEAR, RAZON_FLAG_APAGADO)

    errores = validar_entregable(entregable)
    if errores:
        return DecisionCompartir(ACCION_BLOQUEAR, RAZON_ENTREGABLE_INVALIDO, errores=errores)
    errores = validar_compartido(compartido)
    if errores:
        return DecisionCompartir(ACCION_BLOQUEAR, RAZON_COMPARTIDO_INVALIDO, errores=errores)

    if compartido.visibilidad == VISIBILIDAD_PRIVADO:
        return DecisionCompartir(ACCION_PERMITIR, RAZON_SOLO_DUENO)

    hallazgos = tuple(
        sorted(
            set(revisar_contenido(entregable.titulo)) | set(revisar_contenido(entregable.contenido))
        )
    )
    if hallazgos:
        return DecisionCompartir(ACCION_BLOQUEAR, RAZON_CONTENIDO_SENSIBLE, hallazgos=hallazgos)

    return DecisionCompartir(
        ACCION_PEDIR_APROBACION,
        RAZON_SIEMPRE_HUMANO,
        huella=huella_compartido(entregable, compartido),
    )


def reduce_alcance(actual: Compartido, nuevo: Compartido) -> bool:
    """True si `nuevo` deja ver el entregable a un subconjunto de quienes ya
    lo veían, con el mismo permiso o menos y el mismo vencimiento.

    Cambiar el vencimiento (alargarlo o acortarlo) no cuenta como reducción:
    los días se cuentan desde la aprobación, así que el mismo número en otro
    momento puede alargar la exposición. Ante la duda, pide aprobación.
    """
    if validar_compartido(nuevo):
        return False
    # Revocar siempre reduce, aunque `actual` sea inválido (p. ej. guardado con
    # límites anteriores): si no, con el flag apagado no se podría revocar.
    if nuevo.visibilidad == VISIBILIDAD_PRIVADO:
        return True
    if validar_compartido(actual):
        return False
    # Cambiar de visibilidad sin revocar nunca reduce. `enlace` → `destinatarios`
    # parece menos alcance, pero da acceso identificado (y una invitación) a
    # correos que nadie aprobó: sería una vía para mandar el entregable a
    # terceros sin aprobación humana.
    if nuevo.visibilidad != actual.visibilidad:
        return False
    a, n = normalizar_compartido(actual), normalizar_compartido(nuevo)
    if a.vencimiento_dias != n.vencimiento_dias:
        return False
    if _ALCANCE_PERMISO[n.permiso] > _ALCANCE_PERMISO[a.permiso]:
        return False
    if a.visibilidad == VISIBILIDAD_DESTINATARIOS and not set(n.destinatarios) <= set(
        a.destinatarios
    ):
        return False
    # Sin cambios no es reducción: re-aprobar lo mismo podría recalcular la
    # fecha de vencimiento y alargar la exposición.
    return n != a


def decidir_cambio(
    entregable: Entregable,
    actual: Compartido,
    nuevo: Compartido,
    *,
    flag: bool | None = None,
) -> DecisionCompartir:
    """Cambio de la forma de compartir de un entregable ya compartido.

    Reducir el alcance es inmediato y no depende del flag: revocar nunca se
    bloquea. Cualquier otro cambio (ampliar, alargar o acortar el
    vencimiento, mismo alcance con otra gente) pasa por `decidir_compartir`
    y, si no se bloquea, pide una aprobación nueva.
    """
    if reduce_alcance(actual, nuevo):
        return DecisionCompartir(ACCION_PERMITIR, RAZON_REDUCE_ALCANCE)
    decision = decidir_compartir(entregable, nuevo, flag=flag)
    if decision.accion == ACCION_PEDIR_APROBACION:
        return replace(decision, razon=RAZON_CAMBIO_REQUIERE_APROBACION)
    return decision


# ── Vencimiento ───────────────────────────────────────────────────────────


def calcular_vencimiento(aprobado_en: datetime, compartido: Compartido) -> datetime | None:
    """Fecha de vencimiento del acceso externo. `None` solo para `privado`.
    `aprobado_en` debe llevar zona horaria (naive → `ValueError`)."""
    if aprobado_en.tzinfo is None or aprobado_en.utcoffset() is None:
        raise ValueError("aprobado_en debe llevar zona horaria")
    canonico = normalizar_compartido(compartido)
    if canonico.visibilidad == VISIBILIDAD_PRIVADO:
        return None
    return aprobado_en + timedelta(days=canonico.vencimiento_dias or VENCIMIENTO_DEFECTO_DIAS)


def acceso_externo_vigente(
    ahora: datetime, vence_en: datetime | None, *, revocado: bool = False
) -> bool:
    """¿Puede un tercero abrir el entregable ahora? Revocado o sin fecha de
    vencimiento → no (fail-closed). Fechas naive → `ValueError`."""
    if revocado or vence_en is None:
        return False
    for valor in (ahora, vence_en):
        if valor.tzinfo is None or valor.utcoffset() is None:
            raise ValueError("las fechas deben llevar zona horaria")
    return ahora < vence_en


# ── Texto para la app ─────────────────────────────────────────────────────


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def describir_compartido(compartido: Compartido) -> str:
    """Resumen corto en español para el preview de la app (preparar_X).
    Lanza `ValueError` si el compartido no es válido."""
    canonico = normalizar_compartido(compartido)
    if canonico.visibilidad == VISIBILIDAD_PRIVADO:
        return "Solo tú lo ves."
    vence = (
        f"Vence en {_plural(canonico.vencimiento_dias or VENCIMIENTO_DEFECTO_DIAS, 'día', 'días')}."
    )
    if canonico.visibilidad == VISIBILIDAD_ENLACE:
        return f"Cualquiera con el enlace puede verlo, sin comentar. {vence}"
    n = len(canonico.destinatarios)
    verbo, puede = ("ve", "puede") if n == 1 else ("ven", "pueden")
    permiso = f"{puede} comentar" if canonico.permiso == PERMISO_COMENTAR else "solo lectura"
    return f"Lo {verbo} {_plural(n, 'persona', 'personas')}, {permiso}. {vence}"
