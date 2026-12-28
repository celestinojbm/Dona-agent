"""Política de toma de control del navegador del agente (F33).

Qué decide: quién maneja el navegador en cada momento (el agente, la persona o
nadie), cómo pasa de unas manos a otras y qué puede hacer el agente después.
No mueve el navegador, no transmite pantalla, no persiste, no borra cookies y
no está cableado a `agent/web_agent/`, `main.py` ni `brain.py`. El cableado
queda para un PR aparte, cuando exista la computadora del agente (F24).

Reglas:

- Un solo conductor a la vez: `agente`, `humano` o `nadie` (en pausa).
- Solo el dueño toma, pausa o devuelve el control. Tomarlo es inmediato y no
  necesita permiso del agente. Pausar funciona también con el flag apagado:
  frenar al agente nunca se bloquea.
- Cada cambio de manos sube `turno`. Todo paso del agente y toda aprobación
  llevan el turno en que nacieron; si ya no es el vigente, no valen. Así un
  paso que estaba en camino no se ejecuta encima de la persona, y un "sí" dado
  antes no autoriza sobre una página que la persona ya cambió.
- El control humano vence: 5 minutos sin actividad, 30 en total. Al vencer
  queda en pausa; NUNCA vuelve solo al agente. Solo el dueño lo devuelve.
- Mientras maneja la persona, y hasta que devuelve el control, no se captura
  pantalla ni replay: puede estar escribiendo contraseñas, códigos o tarjetas.
- Si la persona tuvo el control, al devolverlo el agente no hereda las
  sesiones que haya iniciado, salvo que lo pida (`conservar_sesion=True`). Por
  defecto queda pendiente `limpiar_sesion` y el agente no da ningún paso hasta
  que el ejecutor confirme la limpieza.
- Al volver, el agente relee la página antes de actuar (`releer_pagina`): lo
  que sabía de ella puede ser falso. Confirmar la relectura también sube
  `turno`: un paso o una aprobación propuestos antes de releer no valen después.
- Devolver el control no sube niveles ni aprueba nada: cada paso sigue pasando
  por F1 y por los límites de la computadora. Un `permitido` de aquí solo dice
  que el navegador es del agente en ese momento.

Quien lo cablee debe guardar cada estado nuevo de forma atómica, comparando el
`turno` anterior, y consultar `puede_dar_paso_agente` justo antes de ejecutar.

Flag `DONA_CONTROL_NAVEGADOR_ENABLED` (apagado por defecto), leído en cada
llamada. Apagado: no se pide, toma, renueva ni devuelve el control. Las
consultas miran el estado y no el flag, para que apagarlo a mitad de una toma
no le entregue el navegador al agente.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

_ENV_FLAG = "DONA_CONTROL_NAVEGADOR_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

CONDUCTOR_AGENTE = "agente"
CONDUCTOR_HUMANO = "humano"
CONDUCTOR_NADIE = "nadie"
CONDUCTORES = frozenset({CONDUCTOR_AGENTE, CONDUCTOR_HUMANO, CONDUCTOR_NADIE})

PENDIENTE_LIMPIAR_SESION = "limpiar_sesion"
PENDIENTE_RELEER_PAGINA = "releer_pagina"
PENDIENTES = frozenset({PENDIENTE_LIMPIAR_SESION, PENDIENTE_RELEER_PAGINA})

# Motivos por los que el agente pide ayuda → texto para la app. Lista cerrada:
# un texto libre del agente podría venir de la página (inyección).
MOTIVOS_AYUDA: dict[str, str] = {
    "inicio_sesion": "Hay que iniciar sesión.",
    "verificacion": "La página pide una verificación o un código.",
    "pago": "El siguiente paso es un pago.",
    "terminos": "Hay que aceptar términos o condiciones.",
    "duda": "Dona no está segura de cómo seguir.",
}

INACTIVIDAD_MAXIMA = timedelta(minutes=5)
DURACION_MAXIMA = timedelta(minutes=30)


def control_navegador_habilitado() -> bool:
    """Interruptor maestro (apagado por defecto)."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Control:
    """Quién maneja el navegador de una sesión. Lo guarda quien la ejecuta."""

    sesion_id: str
    propietario: str
    conductor: str = CONDUCTOR_AGENTE
    turno: int = 0
    desde: datetime | None = None  # inicio de la toma humana
    vence_en: datetime | None = None  # fin de la toma humana si no se renueva
    motivo: str | None = None  # por qué pidió ayuda el agente
    tocado_por_humano: bool = False  # hubo toma humana desde el último turno del agente
    pendientes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Resultado:
    """`control` es el estado a guardar; si `ok` es False, es el mismo de antes."""

    ok: bool
    razon: str
    control: Control


@dataclass(frozen=True)
class Permiso:
    permitido: bool
    razon: str


def _es_texto(valor) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def _es_turno(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _con_zona(momento) -> bool:
    return isinstance(momento, datetime) and momento.utcoffset() is not None


def _utc(momento: datetime) -> datetime:
    """Con dos fechas en la misma zona local, Python compara y suma la hora del
    reloj e ignora el cambio de hora: una toma vencida podría volver a contar."""
    return momento.astimezone(UTC)


def control_valido(control) -> bool:
    """Fail-closed: un estado guardado que no cuadra no autoriza a nadie."""
    if not isinstance(control, Control):
        return False
    if not (_es_texto(control.sesion_id) and _es_texto(control.propietario)):
        return False
    if not isinstance(control.conductor, str) or control.conductor not in CONDUCTORES:
        return False
    if not _es_turno(control.turno) or not isinstance(control.tocado_por_humano, bool):
        return False
    if not isinstance(control.pendientes, frozenset) or not control.pendientes <= PENDIENTES:
        return False
    if control.motivo is not None and (
        not isinstance(control.motivo, str) or control.motivo not in MOTIVOS_AYUDA
    ):
        return False
    if control.conductor == CONDUCTOR_HUMANO:
        if not (
            control.tocado_por_humano
            and _con_zona(control.desde)
            and _con_zona(control.vence_en)
        ):
            return False
        return timedelta(0) < _utc(control.vence_en) - _utc(control.desde) <= DURACION_MAXIMA
    if control.desde is not None or control.vence_en is not None:
        return False
    # El agente nunca maneja con una toma humana sin cerrar.
    return not (control.conductor == CONDUCTOR_AGENTE and control.tocado_por_humano)


def _toma_vigente(control: Control, ahora) -> bool:
    """True si la persona tiene el control y no ha vencido."""
    return (
        control.conductor == CONDUCTOR_HUMANO
        and _con_zona(ahora)
        and _utc(control.desde) <= _utc(ahora) < _utc(control.vence_en)
    )


def conductor_efectivo(control, ahora) -> str:
    """Quién maneja ahora. Una toma vencida o un estado roto es `nadie`."""
    if not control_valido(control):
        return CONDUCTOR_NADIE
    if control.conductor == CONDUCTOR_HUMANO and not _toma_vigente(control, ahora):
        return CONDUCTOR_NADIE
    return control.conductor


# ── Cambios de manos ──────────────────────────────────────────────────────


def _motivo_rechazo(control, *, solicitante=None, exigir_dueno=True, exigir_flag=True):
    if exigir_flag and not control_navegador_habilitado():
        return "flag_apagado"
    if not control_valido(control):
        return "control_invalido"
    if exigir_dueno and solicitante != control.propietario:
        return "no_es_el_dueno"
    return None


def pedir_ayuda(control: Control, *, turno: int, motivo: str) -> Resultado:
    """El agente suelta el navegador y pide que siga una persona."""
    rechazo = _motivo_rechazo(control, exigir_dueno=False)
    if rechazo:
        return Resultado(False, rechazo, control)
    if control.conductor != CONDUCTOR_AGENTE:
        return Resultado(False, "no_maneja_el_agente", control)
    if not _es_turno(turno) or turno != control.turno:
        return Resultado(False, "turno_vencido", control)
    if not isinstance(motivo, str) or motivo not in MOTIVOS_AYUDA:
        return Resultado(False, "motivo_desconocido", control)
    nuevo = replace(
        control, conductor=CONDUCTOR_NADIE, turno=control.turno + 1, motivo=motivo
    )
    return Resultado(True, "ayuda_pedida", nuevo)


def tomar_control(control: Control, *, solicitante: str, ahora: datetime) -> Resultado:
    """El dueño toma el navegador. Inmediato, maneje quien maneje.

    No exige turno: la persona siempre gana. Repetirlo con la toma vigente (doble
    clic, otra pestaña) no cambia nada ni alarga el plazo.
    """
    rechazo = _motivo_rechazo(control, solicitante=solicitante)
    if rechazo:
        return Resultado(False, rechazo, control)
    if not _con_zona(ahora):
        return Resultado(False, "reloj_sin_zona", control)
    if _toma_vigente(control, ahora):
        return Resultado(True, "ya_tenia_el_control", control)
    ahora = _utc(ahora)
    nuevo = replace(
        control,
        conductor=CONDUCTOR_HUMANO,
        turno=control.turno + 1,
        desde=ahora,
        vence_en=ahora + INACTIVIDAD_MAXIMA,
        tocado_por_humano=True,
    )
    return Resultado(True, "control_tomado", nuevo)


def renovar_control(
    control: Control, *, solicitante: str, turno: int, ahora: datetime
) -> Resultado:
    """Actividad de la persona: alarga la toma sin pasar de `DURACION_MAXIMA`."""
    rechazo = _motivo_rechazo(control, solicitante=solicitante)
    if rechazo:
        return Resultado(False, rechazo, control)
    permiso = puede_actuar_humano(control, solicitante=solicitante, turno=turno, ahora=ahora)
    if not permiso.permitido:
        return Resultado(False, permiso.razon, control)
    # `max`: una señal que llega tarde no acorta el plazo ya concedido.
    tope = _utc(control.desde) + DURACION_MAXIMA
    vence_en = min(max(_utc(control.vence_en), _utc(ahora) + INACTIVIDAD_MAXIMA), tope)
    return Resultado(True, "control_renovado", replace(control, vence_en=vence_en))


def pausar(control: Control, *, solicitante: str) -> Resultado:
    """El dueño frena la sesión: no maneja nadie. Funciona con el flag apagado."""
    rechazo = _motivo_rechazo(control, solicitante=solicitante, exigir_flag=False)
    if rechazo:
        return Resultado(False, rechazo, control)
    if control.conductor == CONDUCTOR_NADIE:
        return Resultado(True, "ya_en_pausa", control)
    nuevo = replace(
        control,
        conductor=CONDUCTOR_NADIE,
        turno=control.turno + 1,
        desde=None,
        vence_en=None,
        motivo=None,
    )
    return Resultado(True, "en_pausa", nuevo)


def devolver_control(
    control: Control, *, solicitante: str, turno: int, conservar_sesion: bool = False
) -> Resultado:
    """El dueño le devuelve el navegador al agente.

    Vale también con la toma vencida o en pausa: es una orden explícita. Exige
    el turno que la persona vio, para que un botón viejo no devuelva una toma
    posterior. `conservar_sesion` solo cuenta si es exactamente `True`.
    """
    rechazo = _motivo_rechazo(control, solicitante=solicitante)
    if rechazo:
        return Resultado(False, rechazo, control)
    if control.conductor == CONDUCTOR_AGENTE:
        return Resultado(False, "ya_maneja_el_agente", control)
    if not _es_turno(turno) or turno != control.turno:
        return Resultado(False, "turno_vencido", control)

    # Se parte de lo que ya estaba pendiente: una limpieza sin confirmar no se
    # pierde por pausar y reanudar. Conservar la sesión sí la descarta.
    pendientes = set(control.pendientes) | {PENDIENTE_RELEER_PAGINA}
    if conservar_sesion is True:
        pendientes.discard(PENDIENTE_LIMPIAR_SESION)
    elif control.tocado_por_humano:
        pendientes.add(PENDIENTE_LIMPIAR_SESION)
    nuevo = replace(
        control,
        conductor=CONDUCTOR_AGENTE,
        turno=control.turno + 1,
        desde=None,
        vence_en=None,
        motivo=None,
        tocado_por_humano=False,
        pendientes=frozenset(pendientes),
    )
    return Resultado(True, "control_devuelto", nuevo)


def completar_pendiente(control: Control, *, turno: int, pendiente: str) -> Resultado:
    """El ejecutor confirma que limpió la sesión o que el agente releyó la página.

    La limpieza va primero: releer antes mostraría la sesión de la persona. No
    depende del flag: solo registra algo que ya ocurrió. Releer abre un turno
    nuevo: el agente debe seguir con el `turno` del estado devuelto.
    """
    if not control_valido(control):
        return Resultado(False, "control_invalido", control)
    if control.conductor != CONDUCTOR_AGENTE:
        return Resultado(False, "no_maneja_el_agente", control)
    if not _es_turno(turno) or turno != control.turno:
        return Resultado(False, "turno_vencido", control)
    if not isinstance(pendiente, str) or pendiente not in control.pendientes:
        return Resultado(False, "no_estaba_pendiente", control)
    if pendiente != PENDIENTE_LIMPIAR_SESION and PENDIENTE_LIMPIAR_SESION in control.pendientes:
        return Resultado(False, "falta_limpiar_sesion", control)
    turno_nuevo = control.turno + 1 if pendiente == PENDIENTE_RELEER_PAGINA else control.turno
    nuevo = replace(control, turno=turno_nuevo, pendientes=control.pendientes - {pendiente})
    return Resultado(True, "pendiente_completado", nuevo)


# ── Consultas ─────────────────────────────────────────────────────────────


def puede_dar_paso_agente(control: Control, *, turno: int, solo_lectura: bool) -> Permiso:
    """¿El navegador es del agente para este paso? No sustituye a F1 ni a F24.

    `turno` es el que el agente tenía al proponer el paso.
    """
    if not control_valido(control):
        return Permiso(False, "control_invalido")
    if control.conductor != CONDUCTOR_AGENTE:
        return Permiso(False, "no_maneja_el_agente")
    if not _es_turno(turno) or turno != control.turno:
        return Permiso(False, "turno_vencido")
    if PENDIENTE_LIMPIAR_SESION in control.pendientes:
        return Permiso(False, "falta_limpiar_sesion")
    if PENDIENTE_RELEER_PAGINA in control.pendientes and solo_lectura is not True:
        return Permiso(False, "falta_releer_pagina")
    return Permiso(True, "maneja_el_agente")


def puede_actuar_humano(
    control: Control, *, solicitante: str, turno: int, ahora: datetime
) -> Permiso:
    """¿Se acepta el clic o la tecla de esta persona?"""
    if not control_valido(control):
        return Permiso(False, "control_invalido")
    if solicitante != control.propietario:
        return Permiso(False, "no_es_el_dueno")
    if control.conductor != CONDUCTOR_HUMANO:
        return Permiso(False, "no_tiene_el_control")
    if not _es_turno(turno) or turno != control.turno:
        return Permiso(False, "turno_vencido")
    if not _toma_vigente(control, ahora):
        return Permiso(False, "toma_vencida")
    return Permiso(True, "maneja_la_persona")


def aprobacion_vigente(control: Control, *, turno_aprobacion: int) -> bool:
    """Una aprobación solo vale en el turno del agente en que se pidió."""
    return (
        control_valido(control)
        and control.conductor == CONDUCTOR_AGENTE
        and _es_turno(turno_aprobacion)
        and turno_aprobacion == control.turno
    )


def captura_permitida(control: Control) -> bool:
    """¿Se puede guardar pantalla o texto de la página en el replay?

    No mientras maneje la persona, ni después de su toma (aunque venza) hasta
    que devuelva el control y se limpie la sesión que no quiso conservar.
    """
    return (
        control_valido(control)
        and not control.tocado_por_humano
        and PENDIENTE_LIMPIAR_SESION not in control.pendientes
    )


# ── Registro y textos ─────────────────────────────────────────────────────


def evento_control(*, antes: Control, resultado: Resultado, momento: datetime) -> dict:
    """Evento para el replay: quién maneja y desde qué turno.

    No lleva al dueño (suele ser un teléfono), ni URL, ni nada de lo que la
    persona hizo mientras manejaba.
    """
    despues = resultado.control
    segundos = None
    if (
        control_valido(antes)
        and antes.conductor == CONDUCTOR_HUMANO
        and control_valido(despues)
        and despues.turno != antes.turno
        and _con_zona(momento)
        and _utc(momento) >= _utc(antes.desde)
    ):
        # Si la toma ya había vencido, cuenta hasta el vencimiento.
        fin = min(_utc(momento), _utc(antes.vence_en))
        segundos = int((fin - _utc(antes.desde)).total_seconds())
    valido = control_valido(despues)
    return {
        "momento": momento.isoformat() if _con_zona(momento) else None,
        "sesion_id": despues.sesion_id if valido else None,
        "ok": resultado.ok,
        "razon": resultado.razon,
        "conductor": despues.conductor if valido else CONDUCTOR_NADIE,
        "turno": despues.turno if valido else None,
        "segundos_control_humano": segundos,
    }


def describir_control(control: Control, ahora: datetime) -> str:
    """Texto de estado para la app."""
    conductor = conductor_efectivo(control, ahora)
    if conductor == CONDUCTOR_HUMANO:
        return "Tienes el control. Dona no actúa ni graba la pantalla hasta que se lo devuelvas."
    if conductor == CONDUCTOR_AGENTE:
        if PENDIENTE_LIMPIAR_SESION in control.pendientes:
            return "Dona está cerrando las sesiones que abriste antes de seguir."
        if PENDIENTE_RELEER_PAGINA in control.pendientes:
            return "Dona está releyendo la página antes de seguir."
        return "Dona maneja el navegador. Puedes tomar el control cuando quieras."
    if not control_valido(control):
        return "El navegador está en pausa por un error de estado. Cierra la sesión y abre otra."
    if control.conductor == CONDUCTOR_HUMANO:
        return "Tu control venció y el navegador quedó en pausa. Tómalo de nuevo o devuélvelo."
    if control.motivo:
        return f"Dona necesita tu ayuda. {MOTIVOS_AYUDA[control.motivo]} Toma el control para seguir."
    return "El navegador está en pausa. Toma el control o devuélvelo a Dona."
