"""Memoria en capas: organización, proyecto y agente (F28).

Qué decide: qué recuerdos ve un agente en un contexto, cuál gana cuando dos
capas dicen cosas distintas, si un recuerdo nuevo se puede guardar y qué hay
que borrar cuando el usuario pide olvidar. No persiste, no llama a modelos y no
está cableada a `main.py`, `brain.py` ni `memory.py`. La tabla, la pantalla
Memoria de la app y la inyección al prompt van en PRs aparte.

Reglas:

- **Aislamiento.** Todo recuerdo pertenece a una organización. Uno de otra
  organización, proyecto o agente nunca es visible.
- **Gana lo específico.** Con la misma `clave`: agente > proyecto >
  organización.
- **Solo lo que escribe el usuario se guarda directo.** Lo inferido por Dona o
  leído de una fuente externa pide aprobación: un recuerdo se reutiliza en
  muchos turnos y uno envenenado dura más que un mensaje.
- **Sin datos sensibles.** Credenciales, pagos y salud personal se bloquean,
  venga de quien venga. Es una lista negra: lo que no reconoce, pasa.
- **Olvidar siempre funciona**, también con el flag apagado y sobre recuerdos
  vencidos o inválidos.
- Un recuerdo no es una autorización: no concede permisos ni sube el nivel
  L1–L4 (F1).

La subsección de intenciones mencionadas una sola vez es otro módulo.

Flag `DONA_MEMORIA_CAPAS_ENABLED`, apagado por defecto y leído en cada llamada.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from agent.sanitize import _PATRONES_INYECCION

_ENV_FLAG = "DONA_MEMORIA_CAPAS_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

CAPA_ORGANIZACION = "organizacion"
CAPA_PROYECTO = "proyecto"
CAPA_AGENTE = "agente"
# Más alto = más específico = gana.
_PRIORIDAD = {CAPA_ORGANIZACION: 0, CAPA_PROYECTO: 1, CAPA_AGENTE: 2}
CAPAS = frozenset(_PRIORIDAD)

ORIGEN_USUARIO = "usuario"
ORIGEN_INFERIDO = "inferido"
ORIGEN_EXTERNO = "externo"
ORIGENES = frozenset({ORIGEN_USUARIO, ORIGEN_INFERIDO, ORIGEN_EXTERNO})

LARGO_MAXIMO_ID = 64
LARGO_MAXIMO_CLAVE = 60
LARGO_MAXIMO_TEXTO = 500
MAX_RECUERDOS_POR_AMBITO = 200

ACCION_GUARDAR = "guardar"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_BLOQUEAR = "bloquear"

RAZON_FLAG_APAGADO = "flag_apagado"
RAZON_INVALIDO = "recuerdo_invalido"
RAZON_SENSIBLE = "dato_sensible"
RAZON_INYECCION = "posible_inyeccion"
RAZON_AMBITO_LLENO = "ambito_lleno"
RAZON_ORIGEN_NO_USUARIO = "origen_no_usuario"
RAZON_USUARIO = "escrito_por_usuario"

# Con `fullmatch`: `match` + `$` dejaría pasar un salto de línea final.
_ID_VALIDO = re.compile(r"[A-Za-z0-9_-]+")
_CLAVE_VALIDA = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")

# ── Datos sensibles (sobre texto en minúsculas, sin acentos y con los
#    espacios colapsados; ver `_aplanar`) ──────────────────────────────────
_ASIGNA = r"[\"'`*]*\s*(?:[:=]|\b(?:es|is)\b)\s*"
# Hasta cuatro palabras de la misma frase: un punto final o un salto de línea cortan.
_EN_MEDIO = r"(?: [\w@-]+(?:\.[\w@-]+)*){1,4}?"
_CREDENCIALES = re.compile(
    # `(?<![a-z0-9])` y no `\b`: así entra también DB_PASSWORD o access_token.
    r"(?<![a-z0-9])(?:contrasena|password|passwd|clave de acceso|api[ _-]?key|token|pin|otp"
    r"|client[ _-]?secret|secret[ _-]?(?:access[ _-]?)?key)" + _ASIGNA + r"\S"
    # Con palabras en medio: «contraseña del wifi es…», clave `contrasena_wifi`.
    r"|(?<![a-z0-9])(?:contrasena|password|passwd|clave de acceso|api[ _-]?key)"
    + _EN_MEDIO
    + _ASIGNA
    + r"\S"
    # «token» y «pin» son ambiguos: ahí el valor debe parecer un código.
    r"|(?<![a-z0-9])(?:token|pin|otp)" + _EN_MEDIO + _ASIGNA + r"(?=\S*\d)\S{4,}"
    r"|\bsk-[a-z0-9_-]{16,}"
    r"|\b(?:sk|rk|whsec)_[a-z0-9_]{16,}"
    r"|\ba[ks]ia[0-9a-z]{16}\b"
    r"|\bgh[pousr]_[a-z0-9]{30,}"
    r"|\bgithub_pat_[a-z0-9_]{20,}"
    r"|\bxox[abprs]-[a-z0-9-]{10,}"
    r"|\baiza[0-9a-z_-]{35}"
    r"|\bbearer\s+[a-z0-9._~+/-]{20,}"
    r"|-----begin [a-z ]*private key-----"
)
_PAGO = re.compile(
    # 13 dígitos o más, juntos o con espacio/guion: tarjeta, cuenta o CLABE.
    r"(?<!\d)\d(?:[ -]?\d){12,}"
    r"|(?<!\d)\d{4}(?:\.\d{4}){3}(?!\d)"
    r"|(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])"  # SSN
    r"|\b(?:cvv|cvc)2?\b(?: [a-z]+){0,4}\W*(?:es )?\d{3,4}\b"
)
# Teléfono de EEUU (3-3-4). Se aparta antes de buscar pagos: dos seguidos suman
# 20 dígitos y parecerían una tarjeta. Solo si la serie entera son teléfonos: en
# «123 456 7890 12345» sobran dígitos y se trata como cuenta.
_UN_TELEFONO = r"(?:\+?1[ -])?\d{3}[ -]\d{3}[ -]\d{4}"
_TELEFONO = re.compile(rf"(?<!\d)(?<!\d[ -]){_UN_TELEFONO}(?:[ -]{_UN_TELEFONO})*(?![ -]?\d)")
# Solo estados de salud de una persona. Palabras sueltas como «clínica»,
# «dentista» o «diagnóstico» son de lo más normal en la memoria de un negocio.
_SALUD = re.compile(
    r"\b(?:padec\w+|sufr\w+ de|diagnosticaron|diagnosticad[oa]s?|embarazada"
    r"|vih|alergic[oa]s? a|en tratamiento (?:por|de|contra)"
    r"|(?:tengo|tiene) (?:cancer|diabetes|depresion|ansiedad|epilepsia|asma))\b"
)
_SENSIBLES = {"credencial": _CREDENCIALES, "pago": _PAGO, "salud": _SALUD}


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Contexto:
    """Quién pregunta. Sin proyecto o agente, esas capas no se ven."""

    organizacion_id: str
    proyecto_id: str | None = None
    agente_id: str | None = None


@dataclass(frozen=True)
class Recuerdo:
    """Un dato recordado. `ambito_id` es el id del proyecto o del agente según
    la capa; en la capa de organización es el propio `organizacion_id`."""

    id: str
    organizacion_id: str
    capa: str
    ambito_id: str
    clave: str  # tema en snake_case: «tono», «horario_atencion»
    texto: str
    origen: str
    actualizado_en: datetime
    vence_en: datetime | None = None


@dataclass(frozen=True)
class DecisionGuardar:
    accion: str
    razon: str
    detalles: tuple[str, ...] = ()
    # Recuerdo con la misma capa, ámbito y clave que este sustituye.
    reemplaza_id: str | None = None


def memoria_capas_habilitada() -> bool:
    """Interruptor maestro. Apagado (default) → no se guarda ni se usa nada."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Validación ────────────────────────────────────────────────────────────


def _id_ok(valor: object) -> bool:
    return (
        isinstance(valor, str)
        and len(valor) <= LARGO_MAXIMO_ID
        and _ID_VALIDO.fullmatch(valor) is not None
    )


def _fecha_ok(valor: object) -> bool:
    return isinstance(valor, datetime) and valor.utcoffset() is not None


def _exigir_fecha(ahora: object) -> None:
    if not _fecha_ok(ahora):
        raise ValueError("`ahora` debe ser un datetime con zona horaria")


def validar_recuerdo(recuerdo: Recuerdo) -> tuple[str, ...]:
    """Códigos de error; vacío si es válido. Nunca lanza por datos malos."""
    if not isinstance(recuerdo, Recuerdo):
        return ("tipo_invalido",)
    errores: list[str] = []
    if not _id_ok(recuerdo.id):
        errores.append("id_invalido")
    if not _id_ok(recuerdo.organizacion_id):
        errores.append("organizacion_invalida")
    if not isinstance(recuerdo.capa, str) or recuerdo.capa not in CAPAS:
        errores.append("capa_invalida")
    if not _id_ok(recuerdo.ambito_id) or (
        recuerdo.capa == CAPA_ORGANIZACION and recuerdo.ambito_id != recuerdo.organizacion_id
    ):
        errores.append("ambito_invalido")
    if (
        not isinstance(recuerdo.clave, str)
        or len(recuerdo.clave) > LARGO_MAXIMO_CLAVE
        or not _CLAVE_VALIDA.fullmatch(recuerdo.clave)
    ):
        errores.append("clave_invalida")
    if (
        not isinstance(recuerdo.texto, str)
        or not recuerdo.texto.strip()
        or len(recuerdo.texto) > LARGO_MAXIMO_TEXTO
    ):
        errores.append("texto_invalido")
    if not isinstance(recuerdo.origen, str) or recuerdo.origen not in ORIGENES:
        errores.append("origen_invalido")
    if not _fecha_ok(recuerdo.actualizado_en):
        errores.append("fecha_invalida")
    if recuerdo.vence_en is not None and not _fecha_ok(recuerdo.vence_en):
        errores.append("vencimiento_invalido")
    return tuple(errores)


# Caracteres «tag» de Unicode: no se ven en pantalla, pero un modelo los lee.
_TEXTO_OCULTO = re.compile("[\U000e0000-\U000e007f]")


def _sin_invisibles(texto: str) -> str:
    """NFKC y sin caracteres que no se ven y partirían un patrón: los de formato
    (ancho cero) y las marcas sin acento (selectores de variación)."""
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", texto)
        if unicodedata.category(c) != "Cf"
        and not (unicodedata.category(c) == "Mn" and unicodedata.combining(c) == 0)
    )


def _aplanar(texto: str) -> str:
    """Minúsculas, sin acentos y sin espacios repetidos. Conserva los saltos de
    línea: dos números en líneas distintas no son uno solo."""
    plano = "".join(
        c
        for c in unicodedata.normalize("NFKD", _sin_invisibles(texto).lower())
        if not unicodedata.combining(c)
    )
    return "\n".join(" ".join(linea.split()) for linea in plano.splitlines())


def revisar_sensibles(texto: str) -> tuple[str, ...]:
    """Tipos de dato sensible hallados: `credencial`, `pago`, `salud`."""
    plano = _aplanar(texto)
    seguido = " ".join(plano.split())
    fuentes = {"credencial": plano, "pago": _TELEFONO.sub("(tel)", plano)}
    return tuple(
        sorted(t for t, patron in _SENSIBLES.items() if patron.search(fuentes.get(t, seguido)))
    )


# ── Lectura ───────────────────────────────────────────────────────────────


def _alcanza(recuerdo: Recuerdo, contexto: Contexto) -> bool:
    if recuerdo.organizacion_id != contexto.organizacion_id:
        return False
    # Pares y no un dict: `seleccionar_olvido` recibe recuerdos sin validar y una
    # capa no hasheable lanzaría, dejando al usuario sin poder olvidar nada.
    alcance = (
        (CAPA_ORGANIZACION, contexto.organizacion_id),
        (CAPA_PROYECTO, contexto.proyecto_id),
        (CAPA_AGENTE, contexto.agente_id),
    )
    return any(
        recuerdo.capa == capa and esperado is not None and recuerdo.ambito_id == esperado
        for capa, esperado in alcance
    )


def resolver(
    recuerdos: Iterable[Recuerdo],
    contexto: Contexto,
    *,
    ahora: datetime,
    flag: bool | None = None,
) -> tuple[Recuerdo, ...]:
    """Recuerdos que aplican en `contexto`: uno por clave, ordenados por clave.

    Gana la capa más específica; dentro de la misma capa, el más reciente. Los
    vencidos, inválidos o ajenos se ignoran. Un recuerdo específico vencido
    deja de tapar al general.
    """
    _exigir_fecha(ahora)
    if not (memoria_capas_habilitada() if flag is None else flag is True):
        return ()
    ganadores: dict[str, Recuerdo] = {}
    for recuerdo in recuerdos:
        if validar_recuerdo(recuerdo) or not _alcanza(recuerdo, contexto):
            continue
        if recuerdo.vence_en is not None and recuerdo.vence_en <= ahora:
            continue
        actual = ganadores.get(recuerdo.clave)
        if actual is None or _orden(recuerdo) > _orden(actual):
            ganadores[recuerdo.clave] = recuerdo
    return tuple(ganadores[clave] for clave in sorted(ganadores))


def _orden(recuerdo: Recuerdo) -> tuple[int, datetime, str]:
    # El id desempata para que el resultado no dependa del orden de entrada.
    return (_PRIORIDAD[recuerdo.capa], recuerdo.actualizado_en, recuerdo.id)


# ── Escritura ─────────────────────────────────────────────────────────────


def decidir_guardar(
    recuerdo: Recuerdo,
    existentes: Iterable[Recuerdo] = (),
    *,
    flag: bool | None = None,
) -> DecisionGuardar:
    """Decide guardar / pedir aprobación / bloquear. Sirve para crear y editar.

    `origen` debe ponerlo el backend según de dónde salió el texto, nunca el
    modelo: es lo que separa guardar directo de pedir aprobación.
    """
    if not (memoria_capas_habilitada() if flag is None else flag is True):
        return DecisionGuardar(ACCION_BLOQUEAR, RAZON_FLAG_APAGADO)
    errores = validar_recuerdo(recuerdo)
    if errores:
        return DecisionGuardar(ACCION_BLOQUEAR, RAZON_INVALIDO, errores)
    # La clave también acaba en pantalla y en el prompt.
    completo = f"{recuerdo.clave.replace('_', ' ')}: {recuerdo.texto}"
    sensibles = revisar_sensibles(completo)
    if sensibles:
        return DecisionGuardar(ACCION_BLOQUEAR, RAZON_SENSIBLE, sensibles)
    # Los espacios se colapsan para que un salto de línea no parta el patrón.
    if _TEXTO_OCULTO.search(completo) or _PATRONES_INYECCION.search(
        " ".join(_sin_invisibles(completo).split())
    ):
        return DecisionGuardar(ACCION_BLOQUEAR, RAZON_INYECCION)

    mismo_ambito = [
        e
        for e in existentes
        if (e.organizacion_id, e.capa, e.ambito_id)
        == (recuerdo.organizacion_id, recuerdo.capa, recuerdo.ambito_id)
    ]
    # Si hubiera duplicados se sustituye el vigente, igual que en `resolver`.
    misma_clave = [e for e in mismo_ambito if e.clave == recuerdo.clave]
    validos = [e for e in misma_clave if not validar_recuerdo(e)]
    reemplazado = max(validos, key=_orden) if validos else next(iter(misma_clave), None)
    reemplaza_id = reemplazado.id if reemplazado else None
    if reemplaza_id is None and len(mismo_ambito) >= MAX_RECUERDOS_POR_AMBITO:
        return DecisionGuardar(ACCION_BLOQUEAR, RAZON_AMBITO_LLENO)
    if recuerdo.origen != ORIGEN_USUARIO:
        return DecisionGuardar(
            ACCION_PEDIR_APROBACION, RAZON_ORIGEN_NO_USUARIO, reemplaza_id=reemplaza_id
        )
    return DecisionGuardar(ACCION_GUARDAR, RAZON_USUARIO, reemplaza_id=reemplaza_id)


def editar(recuerdo: Recuerdo, texto: str, *, ahora: datetime) -> Recuerdo:
    """Copia con el texto que escribió el usuario. No cambia capa ni ámbito.

    El resultado pasa por `decidir_guardar` antes de persistirse.
    """
    _exigir_fecha(ahora)
    return replace(recuerdo, texto=texto, origen=ORIGEN_USUARIO, actualizado_en=ahora)


# ── Olvido ────────────────────────────────────────────────────────────────


def seleccionar_olvido(
    recuerdos: Iterable[Recuerdo],
    contexto: Contexto,
    *,
    clave: str | None = None,
    capa: str | None = None,
) -> tuple[str, ...]:
    """Ids que hay que borrar, dentro del alcance de `contexto`.

    - Sin `capa` se borra en todas las capas que alcanza el contexto. Si solo
      se borrara la que gana, el dato «olvidado» reaparecería desde la capa
      general.
    - Sin `clave` ni `capa` se borra todo lo que alcanza el contexto.
    - No mira el flag, el vencimiento ni la validez: olvidar nunca se bloquea.
    """
    if capa is not None and capa not in CAPAS:
        raise ValueError(f"capa desconocida: {capa!r}")
    return tuple(
        r.id
        for r in recuerdos
        if _alcanza(r, contexto)
        and (clave is None or r.clave == clave)
        and (capa is None or r.capa == capa)
    )
