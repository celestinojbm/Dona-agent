"""Toma de control del navegador del agente (F33).

El dueño puede tomar el navegador del agente, hacer algo a mano (iniciar
sesión, un código, un pago) y devolverlo.

Este paquete es POLÍTICA PURA: decide quién maneja y qué puede hacer el agente
después. No mueve ningún navegador, no persiste y no está cableado a ningún
punto de entrada.

Flag DONA_CONTROL_NAVEGADOR_ENABLED=false por defecto.
"""

from agent.control_navegador.politica import (
    Control,
    Permiso,
    Resultado,
    aprobacion_vigente,
    captura_permitida,
    completar_pendiente,
    conductor_efectivo,
    control_navegador_habilitado,
    control_valido,
    describir_control,
    devolver_control,
    evento_control,
    pausar,
    pedir_ayuda,
    puede_actuar_humano,
    puede_dar_paso_agente,
    renovar_control,
    tomar_control,
)

__all__ = [
    "Control",
    "Permiso",
    "Resultado",
    "aprobacion_vigente",
    "captura_permitida",
    "completar_pendiente",
    "conductor_efectivo",
    "control_navegador_habilitado",
    "control_valido",
    "describir_control",
    "devolver_control",
    "evento_control",
    "pausar",
    "pedir_ayuda",
    "puede_actuar_humano",
    "puede_dar_paso_agente",
    "renovar_control",
    "tomar_control",
]
