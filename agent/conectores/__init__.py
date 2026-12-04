"""Conectores MCP y plugins (F26).

Servidores MCP remotos que un agente de Dona puede usar como herramientas, y
plugins que los agrupan con instrucciones.

Este paquete es POLÍTICA PURA: valida conectores y manifiestos, revisa y
clasifica las herramientas que declara cada servidor, liga la aprobación a
una huella por herramienta y decide permitir / pedir aprobación / bloquear.
No abre conexiones, no guarda credenciales, no persiste y no está cableado a
ningún punto de entrada. Conectar siempre pide aprobación humana.

Flag DONA_CONECTORES_MCP_ENABLED=false por defecto.
"""

from agent.conectores.politica import (
    AnotacionesMCP,
    Conector,
    DecisionCambio,
    DecisionConexion,
    DecisionUso,
    Habilitacion,
    HerramientaMCP,
    Plugin,
    RevisionHerramienta,
    cargar_plugin,
    clasificar_riesgo,
    conectores_habilitados,
    decidir_cambio,
    decidir_conexion,
    decidir_uso,
    describir_conexion,
    diferencias_definicion,
    huella_conector,
    huella_habilitacion,
    huella_herramienta,
    nombre_expuesto,
    revisar_herramienta,
    revisar_texto,
    sanear_resultado,
    sellar_habilitacion,
    validar_conector,
    validar_url,
)

__all__ = [
    "AnotacionesMCP",
    "Conector",
    "DecisionCambio",
    "DecisionConexion",
    "DecisionUso",
    "Habilitacion",
    "HerramientaMCP",
    "Plugin",
    "RevisionHerramienta",
    "cargar_plugin",
    "clasificar_riesgo",
    "conectores_habilitados",
    "decidir_cambio",
    "decidir_conexion",
    "decidir_uso",
    "describir_conexion",
    "diferencias_definicion",
    "huella_conector",
    "huella_habilitacion",
    "huella_herramienta",
    "nombre_expuesto",
    "revisar_herramienta",
    "revisar_texto",
    "sanear_resultado",
    "sellar_habilitacion",
    "validar_conector",
    "validar_url",
]
