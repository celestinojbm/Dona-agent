"""Política de rutinas programadas y disparadores (F25).

Qué decide: si una rutina es válida, cuándo le toca correr y, cuando le toca,
si se ejecuta sola, si pide aprobación humana o si se omite (y por qué). No
programa nada, no persiste, no ejecuta y no está cableada a ningún scheduler.
El cableado (APScheduler en `agent/scheduler.py`, tabla de rutinas, ejecutor)
queda para un PR aparte.

La autonomía NO se decide aquí: este módulo delega en
`agent.autonomia.politica.evaluar_politica` (F1). Una rutina solo aporta el
"cuándo"; el "¿hace falta un humano?" es siempre de F1, con las mismas reglas
(flag apagado → humano; envíos y destructivas → humano; L1–L4 para gasto).

Reglas propias de F25:

- Disparadores programados con granularidad mínima diaria (diaria, semanal,
  mensual). No hay "cada N minutos": cierra el riesgo de rutinas desbocadas.
- Disparadores de evento solo de una lista cerrada (`EVENTOS`), con tope de
  disparos por día por rutina.
- Validación fail-closed: un campo que sobra o no cuadra con el tipo invalida
  la rutina entera.
- Sin recuperación en lote: si el proceso estuvo caído y el horario pasó hace
  más de `TOLERANCIA_RETRASO`, ese horario se omite (no se ejecutan de golpe
  todas las corridas perdidas).
- Idempotencia por clave de disparo (`rutina:<id>:<slot UTC>` o
  `rutina:<id>:evento:<evento_id>`). Un horario que no corresponde al
  disparador se rechaza, así no se fabrican claves nuevas para repetir.
- Una rutina nunca toca permisos, autonomía ni credenciales.
- Una rutina de clase `lectura` o `borrador` no puede costar créditos: F1 las
  auto-ejecuta sin mirar cotización ni tope diario, así que una con costo
  saltaría el tope. Si cuesta, es `gasto`.
- Tras `MAX_FALLOS_CONSECUTIVOS` fallos seguidos la rutina se pausa sola.

Horario de verano (zona IANA del usuario):
- Hora que no existe (adelanto de reloj, p. ej. 02:30 en marzo en Nueva York):
  corre con el desfase anterior al cambio, es decir, a las 03:30.
- Hora que existe dos veces (atraso de reloj): corre en la primera.

Día del mes que no existe (31 en abril, 29–31 en febrero): corre el último día
de ese mes.

Flag `DONA_RUTINAS_ENABLED` (apagado por defecto). Se lee en cada llamada, sin
cachear, para que `monkeypatch.setenv` funcione en los tests.
"""

from __future__ import annotations

import calendar
import os
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent.autonomia.politica import (
    CLASES_SEGURAS_AUTO,
    ZONA_PERIODO_DEFECTO,
    DecisionPolitica,
    evaluar_politica,
)

_ENV_FLAG = "DONA_RUTINAS_ENABLED"
# Igual que el resto de flags DONA_*: `1`/`true`/`yes`/`on`, sin distinguir
# mayúsculas (tras strip). Ausente, vacío u otro valor → apagado.
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

TIPO_PROGRAMADO = "programado"
TIPO_EVENTO = "evento"

FRECUENCIAS = frozenset({"diaria", "semanal", "mensual"})

# Eventos admitidos y su copy. Lista cerrada: lo que no esté aquí se rechaza.
# El contenido del evento (correo, payload del webhook) es dato externo y debe
# pasar por el sanitizador de brain.py antes de llegar a un prompt; eso es del
# ejecutor, no de esta política.
EVENTOS: dict[str, str] = {
    "correo_nuevo": "Cuando llegue un correo nuevo",
    "webhook_entrante": "Cuando llegue un aviso de una integración (Zapier, Make o n8n)",
    "cita_proxima": "Antes de cada cita del calendario",
}

CLASES_ACCION = frozenset({"lectura", "borrador", "gasto", "envio"})

# Una rutina nunca puede cambiar permisos, autonomía ni credenciales: no hay
# flujo de aprobación que lo haga aceptable de forma desatendida.
TIPOS_PROHIBIDOS_EN_RUTINA = frozenset({"permisos", "autonomia", "credenciales"})

ZONA_DEFECTO = ZONA_PERIODO_DEFECTO
MAX_RUTINAS_ACTIVAS = 20
MAX_FALLOS_CONSECUTIVOS = 3
MAX_DISPAROS_EVENTO_DIA = 20
TOLERANCIA_RETRASO = timedelta(minutes=30)
# Tope de días que se recorren buscando la próxima ejecución. Con frecuencias
# diaria/semanal/mensual siempre hay coincidencia en ≤ 31 días; el margen solo
# evita un bucle sin fin si algo se rompe.
_HORIZONTE_DIAS = 400

_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

# Acciones de `DecisionDisparo.accion`.
ACCION_EJECUTAR = "ejecutar"
ACCION_PEDIR_APROBACION = "pedir_aprobacion"
ACCION_OMITIR = "omitir"


def rutinas_habilitadas() -> bool:
    """Interruptor maestro. Apagado (default) → ninguna rutina se dispara."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Disparador:
    """Cuándo corre una rutina.

    - `programado`: `frecuencia` + `hora`/`minuto` locales en `zona`.
      `semanal` exige `dias_semana` (0 = lunes … 6 = domingo); `mensual` exige
      `dia_mes` (1–31). Los campos que no tocan deben quedar vacíos.
    - `evento`: solo `evento` (clave de `EVENTOS`).
    """

    tipo: str
    frecuencia: str | None = None
    hora: int | None = None
    minuto: int = 0
    dias_semana: tuple[int, ...] = ()
    dia_mes: int | None = None
    zona: str = ZONA_DEFECTO
    evento: str | None = None


@dataclass(frozen=True)
class Rutina:
    id: str
    disparador: Disparador
    tipo_accion: str
    clase_accion: str = "gasto"
    cotizacion_creditos: int = 0
    activa: bool = True
    fallos_consecutivos: int = 0


@dataclass(frozen=True)
class Validacion:
    valida: bool
    razon: str  # "ok" o el primer motivo de rechazo


@dataclass(frozen=True)
class DecisionDisparo:
    accion: str  # ejecutar | pedir_aprobacion | omitir
    razon: str
    clave: str | None = None
    notificar: bool = False  # L3 de F1: ejecuta y avisa


_OK = Validacion(True, "ok")


def _es_entero(valor) -> bool:
    # bool es subclase de int: True no es una hora válida.
    return isinstance(valor, int) and not isinstance(valor, bool)


def _es_texto(valor) -> bool:
    # Los `in` sobre sets/dicts lanzan TypeError con valores no hasheables
    # (p. ej. una lista leída de JSON). Se filtra antes para seguir fail-closed.
    return isinstance(valor, str)


def _zona(nombre) -> ZoneInfo | None:
    if not isinstance(nombre, str) or not nombre.strip():
        return None
    try:
        return ZoneInfo(nombre)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        # OSError: "America" es un directorio de tzdata (IsADirectoryError).
        return None


# ── Validación ────────────────────────────────────────────────────────────


def validar_disparador(d: Disparador) -> Validacion:
    """Fail-closed: devuelve el primer motivo de rechazo o `ok`."""
    if not isinstance(d, Disparador):
        return Validacion(False, "disparador_no_reconocido")

    if d.tipo == TIPO_EVENTO:
        if not _es_texto(d.evento) or d.evento not in EVENTOS:
            return Validacion(False, "evento_desconocido")
        if (
            d.frecuencia is not None
            or d.hora is not None
            or d.minuto != 0
            or d.dias_semana
            or d.dia_mes is not None
        ):
            return Validacion(False, "campos_inconsistentes")
        # La zona marca el "día" del tope de disparos por evento.
        if _zona(d.zona) is None:
            return Validacion(False, "zona_invalida")
        return _OK

    if d.tipo != TIPO_PROGRAMADO:
        return Validacion(False, "tipo_desconocido")
    if d.evento is not None:
        return Validacion(False, "campos_inconsistentes")
    if not _es_texto(d.frecuencia) or d.frecuencia not in FRECUENCIAS:
        return Validacion(False, "frecuencia_desconocida")
    if not _es_entero(d.hora) or not 0 <= d.hora <= 23:
        return Validacion(False, "hora_invalida")
    if not _es_entero(d.minuto) or not 0 <= d.minuto <= 59:
        return Validacion(False, "minuto_invalido")
    if _zona(d.zona) is None:
        return Validacion(False, "zona_invalida")

    if d.frecuencia == "semanal":
        dias = d.dias_semana
        if (
            not isinstance(dias, tuple)
            or not dias
            or not all(_es_entero(x) and 0 <= x <= 6 for x in dias)
            or len(set(dias)) != len(dias)
        ):
            return Validacion(False, "dias_semana_invalidos")
    elif d.dias_semana:
        return Validacion(False, "campos_inconsistentes")

    if d.frecuencia == "mensual":
        if not _es_entero(d.dia_mes) or not 1 <= d.dia_mes <= 31:
            return Validacion(False, "dia_mes_invalido")
    elif d.dia_mes is not None:
        return Validacion(False, "campos_inconsistentes")

    return _OK


def validar_rutina(r: Rutina) -> Validacion:
    if not isinstance(r, Rutina):
        return Validacion(False, "rutina_no_reconocida")
    if not isinstance(r.id, str) or not r.id.strip() or ":" in r.id:
        # ":" separa los campos de la clave de disparo.
        return Validacion(False, "id_invalido")
    if not isinstance(r.tipo_accion, str) or not r.tipo_accion.strip():
        return Validacion(False, "tipo_accion_invalido")
    if r.tipo_accion in TIPOS_PROHIBIDOS_EN_RUTINA:
        return Validacion(False, "tipo_no_permitido_en_rutina")
    if not _es_texto(r.clase_accion) or r.clase_accion not in CLASES_ACCION:
        return Validacion(False, "clase_accion_desconocida")
    if not _es_entero(r.cotizacion_creditos) or r.cotizacion_creditos < 0:
        return Validacion(False, "cotizacion_invalida")
    if r.clase_accion in CLASES_SEGURAS_AUTO and r.cotizacion_creditos > 0:
        return Validacion(False, "clase_sin_gasto_con_costo")
    if not _es_entero(r.fallos_consecutivos) or r.fallos_consecutivos < 0:
        return Validacion(False, "fallos_invalidos")
    if not isinstance(r.activa, bool):
        return Validacion(False, "activa_invalida")
    return validar_disparador(r.disparador)


def puede_crear_rutina(activas_actuales: int) -> bool:
    """Tope de rutinas activas por usuario. Entrada rara → no (fail-closed)."""
    if not _es_entero(activas_actuales) or activas_actuales < 0:
        return False
    return activas_actuales < MAX_RUTINAS_ACTIVAS


# ── Calendario ────────────────────────────────────────────────────────────


def _coincide(d: Disparador, dia: date) -> bool:
    if d.frecuencia == "diaria":
        return True
    if d.frecuencia == "semanal":
        return dia.weekday() in d.dias_semana
    ultimo = calendar.monthrange(dia.year, dia.month)[1]
    return dia.day == min(d.dia_mes, ultimo)


def proxima_ejecucion(d: Disparador, despues_de: datetime) -> datetime:
    """Próximo horario (UTC) estrictamente posterior a `despues_de`.

    `despues_de` debe tener zona horaria. Lanza `ValueError` si el disparador
    no es programado o no es válido: no se calcula nada sobre algo inválido.
    """
    if despues_de.tzinfo is None or despues_de.utcoffset() is None:
        raise ValueError("despues_de debe tener zona horaria")
    v = validar_disparador(d)
    if not v.valida:
        raise ValueError(f"disparador inválido: {v.razon}")
    if d.tipo != TIPO_PROGRAMADO:
        raise ValueError("un disparador de evento no tiene horario")

    zona = ZoneInfo(d.zona)
    # Se arranca un día antes: un horario local de "ayer" puede caer después
    # de `despues_de` en UTC si la zona va por detrás.
    dia = despues_de.astimezone(zona).date() - timedelta(days=1)
    for _ in range(_HORIZONTE_DIAS):
        if _coincide(d, dia):
            # fold=0: hora inexistente → desfase previo al cambio (corre una
            # hora más tarde); hora repetida → primera ocurrencia.
            local = datetime(dia.year, dia.month, dia.day, d.hora, d.minuto, tzinfo=zona)
            candidato = local.astimezone(UTC)
            if candidato > despues_de:
                return candidato
        dia += timedelta(days=1)
    raise ValueError("sin próxima ejecución en el horizonte")  # pragma: no cover


def clave_disparo(rutina_id: str, slot: datetime) -> str:
    """Clave idempotente de un horario programado (minuto UTC)."""
    if slot.tzinfo is None or slot.utcoffset() is None:
        raise ValueError("slot debe tener zona horaria")
    return f"rutina:{rutina_id}:{slot.astimezone(UTC).strftime('%Y-%m-%dT%H:%MZ')}"


def clave_disparo_evento(rutina_id: str, evento_id: str) -> str:
    """Clave idempotente de un disparo por evento (reentrega = misma clave)."""
    return f"rutina:{rutina_id}:evento:{evento_id}"


# ── Decisión ──────────────────────────────────────────────────────────────


def _omitir(razon: str, clave: str | None = None) -> DecisionDisparo:
    return DecisionDisparo(ACCION_OMITIR, razon, clave)


def decidir_disparo(
    *,
    rutina: Rutina,
    ahora: datetime,
    claves_ya_disparadas=frozenset(),
    slot: datetime | None = None,
    evento_id: str | None = None,
    disparos_evento_hoy: int = 0,
    config_autonomia=None,
    consumo_periodo_creditos: int = 0,
    destinatario_autorizado: bool = True,
) -> DecisionDisparo:
    """Decide qué hacer cuando a una rutina le toca correr.

    Orden: flag → validez → pausa → fallos → horario/evento → idempotencia →
    F1. Cualquier entrada que no cuadra omite (nunca ejecuta por defecto).
    """
    if not rutinas_habilitadas():
        return _omitir("flag_apagado")

    v = validar_rutina(rutina)
    if not v.valida:
        return _omitir(f"rutina_invalida:{v.razon}")
    if not rutina.activa:
        return _omitir("rutina_pausada")
    if rutina.fallos_consecutivos >= MAX_FALLOS_CONSECUTIVOS:
        return _omitir("pausada_por_fallos")
    if ahora.tzinfo is None or ahora.utcoffset() is None:
        return _omitir("ahora_sin_zona")

    d = rutina.disparador
    if d.tipo == TIPO_PROGRAMADO:
        if evento_id is not None:
            return _omitir("evento_en_rutina_programada")
        if slot is None or slot.tzinfo is None or slot.utcoffset() is None:
            return _omitir("slot_invalido")
        # El slot tiene que ser un horario real del disparador: así nadie
        # fabrica una clave nueva para repetir una corrida.
        if proxima_ejecucion(d, slot - timedelta(minutes=1)) != slot.astimezone(UTC):
            return _omitir("slot_no_corresponde")
        if slot > ahora:
            return _omitir("slot_futuro")
        clave = clave_disparo(rutina.id, slot)
        if ahora - slot > TOLERANCIA_RETRASO:
            return _omitir("slot_vencido", clave)
    else:
        if slot is not None:
            return _omitir("slot_en_rutina_de_evento")
        if not isinstance(evento_id, str) or not evento_id.strip():
            return _omitir("evento_sin_id")
        clave = clave_disparo_evento(rutina.id, evento_id.strip())
        if not _es_entero(disparos_evento_hoy) or disparos_evento_hoy < 0:
            return _omitir("contador_invalido", clave)
        if disparos_evento_hoy >= MAX_DISPAROS_EVENTO_DIA:
            return _omitir("tope_disparos_evento", clave)

    if clave in claves_ya_disparadas:
        return _omitir("ya_disparado", clave)

    politica: DecisionPolitica = evaluar_politica(
        tipo_accion=rutina.tipo_accion,
        cotizacion_creditos=rutina.cotizacion_creditos,
        config=config_autonomia,
        consumo_periodo_creditos=consumo_periodo_creditos,
        destinatario_autorizado=destinatario_autorizado,
        clase_accion=rutina.clase_accion,
    )
    if politica.requiere_humano:
        return DecisionDisparo(ACCION_PEDIR_APROBACION, politica.razon, clave)
    return DecisionDisparo(ACCION_EJECUTAR, politica.razon, clave, politica.notificar)


def proposito_canal(decision: DecisionDisparo) -> str | None:
    """Propósito F35 del mensaje que genera la decisión, si genera alguno.

    `pedir_aprobacion` → `aprobacion`; `ejecutar` con aviso (L3) → `aviso`;
    lo demás no manda nada. Solo devuelve la etiqueta: no importa
    `agent.canales` ni envía.
    """
    if decision.accion == ACCION_PEDIR_APROBACION:
        return "aprobacion"
    if decision.accion == ACCION_EJECUTAR and decision.notificar:
        return "aviso"
    return None


def registrar_resultado(rutina: Rutina, exito: bool) -> tuple[Rutina, bool]:
    """Nueva rutina tras una corrida y si se acaba de pausar por fallos.

    Éxito → contador a cero. Fallo → +1; al llegar a
    `MAX_FALLOS_CONSECUTIVOS` la rutina queda inactiva y el segundo valor es
    True (para avisar una sola vez).
    """
    if exito is True:
        return replace(rutina, fallos_consecutivos=0), False
    fallos = rutina.fallos_consecutivos + 1
    if fallos >= MAX_FALLOS_CONSECUTIVOS:
        return replace(rutina, fallos_consecutivos=fallos, activa=False), rutina.activa
    return replace(rutina, fallos_consecutivos=fallos), False


# ── Copy ──────────────────────────────────────────────────────────────────


def _lista_dias(dias: tuple[int, ...]) -> str:
    nombres = [_DIAS[i] for i in sorted(dias)]
    if len(nombres) == 1:
        return nombres[0]
    return ", ".join(nombres[:-1]) + " y " + nombres[-1]


def describir_disparador(d: Disparador) -> str:
    """Frase corta para la app. Disparador inválido → texto neutro."""
    if not validar_disparador(d).valida:
        return "Rutina sin horario válido."
    if d.tipo == TIPO_EVENTO:
        return EVENTOS[d.evento] + "."
    hora = f"{d.hora:02d}:{d.minuto:02d} ({d.zona})"
    if d.frecuencia == "diaria":
        return f"Todos los días a las {hora}."
    if d.frecuencia == "semanal":
        if len(d.dias_semana) == 7:
            return f"Todos los días a las {hora}."
        return f"Cada {_lista_dias(d.dias_semana)} a las {hora}."
    if d.dia_mes > 28:
        return f"El día {d.dia_mes} de cada mes (o el último, si el mes es más corto) a las {hora}."
    return f"El día {d.dia_mes} de cada mes a las {hora}."
