"""Memoria en capas: organización, proyecto y agente (F28).

POLÍTICA PURA: resuelve qué recuerdos aplican, decide si uno nuevo se guarda,
pide aprobación o se bloquea, y selecciona qué borrar al olvidar. No persiste
ni está cableada a ningún punto de entrada.

Flag DONA_MEMORIA_CAPAS_ENABLED=false por defecto.
"""

from agent.memoria_capas.politica import (
    Contexto,
    DecisionGuardar,
    Recuerdo,
    decidir_guardar,
    editar,
    memoria_capas_habilitada,
    resolver,
    revisar_sensibles,
    seleccionar_olvido,
    validar_recuerdo,
)

__all__ = [
    "Contexto",
    "DecisionGuardar",
    "Recuerdo",
    "decidir_guardar",
    "editar",
    "memoria_capas_habilitada",
    "resolver",
    "revisar_sensibles",
    "seleccionar_olvido",
    "validar_recuerdo",
]
