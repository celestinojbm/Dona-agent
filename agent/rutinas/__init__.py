"""Rutinas programadas y disparadores (F25).

Decisión de Celestino (2026-10-22, orden de features nuevas): F25 va primero.
Una rutina dice CUÁNDO corre algo (diaria, semanal, mensual o ante un evento de
una lista cerrada); si hace falta un humano lo sigue decidiendo F1
(`agent.autonomia.politica.evaluar_politica`).

Este paquete es POLÍTICA PURA: valida rutinas, calcula el próximo horario,
genera claves idempotentes y decide ejecutar / pedir aprobación / omitir. No
programa jobs, no persiste, no ejecuta, no envía y no está cableado a
`agent/scheduler.py` ni a `main.py`.

Flag DONA_RUTINAS_ENABLED=false por defecto.
"""

from agent.rutinas.politica import (
    ACCION_EJECUTAR,
    ACCION_OMITIR,
    ACCION_PEDIR_APROBACION,
    EVENTOS,
    DecisionDisparo,
    Disparador,
    Rutina,
    Validacion,
    clave_disparo,
    clave_disparo_evento,
    decidir_disparo,
    describir_disparador,
    proposito_canal,
    proxima_ejecucion,
    puede_crear_rutina,
    registrar_resultado,
    rutinas_habilitadas,
    validar_disparador,
    validar_rutina,
)

__all__ = [
    "ACCION_EJECUTAR",
    "ACCION_OMITIR",
    "ACCION_PEDIR_APROBACION",
    "EVENTOS",
    "DecisionDisparo",
    "Disparador",
    "Rutina",
    "Validacion",
    "clave_disparo",
    "clave_disparo_evento",
    "decidir_disparo",
    "describir_disparador",
    "proposito_canal",
    "proxima_ejecucion",
    "puede_crear_rutina",
    "registrar_resultado",
    "rutinas_habilitadas",
    "validar_disparador",
    "validar_rutina",
]
