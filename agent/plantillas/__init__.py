"""Plantillas de empresa para el onboarding (F30, amplía F12).

El usuario elige un tipo de negocio y Dona le propone una estructura inicial:
un área, proyectos, un agente responsable y uno ejecutor (nivel L1–L2), rutinas
sugeridas en pausa (F25) y un primer resultado de F12 que no cuesta créditos.

Este paquete es POLÍTICA PURA: catálogo cerrado, validación fail-closed,
sugerencia determinista por rubro, propuesta con huella y verificación de la
confirmación. No crea áreas ni agentes, no persiste y no está cableado al
onboarding ni a la app.

Flag DONA_PLANTILLAS_EMPRESA_ENABLED=false por defecto.
"""

from agent.plantillas.politica import (
    CHIPS_PRIMER_VALOR,
    NIVEL_MAXIMO_PLANTILLA,
    PLANTILLAS,
    AgenteSugerido,
    Plantilla,
    PropuestaPlantilla,
    ResultadoPreparacion,
    RutinaSugerida,
    confirmar_plantilla,
    describir_propuesta,
    huella_propuesta,
    listar_plantillas,
    plantillas_habilitadas,
    preparar_plantilla,
    sugerir_plantilla,
    validar_plantilla,
)

__all__ = [
    "CHIPS_PRIMER_VALOR",
    "NIVEL_MAXIMO_PLANTILLA",
    "PLANTILLAS",
    "AgenteSugerido",
    "Plantilla",
    "PropuestaPlantilla",
    "ResultadoPreparacion",
    "RutinaSugerida",
    "confirmar_plantilla",
    "describir_propuesta",
    "huella_propuesta",
    "listar_plantillas",
    "plantillas_habilitadas",
    "preparar_plantilla",
    "sugerir_plantilla",
    "validar_plantilla",
]
