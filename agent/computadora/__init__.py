"""Computadora propia por agente, con vista en vivo y replay (F24).

Decisión de Celestino (2026-10-22, orden de features nuevas): F25 → F28 →
F27 → F26 → F24. Cada agente tiene su propia sesión de navegador aislada; este
paquete decide qué puede hacer en ella, quién la ve en vivo y qué queda en el
replay. Si hace falta un humano para gastar, leer o dejar un borrador lo sigue
decidiendo F1 (`agent.autonomia.politica.evaluar_politica`).

Este paquete es POLÍTICA PURA: no levanta máquinas, no navega, no persiste, no
graba y no está cableado a `agent/web_agent/`, `main.py` ni `brain.py`.

Flag DONA_COMPUTADORA_ENABLED=false por defecto.
"""

from agent.computadora.politica import (
    ACCION_BLOQUEAR,
    ACCION_PEDIR_APROBACION,
    ACCION_PERMITIR,
    NIVELES,
    TIPOS_BLOQUEADOS,
    TIPOS_PASO,
    ConfigComputadora,
    Decision,
    EstadoSesion,
    Paso,
    Validacion,
    clave_paso,
    computadora_habilitada,
    decidir_inicio,
    decidir_paso,
    describir_nivel,
    evento_replay,
    host_de_url,
    puede_ver_en_vivo,
    replay_vencido,
    validar_config,
    validar_dominio,
)

__all__ = [
    "ACCION_BLOQUEAR",
    "ACCION_PEDIR_APROBACION",
    "ACCION_PERMITIR",
    "NIVELES",
    "TIPOS_BLOQUEADOS",
    "TIPOS_PASO",
    "ConfigComputadora",
    "Decision",
    "EstadoSesion",
    "Paso",
    "Validacion",
    "clave_paso",
    "computadora_habilitada",
    "decidir_inicio",
    "decidir_paso",
    "describir_nivel",
    "evento_replay",
    "host_de_url",
    "puede_ver_en_vivo",
    "replay_vencido",
    "validar_config",
    "validar_dominio",
]
