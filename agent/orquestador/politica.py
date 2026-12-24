"""Política del orquestador con subagentes en paralelo (F29).

Qué decide: si un plan de subtareas es válido, qué subtareas se pueden lanzar
AHORA a la vez, cuáles piden aprobación humana y cómo cambia el progreso cuando
una termina, falla o se cancela. No llama a ningún modelo, no lanza jobs, no
persiste, no cobra y no está cableada. El ejecutor queda para un PR aparte.

La autonomía NO se decide aquí: cada subtarea pasa por
`agent.autonomia.politica.evaluar_politica` (F1). Quien cablee debe tomar
`clase_accion` y la cotización de su catálogo, nunca de lo que diga el modelo:
F1 auto-ejecuta `lectura` y `borrador`.

Reglas propias de F29:

- Validación fail-closed: máximo de subtareas, ids únicos, dependencias
  existentes y sin ciclos, y suma de cotizaciones dentro del tope del plan.
- Un subagente no orquesta a otros, ni toca permisos, autonomía o credenciales.
- Presupuesto con reserva: lo que está en curso y lo ya elegido en el mismo lote
  cuenta contra el tope del plan y contra el tope diario de F1. Sin esto, varias
  subtareas paralelas verían el mismo saldo y juntas lo superarían.
- La aprobación se liga a la huella del plan, la subtarea, el intento y los
  resultados de los que depende: si algo cambia, hay que aprobar de nuevo.
- Solo `lectura` y `borrador` se reintentan, y nunca un tipo siempre-humano de
  F1 aunque venga mal clasificado. Repetir un gasto o un envío que falló a
  medias podría duplicar su efecto.
- Si una subtarea falla, se omite lo que depende de ella; el resto sigue.
- Cada subagente recibe solo los resultados de sus dependencias directas,
  saneados como dato externo: así una inyección no salta de uno a otro.
- Cancelar funciona siempre, también con el flag apagado.

Flag `DONA_ORQUESTADOR_ENABLED` (apagado por defecto). Se lee en cada llamada,
sin cachear, para que `monkeypatch.setenv` funcione en los tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Collection, Mapping
from dataclasses import asdict, dataclass, field, replace

from agent.autonomia.politica import CLASES_SEGURAS_AUTO, TIPOS_SIEMPRE_HUMANOS, evaluar_politica
from agent.sanitize import sanitizar_datos_externos

_ENV_FLAG = "DONA_ORQUESTADOR_ENABLED"
# Igual que el resto de flags DONA_*. Ausente, vacío u otro valor → apagado.
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

MAX_SUBTAREAS = 10
MAX_PARALELO = 5
MAX_PARALELO_DEFECTO = 3
MAX_INTENTOS_SEGUROS = 2
MAX_TITULO = 120

CLASES_ACCION = frozenset({"lectura", "borrador", "gasto", "envio"})
# `orquestar`: un subagente no crea subagentes (profundidad máxima 1).
TIPOS_PROHIBIDOS = frozenset({"permisos", "autonomia", "credenciales", "orquestar"})

PENDIENTE = "pendiente"
EN_CURSO = "en_curso"
COMPLETADA = "completada"
FALLIDA = "fallida"
OMITIDA = "omitida"  # una dependencia falló
CANCELADA = "cancelada"
ESTADOS = frozenset({PENDIENTE, EN_CURSO, COMPLETADA, FALLIDA, OMITIDA, CANCELADA})

# Solo este resultado global es propio del plan; los demás reutilizan un estado.
PARCIAL = "parcial"

_RE_ID = re.compile(r"[A-Za-z0-9_-]{1,60}")
# Solo minúsculas: F1 compara el tipo literal, así que "Permisos" se le colaría.
_RE_TIPO = re.compile(r"[a-z][a-z0-9_]{0,59}")


def orquestador_habilitado() -> bool:
    """Interruptor maestro. Apagado (default) → no se lanza ningún subagente."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Subtarea:
    id: str
    agente: str
    titulo: str
    tipo_accion: str
    clase_accion: str = "gasto"
    cotizacion_creditos: int = 0
    depende_de: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanOrquestacion:
    id: str
    subtareas: tuple[Subtarea, ...]
    tope_creditos: int
    max_paralelo: int = MAX_PARALELO_DEFECTO


@dataclass(frozen=True)
class Progreso:
    estado: str = PENDIENTE
    intentos: int = 0  # intentos ya iniciados
    creditos_gastados: int = 0
    resultado: str = field(default="", repr=False)  # puede llevar datos del usuario
    creditos_previos: int = 0  # parte de creditos_gastados de intentos anteriores


@dataclass(frozen=True)
class Validacion:
    valida: bool
    razon: str  # "ok" o el primer motivo de rechazo


@dataclass(frozen=True)
class Propuesta:
    """Una subtarea lista, con la huella que liga su aprobación."""

    subtarea_id: str
    huella: str
    razon: str
    notificar: bool = False  # L3 de F1: ejecuta y avisa


@dataclass(frozen=True)
class DecisionLote:
    razon: str  # "ok" o por qué no se evaluó el lote
    lanzar: tuple[Propuesta, ...] = ()
    pedir_aprobacion: tuple[Propuesta, ...] = ()
    sin_presupuesto: tuple[str, ...] = ()
    en_espera: tuple[str, ...] = ()  # listas, pero sin hueco en paralelo


_OK = Validacion(True, "ok")


def _es_entero_no_negativo(valor) -> bool:
    # bool es subclase de int: True no es una cantidad válida.
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _cumple(patron: re.Pattern, valor) -> bool:
    return isinstance(valor, str) and patron.fullmatch(valor) is not None


# ── Validación ────────────────────────────────────────────────────────────


def _validar_subtarea(s) -> Validacion:
    if not isinstance(s, Subtarea):
        return Validacion(False, "subtarea_no_reconocida")
    if not _cumple(_RE_ID, s.id):
        return Validacion(False, "subtarea_id_invalido")
    if not _cumple(_RE_ID, s.agente):
        return Validacion(False, "agente_invalido")
    if (
        not isinstance(s.titulo, str)
        or not s.titulo.strip()
        or len(s.titulo) > MAX_TITULO
        or not s.titulo.isprintable()
    ):
        return Validacion(False, "titulo_invalido")
    if not _cumple(_RE_TIPO, s.tipo_accion):
        return Validacion(False, "tipo_accion_invalido")
    if s.tipo_accion in TIPOS_PROHIBIDOS:
        return Validacion(False, "tipo_no_permitido_en_subagente")
    if not isinstance(s.clase_accion, str) or s.clase_accion not in CLASES_ACCION:
        return Validacion(False, "clase_accion_desconocida")
    if not _es_entero_no_negativo(s.cotizacion_creditos):
        return Validacion(False, "cotizacion_invalida")
    if s.clase_accion in CLASES_SEGURAS_AUTO and s.cotizacion_creditos > 0:
        # F1 las auto-ejecuta sin mirar el tope diario: con costo lo saltarían.
        return Validacion(False, "clase_sin_gasto_con_costo")
    if (
        not isinstance(s.depende_de, tuple)
        or not all(isinstance(d, str) for d in s.depende_de)
        or len(set(s.depende_de)) != len(s.depende_de)
    ):
        return Validacion(False, "dependencias_invalidas")
    return _OK


def _hay_ciclo(subtareas: tuple[Subtarea, ...]) -> bool:
    resueltas: set[str] = set()
    restantes = list(subtareas)
    while restantes:
        bloqueadas = [s for s in restantes if not resueltas.issuperset(s.depende_de)]
        if len(bloqueadas) == len(restantes):
            return True
        resueltas.update(s.id for s in restantes if s not in bloqueadas)
        restantes = bloqueadas
    return False


def validar_plan(plan: PlanOrquestacion) -> Validacion:
    """Fail-closed: devuelve el primer motivo de rechazo o `ok`."""
    if not isinstance(plan, PlanOrquestacion):
        return Validacion(False, "plan_no_reconocido")
    if not _cumple(_RE_ID, plan.id):
        return Validacion(False, "plan_id_invalido")
    if not isinstance(plan.subtareas, tuple) or not plan.subtareas:
        return Validacion(False, "sin_subtareas")
    if len(plan.subtareas) > MAX_SUBTAREAS:
        return Validacion(False, "demasiadas_subtareas")
    if not _es_entero_no_negativo(plan.tope_creditos):
        return Validacion(False, "tope_invalido")
    if not _es_entero_no_negativo(plan.max_paralelo) or not 1 <= plan.max_paralelo <= MAX_PARALELO:
        return Validacion(False, "max_paralelo_invalido")

    for s in plan.subtareas:
        v = _validar_subtarea(s)
        if not v.valida:
            return v
    ids = {s.id for s in plan.subtareas}
    if len(ids) != len(plan.subtareas):
        return Validacion(False, "ids_repetidos")
    if any(d not in ids for s in plan.subtareas for d in s.depende_de):
        return Validacion(False, "dependencia_inexistente")
    if _hay_ciclo(plan.subtareas):
        return Validacion(False, "dependencias_en_ciclo")
    if sum(s.cotizacion_creditos for s in plan.subtareas) > plan.tope_creditos:
        return Validacion(False, "cotizacion_supera_tope")
    return _OK


def validar_progreso(plan: PlanOrquestacion, progreso: Mapping[str, Progreso]) -> Validacion:
    """El progreso debe cubrir exactamente las subtareas del plan y ser coherente
    con sus dependencias (nada corre ni termina antes que lo que necesita)."""
    if not isinstance(progreso, Mapping) or set(progreso) != {s.id for s in plan.subtareas}:
        return Validacion(False, "progreso_no_corresponde")
    for p in progreso.values():
        if (
            not isinstance(p, Progreso)
            or not isinstance(p.estado, str)
            or p.estado not in ESTADOS
            or not _es_entero_no_negativo(p.intentos)
            or not _es_entero_no_negativo(p.creditos_gastados)
            or not isinstance(p.resultado, str)
            or not _es_entero_no_negativo(p.creditos_previos)
            or p.creditos_previos > p.creditos_gastados
            or (p.estado in (EN_CURSO, COMPLETADA, FALLIDA) and p.intentos == 0)
        ):
            return Validacion(False, "progreso_invalido")
    for s in plan.subtareas:
        if progreso[s.id].estado in (EN_CURSO, COMPLETADA) and not _lista(s, progreso):
            return Validacion(False, "progreso_incoherente")
    return _OK


def _exigir_valido(plan: PlanOrquestacion, progreso: Mapping[str, Progreso] | None = None) -> None:
    v = validar_plan(plan)
    if v.valida and progreso is not None:
        v = validar_progreso(plan, progreso)
    if not v.valida:
        raise ValueError(f"orquestación inválida: {v.razon}")


def _buscar(plan: PlanOrquestacion, subtarea_id: str) -> Subtarea:
    for s in plan.subtareas:
        if s.id == subtarea_id:
            return s
    raise ValueError("la subtarea no es de este plan")


def _lista(s: Subtarea, progreso: Mapping[str, Progreso]) -> bool:
    return all(progreso[d].estado == COMPLETADA for d in s.depende_de)


# ── Aprobación ────────────────────────────────────────────────────────────


def huella_subtarea(
    plan: PlanOrquestacion, progreso: Mapping[str, Progreso], subtarea_id: str
) -> str:
    """sha256 de lo que el humano aprueba: plan entero, subtarea, próximo intento
    y resultados de sus dependencias (el borrador que se va a enviar, p. ej.)."""
    _exigir_valido(plan, progreso)
    s = _buscar(plan, subtarea_id)
    canon = json.dumps(
        {
            "plan": asdict(plan),
            "subtarea": s.id,
            "intento": progreso[s.id].intentos + 1,
            "insumos": {d: progreso[d].resultado for d in s.depende_de},
        },
        sort_keys=True,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# ── Decisión ──────────────────────────────────────────────────────────────


def decidir_lote(
    *,
    plan: PlanOrquestacion,
    progreso: Mapping[str, Progreso],
    configs_autonomia: Mapping[str, object] | None = None,
    consumo_periodo_creditos: int = 0,
    aprobadas: Collection[str] = frozenset(),
) -> DecisionLote:
    """Qué subtareas lanzar ahora, en el orden del plan.

    - `configs_autonomia`: config de F1 por `tipo_accion`. Sin config, F1 trata
      el gasto como L1 (pide aprobación).
    - `consumo_periodo_creditos`: gasto del día ya registrado. Lo que este plan
      tiene en curso se suma aquí; si el llamador ya lo incluye, se cuenta dos
      veces, que solo peca de prudente.
    - `aprobadas`: huellas que un humano aprobó (`Propuesta.huella`).

    Decide, no reserva: antes de ejecutar hay que persistir `iniciar(...)` de
    forma atómica, para que dos workers no lancen la misma subtarea.
    """
    if not orquestador_habilitado():
        return DecisionLote("flag_apagado")
    v = validar_plan(plan)
    if not v.valida:
        return DecisionLote(f"plan_invalido:{v.razon}")
    v = validar_progreso(plan, progreso)
    if not v.valida:
        return DecisionLote(v.razon)
    if not _es_entero_no_negativo(consumo_periodo_creditos):
        return DecisionLote("consumo_invalido")
    if isinstance(aprobadas, str) or not isinstance(aprobadas, Collection):
        # `huella in "texto"` compararía subcadenas.
        return DecisionLote("aprobadas_invalidas")

    configs = configs_autonomia or {}
    en_curso = [s for s in plan.subtareas if progreso[s.id].estado == EN_CURSO]
    huecos = plan.max_paralelo - len(en_curso)
    reservado = sum(s.cotizacion_creditos for s in en_curso)
    gastado = sum(p.creditos_gastados for p in progreso.values())

    lanzar: list[Propuesta] = []
    pedir: list[Propuesta] = []
    sin_presupuesto: list[str] = []
    en_espera: list[str] = []
    for s in plan.subtareas:
        if progreso[s.id].estado != PENDIENTE or not _lista(s, progreso):
            continue
        if gastado + reservado + s.cotizacion_creditos > plan.tope_creditos:
            # Solo pasa si algo costó más de lo cotizado.
            sin_presupuesto.append(s.id)
            continue
        huella = huella_subtarea(plan, progreso, s.id)
        if huella in aprobadas:
            propuesta = Propuesta(s.id, huella, "aprobada_por_humano")
        else:
            politica = evaluar_politica(
                tipo_accion=s.tipo_accion,
                cotizacion_creditos=s.cotizacion_creditos,
                config=configs.get(s.tipo_accion),
                consumo_periodo_creditos=consumo_periodo_creditos + reservado,
                clase_accion=s.clase_accion,
            )
            propuesta = Propuesta(s.id, huella, politica.razon, politica.notificar)
            if politica.requiere_humano:
                # Pedir permiso no ocupa hueco: se puede ir aprobando mientras.
                pedir.append(propuesta)
                continue
        if len(lanzar) >= huecos:
            en_espera.append(s.id)
            continue
        lanzar.append(propuesta)
        reservado += s.cotizacion_creditos

    return DecisionLote(
        "ok", tuple(lanzar), tuple(pedir), tuple(sin_presupuesto), tuple(en_espera)
    )


# ── Progreso ──────────────────────────────────────────────────────────────


def progreso_inicial(plan: PlanOrquestacion) -> dict[str, Progreso]:
    _exigir_valido(plan)
    return {s.id: Progreso() for s in plan.subtareas}


def iniciar(
    plan: PlanOrquestacion, progreso: Mapping[str, Progreso], subtarea_id: str
) -> dict[str, Progreso]:
    """Marca una subtarea en curso. Lanza `ValueError` si no está lista: nunca
    se inicia dos veces ni antes que sus dependencias."""
    _exigir_valido(plan, progreso)
    s = _buscar(plan, subtarea_id)
    p = progreso[s.id]
    if p.estado != PENDIENTE or not _lista(s, progreso):
        raise ValueError("la subtarea no está lista para iniciar")
    en_curso = replace(
        p, estado=EN_CURSO, intentos=p.intentos + 1, creditos_previos=p.creditos_gastados
    )
    return {**progreso, s.id: en_curso}


def registrar_resultado(
    plan: PlanOrquestacion,
    progreso: Mapping[str, Progreso],
    subtarea_id: str,
    *,
    intento: int,
    exito: bool,
    creditos_gastados: int = 0,
    resultado: str = "",
) -> dict[str, Progreso]:
    """Progreso tras terminar un intento.

    `intento` identifica la corrida: un resultado repetido o de un intento
    anterior no cambia nada. Si la subtarea ya se canceló, sigue cancelada pero
    su gasto real sí queda contado.
    """
    _exigir_valido(plan, progreso)
    s = _buscar(plan, subtarea_id)
    if not _es_entero_no_negativo(creditos_gastados):
        raise ValueError("creditos_gastados debe ser un entero no negativo")
    if not isinstance(resultado, str):
        raise ValueError("resultado debe ser texto")

    p = progreso[s.id]
    nuevo = dict(progreso)
    if intento != p.intentos:
        return nuevo
    if p.estado == CANCELADA:
        # max y no suma: la reentrega del mismo resultado no cobra dos veces. Lo
        # gastado en intentos anteriores sí se suma.
        total = p.creditos_previos + creditos_gastados
        nuevo[s.id] = replace(p, creditos_gastados=max(p.creditos_gastados, total))
        return nuevo
    if p.estado != EN_CURSO:
        return nuevo

    p = replace(p, creditos_gastados=p.creditos_gastados + creditos_gastados)
    if exito is True:
        nuevo[s.id] = replace(p, estado=COMPLETADA, resultado=resultado)
        return nuevo
    repetible = (
        s.clase_accion in CLASES_SEGURAS_AUTO and s.tipo_accion not in TIPOS_SIEMPRE_HUMANOS
    )
    if repetible and p.intentos < MAX_INTENTOS_SEGUROS:
        nuevo[s.id] = replace(p, estado=PENDIENTE)
        return nuevo
    nuevo[s.id] = replace(p, estado=FALLIDA)
    _omitir_dependientes(plan, nuevo)
    return nuevo


def _omitir_dependientes(plan: PlanOrquestacion, progreso: dict[str, Progreso]) -> None:
    cambio = True
    while cambio:
        cambio = False
        for s in plan.subtareas:
            if progreso[s.id].estado == PENDIENTE and any(
                progreso[d].estado in (FALLIDA, OMITIDA) for d in s.depende_de
            ):
                progreso[s.id] = replace(progreso[s.id], estado=OMITIDA)
                cambio = True


def cancelar(progreso: Mapping[str, Progreso]) -> tuple[dict[str, Progreso], tuple[str, ...]]:
    """Cancela lo pendiente y lo que está en curso. Devuelve también los ids que
    estaban corriendo, para que el ejecutor los detenga. No mira el flag ni
    valida el plan: parar nunca se bloquea."""
    corriendo = tuple(i for i, p in progreso.items() if p.estado == EN_CURSO)
    nuevo = {
        i: replace(p, estado=CANCELADA) if p.estado in (PENDIENTE, EN_CURSO) else p
        for i, p in progreso.items()
    }
    return nuevo, corriendo


def estado_plan(progreso: Mapping[str, Progreso]) -> str:
    """Estado global: en_curso | completada | cancelada | parcial | fallida."""
    estados = {p.estado for p in progreso.values()}
    if estados & {PENDIENTE, EN_CURSO}:
        return EN_CURSO
    if estados == {COMPLETADA}:
        return COMPLETADA
    if CANCELADA in estados:
        return CANCELADA
    return PARCIAL if COMPLETADA in estados else FALLIDA


def contexto_para(
    plan: PlanOrquestacion, progreso: Mapping[str, Progreso], subtarea_id: str
) -> dict[str, str]:
    """Lo único que un subagente ve de los demás: el resultado de sus
    dependencias directas, saneado como dato externo."""
    _exigir_valido(plan, progreso)
    s = _buscar(plan, subtarea_id)
    if not _lista(s, progreso):
        raise ValueError("faltan dependencias por completar")
    return {d: sanitizar_datos_externos(progreso[d].resultado) for d in s.depende_de}


# ── Copy ──────────────────────────────────────────────────────────────────


def _creditos(n: int) -> str:
    return "1 crédito" if n == 1 else f"{n} créditos"


def describir_plan(plan: PlanOrquestacion) -> str:
    """Preview para la app. Plan inválido → texto neutro."""
    if not validar_plan(plan).valida:
        return "Plan sin subtareas válidas."
    n = len(plan.subtareas)
    lineas = [
        f"{n} {'subtarea' if n == 1 else 'subtareas'}, hasta {plan.max_paralelo} a la vez. "
        f"Tope: {_creditos(plan.tope_creditos)}."
    ]
    titulos = {s.id: s.titulo.strip() for s in plan.subtareas}
    for s in plan.subtareas:
        linea = f"- {titulos[s.id]} ({_creditos(s.cotizacion_creditos)})"
        if s.depende_de:
            linea += ", después de: " + "; ".join(titulos[d] for d in s.depende_de)
        lineas.append(linea + ".")
    return "\n".join(lineas)
