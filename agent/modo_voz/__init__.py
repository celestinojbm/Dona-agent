"""Modo voz: dictado, conversación y llamadas (F31).

Este paquete es POLÍTICA PURA: decide si una sesión de voz puede empezar o
seguir, qué hacer con cada frase, si Dona puede llamar y qué se lee en alto. No
usa el micrófono, no transcribe, no llama, no persiste y no está cableado a
ningún punto de entrada. La voz pide, pero nunca autoriza.

No confundir con `agent/creativos/voz.py`, que genera locuciones por encargo.

Flag DONA_MODO_VOZ_ENABLED=false por defecto.
"""

from agent.modo_voz.politica import (
    ConsentimientoLlamadas,
    DecisionVoz,
    SesionVoz,
    SolicitudLlamada,
    TextoHablado,
    aviso_inicio_llamada,
    decidir_accion,
    decidir_continuacion,
    decidir_inicio,
    decidir_llamada,
    decidir_turno,
    modo_voz_habilitado,
    preparar_texto_hablado,
)

__all__ = [
    "ConsentimientoLlamadas",
    "DecisionVoz",
    "SesionVoz",
    "SolicitudLlamada",
    "TextoHablado",
    "aviso_inicio_llamada",
    "decidir_accion",
    "decidir_continuacion",
    "decidir_inicio",
    "decidir_llamada",
    "decidir_turno",
    "modo_voz_habilitado",
    "preparar_texto_hablado",
]
