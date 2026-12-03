"""Política de la computadora propia por agente (F24).

Qué decide: si un agente puede abrir su computadora (sesión de navegador
aislada), si cada paso dentro de ella se permite, pide aprobación humana o se
bloquea, quién puede verla en vivo y qué queda en el replay y por cuánto
tiempo. No levanta máquinas, no navega, no persiste, no graba y no está
cableado a `agent/web_agent/`, `main.py` ni `brain.py`. El cableado queda para
un PR aparte.

Base: `docs/ops/computer-use-operating-policy.md` (niveles observe → prepare →
act → critical, dominio acotado, datos externos no confiables, evidencia sin
PII).

La autonomía NO se decide aquí: este módulo delega en
`agent.autonomia.politica.evaluar_politica` (F1). La computadora solo aporta
sus propios límites; el "¿hace falta un humano?" de gasto, lectura y borrador
sigue siendo de F1 (flag apagado → humano).

Reglas propias de F24:

- Una computadora por agente y por sesión: un paso de otro agente se bloquea.
- Niveles en orden creciente: `observar` < `preparar` < `actuar`. El nivel
  máximo del agente lo fija una persona en su configuración; ningún paso lo
  sube. Por defecto, `observar`.
- Pasos de una lista cerrada (`TIPOS_PASO`). Lo que no esté, se bloquea.
- Pasos prohibidos siempre (`TIPOS_BLOQUEADOS`): pagar, comprar, borrar,
  iniciar sesión, aceptar términos, cambiar permisos, credenciales, billing o
  seguridad. No hay aprobación que los habilite desde la computadora.
- Pasos `actuar` (enviar formulario, publicar, subir archivo): siempre piden
  aprobación humana, aunque F1 esté en L4.
- Todo paso lleva la URL de la página en la que ocurre. Solo `https`, sin
  usuario/contraseña en la URL, sin puertos raros, sin IP ni hosts internos.
  Un host fuera de la lista del agente pide aprobación; uno inválido se
  bloquea. Así una redirección a otro dominio no pasa sin que nadie la vea.
- Un paso que propone el contenido de la página (`origen="pagina"`) se
  bloquea: es inyección de instrucciones, no una orden del usuario.
- Topes por sesión: minutos, páginas abiertas y pasos.
- Abrir la sesión es `gasto` (la máquina cuesta) y va por F1 con la
  cotización que calcule el backend. Los pasos dentro son `lectura` o
  `borrador` con costo 0: el costo ya se aprobó al abrir.
- Vista en vivo: solo el dueño del agente y solo lectura. Tomar el control es
  F33, no esto.
- Replay: guarda el host (no la URL completa, que puede llevar tokens en la
  query), el tipo de paso, la decisión y un texto redactado con
  `agent.logging_config.redactar_pii`. Vence a los `retencion_replay_dias`
  (30 por defecto, 90 como máximo); si una fecha no cuadra, se da por vencido
  y se borra.

Flag `DONA_COMPUTADORA_ENABLED` (apagado por defecto). Se lee en cada llamada,
sin cachear, para que `monkeypatch.setenv` funcione en los tests.
"""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from agent.autonomia.politica import evaluar_politica
from agent.logging_config import redactar_pii

_ENV_FLAG = "DONA_COMPUTADORA_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

NIVEL_OBSERVAR = "observar"
NIVEL_PREPARAR = "preparar"
NIVEL_ACTUAR = "actuar"
NIVELES: tuple[str, ...] = (NIVEL_OBSERVAR, NIVEL_PREPARAR, NIVEL_ACTUAR)

# Tipo de paso → nivel mínimo que hace falta para darlo.
TIPOS_PASO: dict[str, str] = {
    "abrir_url": NIVEL_OBSERVAR,
    "clic_navegacion": NIVEL_OBSERVAR,
    "desplazar": NIVEL_OBSERVAR,
    "leer_pantalla": NIVEL_OBSERVAR,
    "capturar_pantalla": NIVEL_OBSERVAR,
    "escribir_borrador": NIVEL_PREPARAR,
    "enviar_formulario": NIVEL_ACTUAR,
    "publicar": NIVEL_ACTUAR,
    "subir_archivo": NIVEL_ACTUAR,
}

# Prohibidos siempre desde la computadora (nivel crítico de la política de
# computer use). Se revisan antes que el nivel para que el motivo sea claro.
TIPOS_BLOQUEADOS: frozenset[str] = frozenset(
    {
        "pagar",
        "comprar",
        "borrar",
        "iniciar_sesion",
        "aceptar_terminos",
        "cambiar_permisos",
        "cambiar_credenciales",
        "cambiar_billing",
        "cambiar_seguridad",
    }
)

ORIGENES = frozenset({"agente", "usuario"})
ORIGEN_PAGINA = "pagina"

MINUTOS_DEFECTO = 15
MAX_MINUTOS_SESION = 60
PAGINAS_DEFECTO = 10
MAX_PAGINAS_SESION = 50
MAX_PASOS_SESION = 200
MAX_DOMINIOS = 20
RETENCION_REPLAY_DEFECTO = 30
MAX_RETENCION_REPLAY = 90
MAX_TEXTO_REPLAY = 500

# Sufijos de hosts que nunca son destino público.
_SUFIJOS_INTERNOS = (".local", ".internal", ".localhost", ".lan", ".home", ".corp")
_HOSTS_INTERNOS = frozenset({"localhost", "metadata.google.internal"})
# Etiquetas DNS en minúsculas ASCII. Sin comodines ni guiones bajos. Sin
# cuantificadores anidados (nada de ReDoS).
_ETIQUETA = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")

ACCION_PERMITIR = "permitir"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_BLOQUEAR = "bloquear"


def computadora_habilitada() -> bool:
    """Interruptor maestro. Apagado (default) → toda sesión y paso se bloquea."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ConfigComputadora:
    """Lo que una persona configuró para la computadora de un agente."""

    agente_id: str
    propietario: str
    nivel_maximo: str = NIVEL_OBSERVAR
    dominios_permitidos: tuple[str, ...] = ()
    max_minutos: int = MINUTOS_DEFECTO
    max_paginas: int = PAGINAS_DEFECTO
    retencion_replay_dias: int = RETENCION_REPLAY_DEFECTO


@dataclass(frozen=True)
class EstadoSesion:
    """Estado de una sesión abierta. Lo lleva el ejecutor, no este módulo."""

    sesion_id: str
    agente_id: str
    inicio: datetime
    pasos: int = 0
    paginas: int = 0


@dataclass(frozen=True)
class Paso:
    tipo: str
    url: str  # página en la que ocurre el paso (o destino, en abrir_url)
    origen: str = "agente"
    texto: str = ""  # lo que se escribe o se lee; solo va redactado al replay


@dataclass(frozen=True)
class Validacion:
    valida: bool
    razon: str


@dataclass(frozen=True)
class Decision:
    accion: str  # permitir | pedir_aprobacion | bloquear
    razon: str
    clave: str | None = None


_OK = Validacion(True, "ok")


def _es_entero(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _es_texto_no_vacio(valor) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def _con_zona(momento) -> bool:
    return isinstance(momento, datetime) and momento.utcoffset() is not None


def _bloquear(razon: str, clave: str | None = None) -> Decision:
    return Decision(ACCION_BLOQUEAR, razon, clave)


# ── Dominios y URLs ───────────────────────────────────────────────────────


def validar_dominio(host) -> Validacion:
    """Host exacto, público, ASCII en minúsculas. Sin comodines ni IPs."""
    if not isinstance(host, str) or not host:
        return Validacion(False, "dominio_vacio")
    if host != host.strip().lower() or not host.isascii():
        return Validacion(False, "dominio_no_normalizado")
    if len(host) > 253 or "*" in host:
        return Validacion(False, "dominio_invalido")
    try:
        ipaddress.ip_address(host.strip("[]"))
        return Validacion(False, "dominio_es_ip")
    except ValueError:
        pass
    if host in _HOSTS_INTERNOS or host.endswith(_SUFIJOS_INTERNOS):
        return Validacion(False, "dominio_interno")
    etiquetas = host.split(".")
    if len(etiquetas) < 2 or not all(_ETIQUETA.fullmatch(e) for e in etiquetas):
        return Validacion(False, "dominio_invalido")
    if etiquetas[-1].isdigit():
        return Validacion(False, "dominio_invalido")
    return _OK


def host_de_url(url) -> str | None:
    """Host de una URL `https` aceptable, o None si no lo es (fail-closed)."""
    if not isinstance(url, str) or not url or len(url) > 2048:
        return None
    if any(c.isspace() or ord(c) < 0x20 for c in url) or "\\" in url:
        return None
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:
        return None
    if partes.scheme != "https" or partes.username or partes.password:
        return None
    if puerto not in (None, 443):
        return None
    host = (partes.hostname or "").rstrip(".")
    if not validar_dominio(host).valida:
        return None
    return host


# ── Validación de la configuración ────────────────────────────────────────


def validar_config(config: ConfigComputadora) -> Validacion:
    """Fail-closed: devuelve el primer motivo de rechazo o `ok`."""
    if not isinstance(config, ConfigComputadora):
        return Validacion(False, "config_no_reconocida")
    if not _es_texto_no_vacio(config.agente_id):
        return Validacion(False, "agente_invalido")
    if not _es_texto_no_vacio(config.propietario):
        return Validacion(False, "propietario_invalido")
    if not isinstance(config.nivel_maximo, str) or config.nivel_maximo not in NIVELES:
        return Validacion(False, "nivel_invalido")

    dominios = config.dominios_permitidos
    if not isinstance(dominios, tuple) or len(dominios) > MAX_DOMINIOS:
        return Validacion(False, "dominios_invalidos")
    for dominio in dominios:
        if not validar_dominio(dominio).valida:
            return Validacion(False, "dominios_invalidos")
    if len(set(dominios)) != len(dominios):
        return Validacion(False, "dominios_repetidos")

    if not _es_entero(config.max_minutos) or not 1 <= config.max_minutos <= MAX_MINUTOS_SESION:
        return Validacion(False, "max_minutos_invalido")
    if not _es_entero(config.max_paginas) or not 1 <= config.max_paginas <= MAX_PAGINAS_SESION:
        return Validacion(False, "max_paginas_invalido")
    if not _es_entero(config.retencion_replay_dias) or not (
        1 <= config.retencion_replay_dias <= MAX_RETENCION_REPLAY
    ):
        return Validacion(False, "retencion_invalida")
    return _OK


# ── Abrir la sesión ───────────────────────────────────────────────────────


def decidir_inicio(
    *,
    config: ConfigComputadora,
    cotizacion_creditos: int,
    sesiones_activas_agente: int,
    config_autonomia=None,
    consumo_periodo_creditos: int = 0,
) -> Decision:
    """¿Puede el agente abrir su computadora?

    Orden: flag → config → una sesión por agente → cotización → F1 (gasto).
    """
    if not computadora_habilitada():
        return _bloquear("flag_apagado")
    v = validar_config(config)
    if not v.valida:
        return _bloquear(f"config_invalida:{v.razon}")
    if not _es_entero(sesiones_activas_agente) or sesiones_activas_agente < 0:
        return _bloquear("contador_invalido")
    if sesiones_activas_agente >= 1:
        return _bloquear("ya_tiene_sesion_activa")
    if not _es_entero(cotizacion_creditos) or cotizacion_creditos < 0:
        return _bloquear("cotizacion_invalida")

    politica = evaluar_politica(
        tipo_accion="computadora_sesion",
        cotizacion_creditos=cotizacion_creditos,
        config=config_autonomia,
        consumo_periodo_creditos=consumo_periodo_creditos,
        clase_accion="gasto",
    )
    if politica.requiere_humano:
        return Decision(ACCION_PEDIR_APROBACION, politica.razon)
    return Decision(ACCION_PERMITIR, politica.razon)


# ── Pasos dentro de la sesión ─────────────────────────────────────────────


def clave_paso(sesion_id: str, numero: int) -> str:
    """Clave idempotente del paso `numero` (0, 1, 2…) de una sesión."""
    return f"computadora:{sesion_id}:{numero}"


def decidir_paso(
    *,
    config: ConfigComputadora,
    sesion: EstadoSesion,
    paso: Paso,
    ahora: datetime,
    config_autonomia=None,
) -> Decision:
    """Decide si un paso se da, pide aprobación o se bloquea.

    Orden: flag → config → sesión (dueño, reloj, topes) → tipo → origen →
    nivel → URL/dominio → actuar (humano) → F1 (lectura/borrador, costo 0).
    Cualquier entrada que no cuadra bloquea.
    """
    if not computadora_habilitada():
        return _bloquear("flag_apagado")
    v = validar_config(config)
    if not v.valida:
        return _bloquear(f"config_invalida:{v.razon}")
    if not isinstance(sesion, EstadoSesion) or not _es_texto_no_vacio(sesion.sesion_id):
        return _bloquear("sesion_invalida")
    if sesion.agente_id != config.agente_id:
        return _bloquear("sesion_de_otro_agente")
    if not (_es_entero(sesion.pasos) and _es_entero(sesion.paginas)):
        return _bloquear("contador_invalido")
    if sesion.pasos < 0 or sesion.paginas < 0:
        return _bloquear("contador_invalido")

    clave = clave_paso(sesion.sesion_id, sesion.pasos)
    if not (_con_zona(ahora) and _con_zona(sesion.inicio)):
        return _bloquear("reloj_sin_zona", clave)
    if ahora < sesion.inicio:
        return _bloquear("reloj_invalido", clave)
    if ahora - sesion.inicio > timedelta(minutes=config.max_minutos):
        return _bloquear("tiempo_agotado", clave)
    if sesion.pasos >= MAX_PASOS_SESION:
        return _bloquear("tope_pasos", clave)

    if not isinstance(paso, Paso) or not isinstance(paso.tipo, str):
        return _bloquear("paso_invalido", clave)
    if paso.tipo in TIPOS_BLOQUEADOS:
        return _bloquear("tipo_prohibido", clave)
    if paso.tipo not in TIPOS_PASO:
        return _bloquear("tipo_desconocido", clave)
    if paso.origen == ORIGEN_PAGINA:
        return _bloquear("instruccion_de_pagina", clave)
    if not isinstance(paso.origen, str) or paso.origen not in ORIGENES:
        return _bloquear("origen_desconocido", clave)

    nivel_paso = TIPOS_PASO[paso.tipo]
    if NIVELES.index(nivel_paso) > NIVELES.index(config.nivel_maximo):
        return _bloquear("supera_nivel", clave)

    host = host_de_url(paso.url)
    if host is None:
        return _bloquear("url_invalida", clave)
    if paso.tipo == "abrir_url" and sesion.paginas >= config.max_paginas:
        return _bloquear("tope_paginas", clave)
    if host not in config.dominios_permitidos:
        return Decision(ACCION_PEDIR_APROBACION, "dominio_fuera_de_lista", clave)

    if nivel_paso == NIVEL_ACTUAR:
        return Decision(ACCION_PEDIR_APROBACION, "efecto_externo", clave)

    politica = evaluar_politica(
        tipo_accion="computadora_paso",
        cotizacion_creditos=0,
        config=config_autonomia,
        clase_accion="lectura" if nivel_paso == NIVEL_OBSERVAR else "borrador",
    )
    if politica.requiere_humano:
        return Decision(ACCION_PEDIR_APROBACION, politica.razon, clave)
    return Decision(ACCION_PERMITIR, politica.razon, clave)


# ── Vista en vivo ─────────────────────────────────────────────────────────


def puede_ver_en_vivo(*, config: ConfigComputadora, solicitante) -> bool:
    """Solo el dueño del agente ve la sesión en vivo, y solo para mirar."""
    if not computadora_habilitada() or not validar_config(config).valida:
        return False
    return _es_texto_no_vacio(solicitante) and solicitante == config.propietario


# ── Replay ────────────────────────────────────────────────────────────────


def evento_replay(*, paso: Paso, decision: Decision, momento: datetime) -> dict:
    """Evento de replay sin PII: host en vez de URL y texto redactado."""
    texto = paso.texto if isinstance(paso.texto, str) else ""
    texto = redactar_pii(texto[: MAX_TEXTO_REPLAY * 2])[:MAX_TEXTO_REPLAY]
    return {
        "momento": momento.isoformat() if _con_zona(momento) else None,
        "clave": decision.clave,
        "tipo": paso.tipo if isinstance(paso.tipo, str) else None,
        "host": host_de_url(paso.url),
        "accion": decision.accion,
        "razon": decision.razon,
        "texto": texto,
    }


def replay_vencido(*, creado_en, ahora, retencion_dias) -> bool:
    """True si el replay ya debe borrarse. Ante cualquier duda, True."""
    if not (_con_zona(creado_en) and _con_zona(ahora)):
        return True
    if not _es_entero(retencion_dias) or not 1 <= retencion_dias <= MAX_RETENCION_REPLAY:
        return True
    if creado_en > ahora:
        return True
    return ahora - creado_en >= timedelta(days=retencion_dias)


def describir_nivel(nivel: str) -> str:
    """Copy para la pantalla de configuración de la computadora del agente."""
    if not isinstance(nivel, str):
        return "Nivel no reconocido."
    return {
        NIVEL_OBSERVAR: "Solo mira: abre páginas, lee y toma capturas.",
        NIVEL_PREPARAR: "Mira y deja borradores en formularios, sin enviarlos.",
        NIVEL_ACTUAR: "Puede enviar o publicar, siempre con tu aprobación en cada paso.",
    }.get(nivel, "Nivel no reconocido.")
