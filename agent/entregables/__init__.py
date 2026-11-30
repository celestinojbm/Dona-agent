"""Entregables compartibles (F27).

Páginas, documentos, presentaciones y hojas que Dona produce y que el usuario
puede compartir con otras personas.

Este paquete es POLÍTICA PURA: valida, revisa contenido sensible, liga la
aprobación a una huella y decide permitir / pedir aprobación / bloquear. No
genera enlaces, no persiste, no publica y no está cableado a ningún punto de
entrada. Compartir fuera del dueño siempre pide aprobación humana.

Flag DONA_ENTREGABLES_COMPARTIBLES_ENABLED=false por defecto.
"""

from agent.entregables.politica import (
    Compartido,
    DecisionCompartir,
    Entregable,
    acceso_externo_vigente,
    aprobacion_vigente,
    calcular_vencimiento,
    decidir_cambio,
    decidir_compartir,
    describir_compartido,
    entregables_habilitados,
    huella_compartido,
    revisar_contenido,
    validar_compartido,
    validar_entregable,
)

__all__ = [
    "Compartido",
    "DecisionCompartir",
    "Entregable",
    "acceso_externo_vigente",
    "aprobacion_vigente",
    "calcular_vencimiento",
    "decidir_cambio",
    "decidir_compartir",
    "describir_compartido",
    "entregables_habilitados",
    "huella_compartido",
    "revisar_contenido",
    "validar_compartido",
    "validar_entregable",
]
