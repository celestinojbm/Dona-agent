# agent/automation/audit.py — Audit log fundacional (T2.1.A)

"""
Trazabilidad del pipeline de automatización · sin PII / sin secretos.

Helpers:
    registrar_evento(evento, telefono, ...) → AuditLogAutomatizacion
    sanitizar_payload(d) → dict seguro para persistir/loguear

Cada paso significativo del pipeline (oportunidad detectada, acción
creada, aprobada, rechazada, ejecutada, completada, fallida, bloqueada)
debe generar una entrada aquí. Los tests verifican que ningún campo
sensible queda en payload_summary.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Mapping
from datetime import datetime
from enum import Enum
from itertools import islice
from typing import Any

logger = logging.getLogger("dona")


# Eventos del pipeline · whitelist estricta para evitar typos.
EVENTOS_VALIDOS = {
    "opportunity_detected",
    "action_created",
    "action_approved",
    "action_rejected",
    "action_cancelled",
    "action_started",
    "action_completed",
    "action_failed",
    "action_blocked_critical",
    "playbook_invoked",
    # T2.1.D · ciclo de reservas de créditos
    "credits_reserved",
    "credits_confirmed",
    "credits_released",
    "credits_reservation_failed",
    "action_blocked_insufficient_credits",
    # T2.1.D.1 · reconciliación post-crash
    "credits_reservation_reconciled",
    # T2.1.D · pruning
    "pruning_executed",
    # HIGH dedicado · trazabilidad del flujo preview → confirmación →
    # ejecución para acciones HIGH (T2.2 + audit log dedicado). Registra
    # cada decisión humana y cada intento de materialización con
    # metadata mínima sanitizada · destino/mensaje nunca crudos.
    "high_preview_requested",
    "high_preview_rendered",
    "high_confirmation_submitted",
    "high_confirmation_rejected",
    "high_execution_claimed",
    "high_execution_succeeded",
    "high_execution_failed",
    "high_execution_duplicate_blocked",
    # 2.5 · consentimiento de terceros (política Hermes block-until-consent)
    "high_consent_registered",
    "high_send_blocked_policy",
    # M0 · Mission Runtime recuperar-lead. M0-1 introduce el ciclo de vida
    # básico de la misión (creación + cierre seguro); M0-2 agrega el draft y
    # el preview owner-scoped; M0-3 enlaza la acción HIGH; M0-4 sincroniza la
    # completitud tras la confirmación dedicada + reconciliación post-crash.
    "mission_recover_lead_created",
    "mission_recover_lead_blocked",
    "mission_recover_lead_failed",
    "mission_recover_lead_draft_created",
    "mission_recover_lead_preview_rendered",
    "mission_recover_lead_action_linked",
    "mission_recover_lead_completed",
    "mission_recover_lead_reconciled",
    # PR 1 · Action Center de correo persistente. Toda la metadata de estos
    # eventos se construye con metadata_audit_email (whitelist cerrada de
    # agent/automation/email_audit.py) — nunca dicts literales arbitrarios.
    "email_action_prepared",
    "email_action_rerendered",
    "email_action_superseded",
    "email_prep_key_conflict",
    "email_confirmation_hold",
    "email_confirmation_rejected",
    "email_action_cancelled",
    "email_action_expired",
    "email_payload_corrupted",
}


# Claves que NUNCA deben aparecer en payload_summary · si las recibimos,
# las descartamos silenciosamente.
_CLAVES_PROHIBIDAS = {
    "telefono",                # debe ir en telefono_short separado
    "telefono_completo",
    "email",
    "password",
    "secret",
    "api_key",
    "token",
    "stripe_secret_key",
    "dashboard_password_secret",
    "internal_bridge_secret",
    "auth_secret",
    "customer_id",             # use customer_id_short
    "subscription_id",         # use subscription_id_short
    "stripe_session_id",
    "raw_message",              # cuerpo de mensajes WhatsApp del usuario
    "raw_response",
    # HIGH WhatsApp · destino/cuerpo sólo viven en payload_json owner
    # -scoped de la acción; jamás deben filtrarse en audit logs.
    "numero_destino",
    "mensaje",
    "mensaje_preview",
    "destino",
    "destino_completo",
    # Email persistente (PR 1) · defensa ADICIONAL, no control principal:
    # el flujo email construye su metadata con la whitelist cerrada de
    # email_audit.metadata_audit_email, que ya no admite estos campos.
    "destinatario",
    "asunto",
    "cuerpo",
    # Campos de texto libre del onboarding extendido (T2.0.E.1) ·
    # pueden contener PII de clientes del usuario
    "oferta_principal",
    "cliente_ideal",
    "objetivo_mes",
    "canales_actuales",
    "bloqueo_actual",
    "tareas_delegar",
}

# Claves cuyo VALOR debe ser truncado a primeros N chars para evitar
# filtrar IDs largos (Stripe, sub_, etc).
_CLAVES_TRUNCAR = {
    "stripe_customer_id_short",
    "subscription_id_short",
    "customer_id_short",
}

_TRUNCATE_LEN = 12  # 'cus_xxxxx...' suficiente para correlacionar
_MAX_TEXTO = 200
_MAX_ITEMS = 20
_MAX_NIVEL = 6  # los payloads reales usan 1-2 niveles
_MARCA_PROFUNDIDAD = "[omitido: demasiado anidado]"


def _short_telefono(telefono: str) -> str:
    """Trunca telefono igual que agent/welcome.py."""
    if not telefono:
        return "***"
    if len(telefono) <= 6:
        return "***"
    return f"{telefono[:2]}****{telefono[-4:]}"


def _sanitizar_valor(valor: Any, *, truncar_id: bool, en_lista: bool, nivel: int) -> Any:
    """Sanitiza un valor a cualquier profundidad (ver sanitizar_payload)."""
    if isinstance(valor, str):
        if truncar_id:
            return valor[:_TRUNCATE_LEN] + "..." if len(valor) > _TRUNCATE_LEN else valor
        if len(valor) > _MAX_TEXTO:
            return valor[:_MAX_TEXTO] + ("" if en_lista else "...")
        return valor
    # Collection y no una lista cerrada de tipos: deque o dict.values() caerían
    # en el `default=str` de json.dumps y saldrían con el repr completo.
    if isinstance(valor, Collection) and not isinstance(valor, (bytes, bytearray, memoryview)):
        if nivel >= _MAX_NIVEL:
            return _MARCA_PROFUNDIDAD
        if isinstance(valor, Mapping):
            return _sanitizar_dict(valor, nivel=nivel + 1)
        return [
            _sanitizar_valor(item, truncar_id=truncar_id, en_lista=True, nivel=nivel + 1)
            for item in islice(valor, _MAX_ITEMS)
        ]
    return valor


def _clave_str(clave: Any) -> str:
    """Nombre de la clave tal como debe compararse con _CLAVES_PROHIBIDAS.

    str() de un Enum da 'Campo.TELEFONO' y el de unos bytes "b'telefono'":
    ninguno coincide con la lista y el valor se persistiría completo.
    """
    if isinstance(clave, Enum):
        clave = clave.value
    if isinstance(clave, bytes):
        return clave.decode("utf-8", errors="replace")
    return str(clave)


def _sanitizar_dict(payload: Mapping[Any, Any], *, nivel: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in payload.items():
        # Clave siempre str: json.dumps(sort_keys=True) lanza TypeError con
        # claves de tipos mezclados o tuplas, y el evento se perdería.
        clave = _clave_str(k)
        kl = clave.lower()
        if kl in _CLAVES_PROHIBIDAS:
            continue
        out[clave] = _sanitizar_valor(
            v, truncar_id=kl in _CLAVES_TRUNCAR, en_lista=False, nivel=nivel
        )
    return out


def sanitizar_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Filtra el payload removiendo claves prohibidas y truncando IDs.

    - Claves en _CLAVES_PROHIBIDAS se descartan completamente.
    - Claves en _CLAVES_TRUNCAR se mantienen pero su valor se trunca, también
      si el valor es una lista de IDs.
    - Strings con length > 200 se truncan a 200 chars + sufijo '...' (sin
      sufijo dentro de listas).
    - dicts y colecciones (lista, tupla, set, deque, dict.values()...) se
      recorren a cualquier profundidad (8.1); las colecciones salen como lista
      de máximo 20 elementos.
    - Más allá de _MAX_NIVEL niveles se sustituye por una marca: nunca se
      persiste sin sanitizar, y una referencia circular no rompe el audit.
    """
    if not payload:
        return {}
    return _sanitizar_dict(payload, nivel=0)


async def registrar_evento(
    *,
    evento: str,
    telefono: str,
    accion_id: int | None = None,
    riesgo: str = "",
    payload: dict[str, Any] | None = None,
) -> int:
    """Registra un evento del pipeline en audit_log_automatizacion.

    Args:
        evento: uno de EVENTOS_VALIDOS.
        telefono: completo · se trunca antes de persistir.
        accion_id: id de la acción relacionada (opcional).
        riesgo: low/medium/high/critical o '' si no aplica.
        payload: dict que pasa por sanitizar_payload.

    Returns:
        id del registro creado (int) · 0 si el evento es inválido.
    """
    if evento not in EVENTOS_VALIDOS:
        logger.warning(f"[AUDIT-AUT] evento inválido descartado: {evento!r}")
        return 0

    from agent.automation.models import AuditLogAutomatizacion
    from agent.memory import async_session

    safe = sanitizar_payload(payload or {})
    # `default=str` (8.1): el audit trail es promesa de producto y el audit
    # HIGH es incondicional — nunca debe perderse por un valor no
    # JSON-serializable que sobrevivió al sanitizado (datetime, Decimal desde
    # columnas Numeric, set, etc.). Estringizar es preferible a lanzar
    # TypeError y dejar el evento sin registrar.
    summary = json.dumps(safe, ensure_ascii=False, sort_keys=True, default=str)
    telefono_short = _short_telefono(telefono)

    async with async_session() as session:
        log = AuditLogAutomatizacion(
            telefono_short=telefono_short,
            evento=evento,
            accion_id=accion_id,
            riesgo=riesgo,
            payload_summary=summary,
            created_at=datetime.utcnow(),
        )
        session.add(log)
        await session.commit()
        await session.refresh(log)
        log_id = log.id

    # Log a stdout solo metadata · NO el contenido sanitizado (que ya
    # está en DB) para mantener logs cortos.
    logger.info(
        f"[AUDIT-AUT] tel={telefono_short} evento={evento} "
        f"accion={accion_id} riesgo={riesgo} log_id={log_id}"
    )
    return log_id
