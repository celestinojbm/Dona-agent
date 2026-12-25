"""Registro de auditoría y replay exportable (F34).

El dueño puede llevarse el historial de lo que Dona hizo por él (JSON
verificable o CSV) y repasar una acción paso a paso.

Este paquete es POLÍTICA PURA sobre eventos ya leídos: decide si se puede
exportar, atribuye cada evento a su dueño, filtra el detalle con lista blanca y
arma el documento. No consulta la base de datos, no escribe archivos y no está
cableado a ningún punto de entrada. El replay es solo lectura: nunca vuelve a
ejecutar nada.

Flag DONA_AUDITORIA_EXPORTABLE_ENABLED=false por defecto.
"""

from agent.auditoria.politica import (
    DecisionExportacion,
    EventoAuditoria,
    PasoReplay,
    Replay,
    SolicitudExportacion,
    Verificacion,
    auditoria_exportable_habilitada,
    construir_exportacion,
    decidir_exportacion,
    evento_desde_fila,
    exportacion_a_csv,
    exportacion_a_json,
    replay_accion,
    seleccionar_eventos,
    validar_solicitud,
    verificar_exportacion,
)

__all__ = [
    "DecisionExportacion",
    "EventoAuditoria",
    "PasoReplay",
    "Replay",
    "SolicitudExportacion",
    "Verificacion",
    "auditoria_exportable_habilitada",
    "construir_exportacion",
    "decidir_exportacion",
    "evento_desde_fila",
    "exportacion_a_csv",
    "exportacion_a_json",
    "replay_accion",
    "seleccionar_eventos",
    "validar_solicitud",
    "verificar_exportacion",
]
