"""Política del registro de auditoría y replay exportable (F34).

Parte de las filas de `audit_log_automatizacion` que ya existen. No las
consulta: quien la cablee lee la base de datos y le pasa los eventos y las
acciones del dueño. Tampoco escribe, envía ni comparte nada.

Reglas de F34:

- **Solo el dueño** exporta o repasa su historial. Dárselo a otra persona es
  compartir un entregable (F27) y sigue su propia aprobación.
- **La atribución sale de la acción, no del teléfono.** La tabla guarda el
  teléfono truncado (`13****0199`) y dos cuentas distintas pueden coincidir. Un
  evento solo entra si su `accion_id` está en las acciones del dueño, que el
  llamador obtiene por el teléfono completo. Los que no se pueden atribuir se
  excluyen y se cuentan en el documento: nunca faltan en silencio.
- **Lista blanca del detalle.** `sanitizar_payload` (audit.py) quita claves
  prohibidas; aquí es al revés: solo salen claves conocidas con forma de código,
  entero acotado o booleano. El texto libre (`error`, `razon` con un mensaje) no
  sale, y cada evento dice cuántos campos se omitieron.
- **Sin recortes silenciosos.** Más de `MAX_EVENTOS` es un error que pide
  acotar el rango, no un documento a medias.
- **Encadenado sha256.** Cada evento sella al anterior y el primero sella la
  cabecera: editar, quitar o reordenar algo se nota. No es una firma: quien
  reescriba el documento entero puede recalcular la cadena. Para detectarlo hay
  que comparar `huella_final` con una copia guardada aparte (`huella_esperada`).
- **El replay es solo lectura.** Describe lo que pasó; no reejecuta nada.

Flag `DONA_AUDITORIA_EXPORTABLE_ENABLED` (apagado por defecto). Se lee en cada
llamada. No afecta a `/privacy/export` (CCPA), que es otro camino.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from agent.automation.audit import _short_telefono
from agent.logging_config import redactar_pii

_ENV_FLAG = "DONA_AUDITORIA_EXPORTABLE_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

FORMATO_DOCUMENTO = "dona-auditoria"
VERSION_DOCUMENTO = 1

MAX_DIAS_RANGO = 366
MAX_EVENTOS = 5000
# 9 dígitos como máximo: un teléfono (10 o más) no cabe en un campo entero.
_MAX_ENTERO = 999_999_999

ACCION_PERMITIR = "permitir"
ACCION_BLOQUEAR = "bloquear"

# Motivos de exclusión de un evento.
EXCLUIDO_SIN_ACCION = "sin_accion"
EXCLUIDO_ACCION_AJENA = "accion_ajena"
EXCLUIDO_TELEFONO_DISTINTO = "telefono_distinto"

RIESGOS = frozenset({"", "low", "medium", "high", "critical"})

# Detalle exportable. Una clave nueva en audit.py no sale hasta añadirla aquí.
_CLAVES_CODIGO = frozenset(
    {
        "claim_state",
        "error",
        "error_code",
        "error_tipo",
        "estado",
        "estado_actual",
        "estado_final",
        "estado_resultante",
        "fase",
        "modo",
        "motivo",
        "playbook_id",
        "provider",
        "razon",
        "reason_code",
        "resultado",
        "scope",
        "tipo_accion",
    }
)
_CLAVES_ENTERO = frozenset(
    {
        "costo_creditos_estimado",
        "creditos",
        "creditos_descontados",
        "creditos_reembolsados",
        "creditos_requeridos",
        "mision_id",
        "saldo_actual",
        "saldo_post_reserva",
    }
)
_CLAVES_BOOL = frozenset(
    {"es_primer_contacto", "idempotent", "requiere_consentimiento", "requires_approval"}
)
# Empieza por letra y no admite espacios, `@`, `+` ni `=`: una frase, un correo,
# un teléfono o una fórmula de hoja de cálculo no pasan por código.
_CODIGO = re.compile(r"[a-z][a-z0-9_.:-]{0,79}")
# `redactar_pii` solo ve dígitos seguidos: `tel:305-555-0101` se le escapa.
_TELEFONO_CON_SEPARADORES = re.compile(r"(?:[0-9][_.:-]*){10}")

TEXTO_NO_RECONOCIDO = "Evento no reconocido"

# Un texto por evento de `EVENTOS_VALIDOS` (un test exige que estén todos).
TEXTOS_EVENTO: Mapping[str, str] = {
    "opportunity_detected": "Dona detectó una oportunidad",
    "action_created": "Dona propuso la acción",
    "action_approved": "Se aprobó la acción",
    "action_rejected": "Se rechazó la acción",
    "action_cancelled": "Se canceló la acción",
    "action_started": "Empezó la ejecución",
    "action_completed": "La acción terminó",
    "action_failed": "La acción falló",
    "action_blocked_critical": "Se bloqueó por riesgo crítico",
    "playbook_invoked": "Se usó una guía de trabajo",
    "credits_reserved": "Se reservaron créditos",
    "credits_confirmed": "Se confirmó el cobro de créditos",
    "credits_released": "Se devolvieron los créditos reservados",
    "credits_reservation_failed": "No se pudieron reservar créditos",
    "action_blocked_insufficient_credits": "Se bloqueó por falta de créditos",
    "credits_reservation_reconciled": "Se corrigió una reserva de créditos pendiente",
    "pruning_executed": "Se borraron registros antiguos",
    "high_preview_requested": "Se pidió la vista previa del envío",
    "high_preview_rendered": "Se mostró la vista previa del envío",
    "high_confirmation_submitted": "Se envió la confirmación",
    "high_confirmation_rejected": "La confirmación no fue válida",
    "high_execution_claimed": "Empezó el envío confirmado",
    "high_execution_succeeded": "El envío se completó",
    "high_execution_failed": "El envío falló",
    "high_execution_duplicate_blocked": "Se bloqueó un envío duplicado",
    "high_consent_registered": "Se registró el permiso para contactar al destinatario",
    "high_send_blocked_policy": "Se bloqueó el envío por la política de contacto",
    "mission_recover_lead_created": "Se creó la misión de recuperar un cliente",
    "mission_recover_lead_blocked": "Se bloqueó la misión",
    "mission_recover_lead_failed": "La misión falló",
    "mission_recover_lead_draft_created": "Se preparó el borrador del mensaje",
    "mission_recover_lead_preview_rendered": "Se mostró el borrador del mensaje",
    "mission_recover_lead_action_linked": "La misión quedó ligada a la acción",
    "mission_recover_lead_completed": "La misión terminó",
    "mission_recover_lead_reconciled": "Se corrigió el estado de la misión",
    "email_action_prepared": "Se preparó el correo",
    "email_action_rerendered": "Se volvió a mostrar el correo preparado",
    "email_action_superseded": "Otro borrador reemplazó al correo",
    "email_prep_key_conflict": "Se detectó una preparación repetida del correo",
    "email_confirmation_hold": "La confirmación del correo quedó en espera",
    "email_confirmation_rejected": "La confirmación del correo no fue válida",
    "email_action_cancelled": "Se canceló el correo",
    "email_action_expired": "El correo preparado venció",
    "email_payload_corrupted": "No se pudo leer el correo preparado",
}

_EVENTOS_CREACION = frozenset({"action_created", "email_action_prepared"})
# `high_confirmation_submitted` se registra ANTES de validar la confirmación: solo
# aprueba si después no la rechaza ni la bloquea nada.
_EVENTO_CONFIRMACION = "high_confirmation_submitted"
_EVENTOS_CONFIRMACION_ANULADA = frozenset(
    {"high_confirmation_rejected", "high_send_blocked_policy"}
)
_EVENTOS_INICIO = frozenset({"action_started", "high_execution_claimed"})
_EVENTOS_CIERRE = frozenset(
    {
        "action_completed",
        "action_failed",
        "action_cancelled",
        "high_execution_succeeded",
        "high_execution_failed",
    }
)

AVISO_SIN_CREACION = "sin_creacion"
AVISO_SIN_APROBACION = "ejecutada_sin_aprobacion"
AVISO_SIN_CIERRE = "sin_cierre"


def auditoria_exportable_habilitada() -> bool:
    """Interruptor maestro. Apagado (default) → no se exporta ni se repasa nada."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class EventoAuditoria:
    id: int
    evento: str
    momento: datetime
    telefono_short: str
    accion_id: int | None = None
    riesgo: str = ""
    detalle: Mapping[str, Any] = field(default_factory=dict)
    # Campos perdidos antes del filtro (un `payload_summary` ilegible).
    omitidos_previos: int = 0


@dataclass(frozen=True)
class SolicitudExportacion:
    """Rango semiabierto `[desde, hasta)`. `propietario` es el teléfono completo
    del dueño del historial y `solicitante`, el de quien lo pide: ambos salen de
    la sesión del servidor, nunca del cuerpo de la petición."""

    propietario: str
    solicitante: str
    desde: datetime
    hasta: datetime
    accion_id: int | None = None


@dataclass(frozen=True)
class DecisionExportacion:
    accion: str
    razon: str


@dataclass(frozen=True)
class PasoReplay:
    n: int
    momento: datetime
    segundos_desde_inicio: float
    evento: str
    texto: str
    detalle: Mapping[str, Any]


@dataclass(frozen=True)
class Replay:
    accion_id: int
    pasos: tuple[PasoReplay, ...]
    avisos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verificacion:
    valida: bool
    razon: str
    # Número (`n`) del primer evento que no cuadra, si se sabe.
    evento_n: int | None = None


# ── Validación y decisión ─────────────────────────────────────────────────


def _con_zona(valor: object) -> bool:
    return isinstance(valor, datetime) and valor.utcoffset() is not None


def _es_id(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor > 0


def _es_telefono(valor: object) -> bool:
    # Con 6 caracteres o menos `_short_telefono` devuelve `***` para cualquiera.
    return isinstance(valor, str) and len(valor.strip()) > 6


def validar_solicitud(solicitud: SolicitudExportacion, ahora: datetime) -> str | None:
    """Código del primer error, o `None` si la solicitud es válida."""
    if not _con_zona(ahora):
        return "reloj_sin_zona"
    if not _es_telefono(solicitud.propietario) or not _es_telefono(solicitud.solicitante):
        return "identidad_invalida"
    if not _con_zona(solicitud.desde) or not _con_zona(solicitud.hasta):
        return "fecha_sin_zona"
    if solicitud.desde >= solicitud.hasta:
        return "rango_vacio"
    if solicitud.hasta > ahora:
        return "rango_futuro"
    if solicitud.hasta - solicitud.desde > timedelta(days=MAX_DIAS_RANGO):
        return "rango_largo"
    if solicitud.accion_id is not None and not _es_id(solicitud.accion_id):
        return "accion_invalida"
    return None


def decidir_exportacion(solicitud: SolicitudExportacion, ahora: datetime) -> DecisionExportacion:
    """¿Puede el solicitante llevarse este historial? Orden: flag → solicitud
    válida → dueño. No pide aprobación: es una lectura del dueño sobre lo suyo."""
    if not auditoria_exportable_habilitada():
        return DecisionExportacion(ACCION_BLOQUEAR, "flag_apagado")
    error = validar_solicitud(solicitud, ahora)
    if error is not None:
        return DecisionExportacion(ACCION_BLOQUEAR, error)
    if solicitud.solicitante != solicitud.propietario:
        return DecisionExportacion(ACCION_BLOQUEAR, "no_es_el_dueno")
    return DecisionExportacion(ACCION_PERMITIR, "dueno")


# ── Eventos ───────────────────────────────────────────────────────────────


def evento_desde_fila(fila: Any) -> EventoAuditoria:
    """Convierte una fila de `AuditLogAutomatizacion`. `created_at` se guarda
    con `utcnow()` (sin zona), así que sin zona significa UTC."""
    momento = fila.created_at
    if not _con_zona(momento):
        momento = momento.replace(tzinfo=UTC)
    detalle: Any = {}
    omitidos = 0
    if fila.payload_summary:
        try:
            detalle = json.loads(fila.payload_summary)
        except (ValueError, RecursionError):
            detalle = None
        if not isinstance(detalle, dict):
            detalle, omitidos = {}, 1
    return EventoAuditoria(
        id=fila.id,
        evento=fila.evento,
        momento=momento.astimezone(UTC),
        telefono_short=fila.telefono_short,
        accion_id=fila.accion_id,
        riesgo=fila.riesgo or "",
        detalle=detalle,
        omitidos_previos=omitidos,
    )


def _es_codigo(valor: object) -> bool:
    return (
        isinstance(valor, str)
        and _CODIGO.fullmatch(valor) is not None
        and redactar_pii(valor) == valor
        and _TELEFONO_CON_SEPARADORES.search(valor) is None
    )


def _campo_exportable(clave: object, valor: object) -> bool:
    if clave in _CLAVES_CODIGO:
        return _es_codigo(valor)
    if clave in _CLAVES_ENTERO:
        return (
            isinstance(valor, int)
            and not isinstance(valor, bool)
            and -_MAX_ENTERO <= valor <= _MAX_ENTERO
        )
    return clave in _CLAVES_BOOL and isinstance(valor, bool)


def filtrar_detalle(evento: EventoAuditoria) -> tuple[dict[str, Any], int]:
    """Detalle con solo los campos de la lista blanca y cuántos se omitieron."""
    limpio = {k: v for k, v in sorted(evento.detalle.items()) if _campo_exportable(k, v)}
    return limpio, len(evento.detalle) - len(limpio) + evento.omitidos_previos


def _codigo_y_texto(evento: str) -> tuple[str, str]:
    if evento in TEXTOS_EVENTO:
        return evento, TEXTOS_EVENTO[evento]
    return (evento if _es_codigo(evento) else "desconocido"), TEXTO_NO_RECONOCIDO


def _motivo_exclusion(
    evento: EventoAuditoria, telefono_short: str, acciones_propias: Collection[int]
) -> str | None:
    if evento.accion_id is None:
        return EXCLUIDO_SIN_ACCION
    if evento.accion_id not in acciones_propias:
        return EXCLUIDO_ACCION_AJENA
    # Segunda barrera: la acción es del dueño pero la fila lleva otro teléfono.
    if evento.telefono_short != telefono_short:
        return EXCLUIDO_TELEFONO_DISTINTO
    return None


def _ordenar(eventos: Iterable[EventoAuditoria]) -> tuple[EventoAuditoria, ...]:
    ordenados = tuple(sorted(eventos, key=lambda e: (e.momento, e.id)))
    if len({e.id for e in ordenados}) != len(ordenados):
        raise ValueError("evento_duplicado")
    return ordenados


def seleccionar_eventos(
    eventos: Iterable[EventoAuditoria],
    solicitud: SolicitudExportacion,
    acciones_propias: Collection[int],
) -> tuple[tuple[EventoAuditoria, ...], dict[str, int]]:
    """Eventos del dueño dentro del rango, en orden, y cuántos se excluyeron por
    motivo. Los de fuera del rango o de otra acción que la pedida no cuentan."""
    telefono_short = _short_telefono(solicitud.propietario)
    propios: list[EventoAuditoria] = []
    excluidos = {
        EXCLUIDO_SIN_ACCION: 0,
        EXCLUIDO_ACCION_AJENA: 0,
        EXCLUIDO_TELEFONO_DISTINTO: 0,
    }
    for evento in eventos:
        if not solicitud.desde <= evento.momento < solicitud.hasta:
            continue
        if solicitud.accion_id is not None and evento.accion_id != solicitud.accion_id:
            continue
        motivo = _motivo_exclusion(evento, telefono_short, acciones_propias)
        if motivo is None:
            propios.append(evento)
        else:
            excluidos[motivo] += 1
    return _ordenar(propios), excluidos


# ── Exportación ───────────────────────────────────────────────────────────


def _sellar(previa: str, contenido: Mapping[str, Any]) -> str:
    serializado = json.dumps(
        contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(f"{previa}\n{serializado}".encode()).hexdigest()


def _iso(momento: datetime) -> str:
    return momento.astimezone(UTC).isoformat(timespec="microseconds")


def construir_exportacion(
    eventos: Iterable[EventoAuditoria],
    solicitud: SolicitudExportacion,
    *,
    acciones_propias: Collection[int],
    ahora: datetime,
) -> dict[str, Any]:
    """Documento exportable, sellado. Vuelve a decidir por su cuenta: si la
    política bloquea, lanza `PermissionError` con la razón. También si se pide una
    acción que no es del dueño, exista o no: un documento vacío con sus eventos
    en `excluidos` revelaría que existe. `ValueError` si hay más de `MAX_EVENTOS`
    o ids repetidos."""
    decision = decidir_exportacion(solicitud, ahora)
    if decision.accion != ACCION_PERMITIR:
        raise PermissionError(decision.razon)
    if solicitud.accion_id is not None and solicitud.accion_id not in acciones_propias:
        raise PermissionError("accion_no_encontrada")
    propios, excluidos = seleccionar_eventos(eventos, solicitud, acciones_propias)
    if len(propios) > MAX_EVENTOS:
        raise ValueError("demasiados_eventos")

    cabecera = {
        "formato": FORMATO_DOCUMENTO,
        "version": VERSION_DOCUMENTO,
        "titular": _short_telefono(solicitud.propietario),
        "generado_en": _iso(ahora),
        "desde": _iso(solicitud.desde),
        "hasta": _iso(solicitud.hasta),
        "accion_id": solicitud.accion_id,
        "total": len(propios),
        "excluidos": excluidos,
    }
    huella = _sellar("", cabecera)
    filas: list[dict[str, Any]] = []
    for n, evento in enumerate(propios, start=1):
        codigo, texto = _codigo_y_texto(evento.evento)
        detalle, omitidos = filtrar_detalle(evento)
        fila: dict[str, Any] = {
            "n": n,
            "id": evento.id,
            "momento": _iso(evento.momento),
            "evento": codigo,
            "texto": texto,
            "accion_id": evento.accion_id,
            "riesgo": evento.riesgo if evento.riesgo in RIESGOS else "desconocido",
            "detalle": detalle,
            "campos_omitidos": omitidos,
        }
        huella = _sellar(huella, fila)
        filas.append({**fila, "huella": huella})
    return {**cabecera, "eventos": filas, "huella_final": huella}


def exportacion_a_json(documento: Mapping[str, Any]) -> str:
    return json.dumps(documento, ensure_ascii=False, indent=2, allow_nan=False)


_COLUMNAS_CSV = (
    "n",
    "momento",
    "evento",
    "texto",
    "accion_id",
    "riesgo",
    "detalle",
    "campos_omitidos",
    "huella",
)


def exportacion_a_csv(documento: Mapping[str, Any]) -> str:
    """Vista para hoja de cálculo. No lleva la cabecera, así que la verificación
    se hace sobre el JSON. Ninguna celda puede empezar por `=`, `+`, `-` o `@`:
    son números propios, textos fijos, códigos (`_CODIGO`) o JSON."""
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(_COLUMNAS_CSV)
    for fila in documento["eventos"]:
        detalle = json.dumps(fila["detalle"], ensure_ascii=False, sort_keys=True)
        escritor.writerow([detalle if c == "detalle" else fila[c] for c in _COLUMNAS_CSV])
    return salida.getvalue()


def _sin_claves_repetidas(pares: list[tuple[str, Any]]) -> dict[str, Any]:
    # `json.loads` se queda con la última: un texto con la clave dos veces
    # verificaría aunque quien lo abra vea el primer valor.
    resultado = dict(pares)
    if len(resultado) != len(pares):
        raise ValueError("clave_repetida")
    return resultado


def verificar_exportacion(
    documento: str | Mapping[str, Any], *, huella_esperada: str | None = None
) -> Verificacion:
    """Recalcula la cadena. Sin `huella_esperada` solo prueba que el documento es
    coherente consigo mismo; con ella, que es el mismo que se exportó. No depende
    del flag: comprobar un archivo ya entregado siempre se puede."""
    try:
        doc = (
            json.loads(documento, object_pairs_hook=_sin_claves_repetidas)
            if isinstance(documento, str)
            else documento
        )
        if not isinstance(doc, Mapping) or doc.get("formato") != FORMATO_DOCUMENTO:
            return Verificacion(False, "formato_invalido")
        if doc.get("version") != VERSION_DOCUMENTO:
            return Verificacion(False, "version_no_soportada")
        filas = doc.get("eventos")
        if not isinstance(filas, list):
            return Verificacion(False, "formato_invalido")

        cabecera = {k: v for k, v in doc.items() if k not in ("eventos", "huella_final")}
        huella = _sellar("", cabecera)
        for n, fila in enumerate(filas, start=1):
            if not isinstance(fila, dict):
                return Verificacion(False, "formato_invalido", n)
            huella = _sellar(huella, {k: v for k, v in fila.items() if k != "huella"})
            # Una cabecera alterada también se nota aquí, en el primer evento.
            if fila.get("huella") != huella:
                return Verificacion(False, "cadena_rota", n)
    except (TypeError, ValueError, RecursionError):
        return Verificacion(False, "formato_invalido")
    if doc.get("huella_final") != huella or doc.get("total") != len(filas):
        return Verificacion(False, "documento_incompleto")
    if huella_esperada is not None and not hmac.compare_digest(
        huella.encode(), str(huella_esperada).encode()
    ):
        return Verificacion(False, "huella_distinta")
    return Verificacion(True, "ok")


# ── Replay ────────────────────────────────────────────────────────────────


def _aprobada(previos: Iterable[EventoAuditoria]) -> bool:
    confirmada = False
    for evento in previos:
        if evento.evento == "action_approved":
            return True
        if evento.evento == _EVENTO_CONFIRMACION:
            confirmada = True
        elif evento.evento in _EVENTOS_CONFIRMACION_ANULADA:
            confirmada = False
    return confirmada


def _avisos(eventos: tuple[EventoAuditoria, ...]) -> tuple[str, ...]:
    """Huecos del historial que conviene mirar. Informan, no acusan: el registro
    es best-effort y puede faltar un evento sin que faltara el control."""
    avisos: list[str] = []
    creacion = next((e for e in eventos if e.evento in _EVENTOS_CREACION), None)
    if creacion is None:
        avisos.append(AVISO_SIN_CREACION)
    inicio = next((i for i, e in enumerate(eventos) if e.evento in _EVENTOS_INICIO), None)
    if inicio is not None:
        pedia_aprobacion = creacion is not None and creacion.detalle.get("requires_approval")
        if pedia_aprobacion is True and not _aprobada(eventos[:inicio]):
            avisos.append(AVISO_SIN_APROBACION)
        if not any(e.evento in _EVENTOS_CIERRE for e in eventos[inicio:]):
            avisos.append(AVISO_SIN_CIERRE)
    return tuple(avisos)


def replay_accion(
    eventos: Iterable[EventoAuditoria],
    *,
    accion_id: int,
    propietario: str,
    solicitante: str,
    acciones_propias: Collection[int],
) -> Replay | None:
    """Repaso de una acción, de principio a fin y sin rango: cortarlo por fechas
    daría avisos falsos. `None` si el flag está apagado, si no es del
    solicitante o si no hay eventos: el llamador responde lo mismo en los tres
    casos y no revela si la acción existe."""
    if (
        not auditoria_exportable_habilitada()
        or not _es_telefono(propietario)
        or solicitante != propietario
        or not _es_id(accion_id)
    ):
        return None
    telefono_short = _short_telefono(propietario)
    propios = _ordenar(
        e
        for e in eventos
        if e.accion_id == accion_id
        and _motivo_exclusion(e, telefono_short, acciones_propias) is None
    )
    if not propios:
        return None
    inicio = propios[0].momento
    pasos: list[PasoReplay] = []
    for n, evento in enumerate(propios, start=1):
        codigo, texto = _codigo_y_texto(evento.evento)
        pasos.append(
            PasoReplay(
                n=n,
                momento=evento.momento,
                segundos_desde_inicio=(evento.momento - inicio).total_seconds(),
                evento=codigo,
                texto=texto,
                detalle=filtrar_detalle(evento)[0],
            )
        )
    return Replay(accion_id=accion_id, pasos=tuple(pasos), avisos=_avisos(propios))
