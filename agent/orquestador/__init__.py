"""Orquestador con subagentes en paralelo (F29).

Divide un trabajo en subtareas con dependencias y decide cuáles pueden correr a
la vez sin superar el presupuesto ni saltarse la aprobación humana (F1).

Este paquete es POLÍTICA PURA: no llama a modelos, no lanza jobs, no persiste,
no cobra y no está cableado a `main.py`, `brain.py` ni `agent/jobs/`.

Flag DONA_ORQUESTADOR_ENABLED=false por defecto.
"""

from agent.orquestador.politica import (
    DecisionLote,
    PlanOrquestacion,
    Progreso,
    Propuesta,
    Subtarea,
    Validacion,
    cancelar,
    contexto_para,
    decidir_lote,
    describir_plan,
    estado_plan,
    huella_subtarea,
    iniciar,
    orquestador_habilitado,
    progreso_inicial,
    registrar_resultado,
    validar_plan,
    validar_progreso,
)

__all__ = [
    "DecisionLote",
    "PlanOrquestacion",
    "Progreso",
    "Propuesta",
    "Subtarea",
    "Validacion",
    "cancelar",
    "contexto_para",
    "decidir_lote",
    "describir_plan",
    "estado_plan",
    "huella_subtarea",
    "iniciar",
    "orquestador_habilitado",
    "progreso_inicial",
    "registrar_resultado",
    "validar_plan",
    "validar_progreso",
]
