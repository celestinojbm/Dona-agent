"""Política de plantillas de empresa para el onboarding (F30).

Qué decide: qué plantillas hay, cuál encaja con el rubro que escribe el
usuario, cómo queda la propuesta (área, proyectos, agentes y rutinas
sugeridas) y si una confirmación corresponde exactamente a la propuesta que
se mostró. No crea nada, no persiste, no ejecuta y no está cableada al
onboarding (`agent/onboarding.py`, `agent/primer_valor/`) ni a la app. El
cableado queda para un PR aparte.

F30 amplía F12 (primer resultado en 5 minutos): en vez de empezar de cero,
el usuario elige un tipo de negocio y Dona le propone una estructura inicial
que lleva a un primer resultado concreto.

Reglas propias de F30:

- Catálogo cerrado (`PLANTILLAS`). No hay plantillas libres ni generadas por
  el modelo: lo que no está en el catálogo no se propone.
- Una plantilla nunca da más autonomía que L2 a un agente (decisión 5 de
  Celestino: L2 por defecto, ajustable por agente). Subir de nivel sigue
  siendo una decisión humana por agente, vía F1.
- Las rutinas sugeridas (F25) llegan en pausa y solo pueden ser de clase
  `lectura` o `borrador`, sin costo. Una plantilla nunca deja programado un
  gasto ni un envío a terceros.
- Una plantilla no trae conectores, credenciales ni permisos: el modelo de
  datos no tiene dónde ponerlos.
- El primer resultado sugerido es un chip de F12 que no cuesta créditos ni
  envía nada (`CHIPS_PRIMER_VALOR`).
- Validación fail-closed: un campo que no cuadra invalida la plantilla entera.
- Aplicar pide confirmación sobre la huella de la propuesta mostrada: si la
  propuesta cambia, la confirmación anterior no vale (mismo criterio que F14).

Flag `DONA_PLANTILLAS_EMPRESA_ENABLED` (apagado por defecto). Se lee en cada
llamada, sin cachear, para que `monkeypatch.setenv` funcione en los tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import asdict, dataclass, replace

from agent.rutinas.politica import (
    CLASES_SEGURAS_AUTO,
    ZONA_DEFECTO,
    Disparador,
    Rutina,
    Validacion,
    validar_rutina,
)

_ENV_FLAG = "DONA_PLANTILLAS_EMPRESA_ENABLED"
_VERDADEROS = frozenset({"true", "1", "yes", "on"})

ROL_RESPONSABLE = "responsable"
ROL_EJECUTOR = "ejecutor"
ROLES = frozenset({ROL_RESPONSABLE, ROL_EJECUTOR})

# Decisión 5: L2 por defecto. Una plantilla puede proponer L1 o L2, nunca más.
NIVEL_MAXIMO_PLANTILLA = 2

MAX_PROYECTOS = 3
MAX_AGENTES = 4
MAX_RUTINAS = 3
MAX_NOMBRE = 60
MAX_DESCRIPCION = 200

# Subconjunto de `agent.primer_valor.logica.CHIPS` que no cuesta créditos ni
# envía nada. "Generar imagen" cobra y "Ver saldo" no es un resultado. No se
# importa F12 porque arrastra la base de datos; un test vigila que sigan
# siendo chips de F12.
CHIPS_PRIMER_VALOR = ("Armar seguimiento", "Redactar correo", "Programar recordatorio")

# Copy alineado con F1 (`agent.autonomia.politica.evaluar_politica`): en
# cualquier nivel, leer y preparar borradores no gasta ni envía y no pide
# confirmación; los envíos siempre la piden. El nivel solo cambia el gasto.
_DESCRIPCION_NIVEL = {
    1: "te pide confirmación antes de gastar créditos o enviar algo",
    2: "gasta sola hasta 10 créditos por acción; te pide el resto y cualquier envío",
}

_OK = Validacion(True, "ok")


def plantillas_habilitadas() -> bool:
    """Interruptor maestro. Apagado (default) → no se ofrece ninguna plantilla."""
    return os.getenv(_ENV_FLAG, "").strip().lower() in _VERDADEROS


# ── Modelo ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class AgenteSugerido:
    nombre: str
    rol: str  # responsable | ejecutor
    nivel_autonomia: int = 1


@dataclass(frozen=True)
class RutinaSugerida:
    rutina: Rutina
    descripcion: str


@dataclass(frozen=True)
class Plantilla:
    clave: str
    nombre: str
    descripcion: str
    area: str
    proyectos: tuple[str, ...]
    agentes: tuple[AgenteSugerido, ...]
    rutinas: tuple[RutinaSugerida, ...]
    primer_valor: str
    palabras_clave: tuple[str, ...] = ()


@dataclass(frozen=True)
class PropuestaPlantilla:
    """Lo que se le muestra al usuario antes de confirmar. No crea nada."""

    plantilla: Plantilla
    nombre_negocio: str | None
    huella: str


@dataclass(frozen=True)
class ResultadoPreparacion:
    valido: bool
    razon: str  # "ok" o el motivo de rechazo
    propuesta: PropuestaPlantilla | None = None


# ── Catálogo ──────────────────────────────────────────────────────────────


def _semanal(id_: str, tipo_accion: str, clase: str, dias: tuple[int, ...], hora: int) -> Rutina:
    return Rutina(
        id=id_,
        disparador=Disparador("programado", "semanal", hora=hora, dias_semana=dias),
        tipo_accion=tipo_accion,
        clase_accion=clase,
        cotizacion_creditos=0,
        activa=False,
    )


def _diaria(id_: str, tipo_accion: str, clase: str, hora: int) -> Rutina:
    return Rutina(
        id=id_,
        disparador=Disparador("programado", "diaria", hora=hora),
        tipo_accion=tipo_accion,
        clase_accion=clase,
        cotizacion_creditos=0,
        activa=False,
    )


_CATALOGO: tuple[Plantilla, ...] = (
    Plantilla(
        clave="servicios_profesionales",
        nombre="Servicios profesionales",
        descripcion="Consultoría, contabilidad, despachos y servicios por cita.",
        area="Clientes",
        proyectos=("Seguimiento de clientes", "Agenda de citas"),
        agentes=(
            AgenteSugerido("Coordinación de clientes", ROL_RESPONSABLE, 1),
            AgenteSugerido("Redacción de seguimientos", ROL_EJECUTOR, 2),
        ),
        rutinas=(
            RutinaSugerida(
                _semanal("pendientes_semana", "resumen_clientes_pendientes", "lectura", (0,), 9),
                "Cada lunes, lista de clientes con seguimiento pendiente.",
            ),
        ),
        primer_valor="Armar seguimiento",
        palabras_clave=(
            "consultor", "consultora", "consultoria", "contador", "contadora",
            "contabilidad", "abogado", "abogada", "despacho", "asesor", "asesora",
            "asesoria", "coach", "terapeuta", "psicologo", "psicologa",
        ),
    ),
    Plantilla(
        clave="comercio_local",
        nombre="Comercio local",
        descripcion="Tienda física, salón de belleza, taller o local de barrio.",
        area="Ventas",
        proyectos=("Clientes frecuentes", "Promociones del mes"),
        agentes=(
            AgenteSugerido("Coordinación del local", ROL_RESPONSABLE, 1),
            AgenteSugerido("Recordatorios a clientes", ROL_EJECUTOR, 2),
        ),
        rutinas=(
            RutinaSugerida(
                _diaria("agenda_dia", "resumen_agenda_dia", "lectura", 8),
                "Cada mañana, resumen de las citas y pendientes del día.",
            ),
        ),
        primer_valor="Programar recordatorio",
        palabras_clave=(
            "tienda", "local", "salon", "barberia", "peluqueria", "estetica",
            "taller", "boutique", "floreria", "ferreteria",
        ),
    ),
    Plantilla(
        clave="tienda_online",
        nombre="Tienda online",
        descripcion="Venta por internet o redes sociales con envío a domicilio.",
        area="Tienda",
        proyectos=("Preguntas de clientes", "Catálogo de productos"),
        agentes=(
            AgenteSugerido("Coordinación de la tienda", ROL_RESPONSABLE, 1),
            AgenteSugerido("Respuestas a clientes", ROL_EJECUTOR, 2),
        ),
        rutinas=(
            RutinaSugerida(
                _semanal("borrador_novedades", "borrador_novedades_semana", "borrador", (3,), 10),
                "Cada jueves, borrador de novedades para tus clientes (no se envía solo).",
            ),
        ),
        primer_valor="Redactar correo",
        palabras_clave=(
            "tienda online", "tienda en linea", "online", "ecommerce", "e-commerce",
            "shopify", "por internet", "dropshipping", "amazon", "instagram",
        ),
    ),
    Plantilla(
        clave="restaurante",
        nombre="Restaurante o cafetería",
        descripcion="Restaurante, cafetería, food truck o servicio de comida.",
        area="Operación",
        proyectos=("Reservas y eventos", "Reseñas de clientes"),
        agentes=(
            AgenteSugerido("Coordinación del restaurante", ROL_RESPONSABLE, 1),
            AgenteSugerido("Respuestas a reseñas", ROL_EJECUTOR, 2),
        ),
        rutinas=(
            RutinaSugerida(
                _semanal("borrador_resenas", "borrador_respuestas_resenas", "borrador", (0, 3), 11),
                "Lunes y jueves, borradores de respuesta a reseñas nuevas (no se publican solos).",
            ),
        ),
        primer_valor="Redactar correo",
        palabras_clave=(
            "restaurante", "restaurant", "cafeteria", "cafe", "comida", "food truck",
            "panaderia", "pasteleria", "taqueria", "pizzeria", "bar",
        ),
    ),
)

PLANTILLAS: dict[str, Plantilla] = {p.clave: p for p in _CATALOGO}


# ── Validación ────────────────────────────────────────────────────────────


def _texto_valido(valor, maximo: int = MAX_NOMBRE) -> bool:
    if not isinstance(valor, str):
        return False
    limpio = valor.strip()
    if not limpio or len(limpio) > maximo or limpio != valor:
        return False
    # Sin caracteres de control ni invisibles (categoría Unicode C*).
    return not any(unicodedata.category(c).startswith("C") for c in valor)


def _sin_duplicados(nombres) -> bool:
    claves = [n.casefold() for n in nombres]
    return len(set(claves)) == len(claves)


def _validar_agentes(agentes) -> Validacion:
    if not isinstance(agentes, tuple) or not 1 <= len(agentes) <= MAX_AGENTES:
        return Validacion(False, "numero_de_agentes_invalido")
    for a in agentes:
        if not isinstance(a, AgenteSugerido):
            return Validacion(False, "agente_no_reconocido")
        if not _texto_valido(a.nombre):
            return Validacion(False, "nombre_de_agente_invalido")
        if not isinstance(a.rol, str) or a.rol not in ROLES:
            return Validacion(False, "rol_desconocido")
        nivel = a.nivel_autonomia
        if not isinstance(nivel, int) or isinstance(nivel, bool) or not 1 <= nivel <= NIVEL_MAXIMO_PLANTILLA:
            return Validacion(False, "nivel_de_autonomia_no_permitido")
    if not _sin_duplicados(a.nombre for a in agentes):
        return Validacion(False, "agentes_duplicados")
    roles = [a.rol for a in agentes]
    if roles.count(ROL_RESPONSABLE) != 1:
        return Validacion(False, "debe_haber_un_responsable")
    if ROL_EJECUTOR not in roles:
        return Validacion(False, "falta_ejecutor")
    return _OK


def _validar_rutinas(rutinas) -> Validacion:
    if not isinstance(rutinas, tuple) or len(rutinas) > MAX_RUTINAS:
        return Validacion(False, "numero_de_rutinas_invalido")
    for s in rutinas:
        if not isinstance(s, RutinaSugerida):
            return Validacion(False, "rutina_no_reconocida")
        if not _texto_valido(s.descripcion, MAX_DESCRIPCION):
            return Validacion(False, "descripcion_de_rutina_invalida")
        v = validar_rutina(s.rutina)
        if not v.valida:
            return Validacion(False, f"rutina_invalida:{v.razon}")
        if s.rutina.activa:
            return Validacion(False, "rutina_activa_en_plantilla")
        if s.rutina.clase_accion not in CLASES_SEGURAS_AUTO:
            return Validacion(False, "rutina_con_gasto_o_envio")
    if not _sin_duplicados(s.rutina.id for s in rutinas):
        return Validacion(False, "rutinas_duplicadas")
    return _OK


def validar_plantilla(p: Plantilla) -> Validacion:
    """Fail-closed: devuelve el primer motivo de rechazo o `ok`."""
    if not isinstance(p, Plantilla):
        return Validacion(False, "plantilla_no_reconocida")
    if not isinstance(p.clave, str) or not p.clave or not all(c.islower() or c == "_" for c in p.clave):
        return Validacion(False, "clave_invalida")
    if not _texto_valido(p.nombre) or not _texto_valido(p.area):
        return Validacion(False, "nombre_invalido")
    if not _texto_valido(p.descripcion, MAX_DESCRIPCION):
        return Validacion(False, "descripcion_invalida")
    if not isinstance(p.proyectos, tuple) or not 1 <= len(p.proyectos) <= MAX_PROYECTOS:
        return Validacion(False, "numero_de_proyectos_invalido")
    if not all(_texto_valido(x) for x in p.proyectos):
        return Validacion(False, "nombre_de_proyecto_invalido")
    if not _sin_duplicados(p.proyectos):
        return Validacion(False, "proyectos_duplicados")
    v = _validar_agentes(p.agentes)
    if not v.valida:
        return v
    v = _validar_rutinas(p.rutinas)
    if not v.valida:
        return v
    if not isinstance(p.primer_valor, str) or p.primer_valor not in CHIPS_PRIMER_VALOR:
        return Validacion(False, "primer_valor_no_permitido")
    if not isinstance(p.palabras_clave, tuple) or not all(isinstance(k, str) for k in p.palabras_clave):
        return Validacion(False, "palabras_clave_invalidas")
    return _OK


# ── Elección ──────────────────────────────────────────────────────────────


def listar_plantillas() -> tuple[tuple[str, str, str], ...]:
    """(clave, nombre, descripción) de cada plantilla. Flag apagado → vacío."""
    if not plantillas_habilitadas():
        return ()
    return tuple((p.clave, p.nombre, p.descripcion) for p in _CATALOGO)


def _normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(c for c in sin_acentos if not unicodedata.combining(c))
    return " ".join(sin_acentos.casefold().split())


def sugerir_plantilla(rubro) -> str | None:
    """Clave de la plantilla que encaja con lo que el usuario escribió.

    Determinista, sin modelo: busca las palabras clave del catálogo como
    palabras completas (admite plural en -s/-es), sin acentos ni mayúsculas.
    Gana la plantilla con la coincidencia más larga ("tienda online" le gana a
    "tienda"). Si no encaja ninguna, o empatan dos, devuelve None y la app
    muestra la lista completa: elegir la plantilla es del usuario, no de Dona.
    El texto no se guarda.
    """
    if not plantillas_habilitadas() or not isinstance(rubro, str):
        return None
    texto = _normalizar(rubro)[:200]
    if not texto:
        return None
    mejor: dict[str, int] = {}
    for p in _CATALOGO:
        for k in p.palabras_clave:
            clave_norm = _normalizar(k)
            if re.search(rf"(?<!\w){re.escape(clave_norm)}(?:e?s)?(?!\w)", texto):
                mejor[p.clave] = max(mejor.get(p.clave, 0), len(clave_norm))
    if not mejor:
        return None
    tope = max(mejor.values())
    ganadoras = [c for c, n in mejor.items() if n == tope]
    return ganadoras[0] if len(ganadoras) == 1 else None


# ── Propuesta y confirmación ──────────────────────────────────────────────


def huella_propuesta(plantilla: Plantilla, nombre_negocio: str | None) -> str:
    """sha256 del contenido canónico de la propuesta. Cambia si cambia algo."""
    canon = json.dumps(
        {"plantilla": asdict(plantilla), "nombre_negocio": nombre_negocio},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _nombre_negocio_normalizado(nombre) -> bool:
    """None, o texto válido tal como lo deja `preparar_plantilla`."""
    if nombre is None:
        return True
    return isinstance(nombre, str) and _texto_valido(nombre) and " ".join(nombre.split()) == nombre


def _derivar(base: Plantilla, zona, sin_rutinas) -> Plantilla:
    """La plantilla del catálogo con la zona del usuario y sin las rutinas quitadas."""
    rutinas = tuple(
        replace(s, rutina=replace(s.rutina, disparador=replace(s.rutina.disparador, zona=zona)))
        for s in base.rutinas
        if s.rutina.id not in sin_rutinas
    )
    return replace(base, rutinas=rutinas)


def _sale_del_catalogo(p: Plantilla) -> bool:
    """¿`p` es exactamente lo que `preparar_plantilla` puede derivar del catálogo?

    La huella solo prueba que la propuesta no cambió desde que se calculó, no
    quién la calculó: cualquiera que arme una `Plantilla` válida puede
    calcularle su huella. Esto cierra el catálogo también en la confirmación.
    """
    base = PLANTILLAS.get(p.clave)
    if base is None:
        return False
    ids = {s.rutina.id for s in p.rutinas}
    quitadas = frozenset(s.rutina.id for s in base.rutinas if s.rutina.id not in ids)
    # La zona solo vive en las rutinas; sin rutinas no influye.
    zona = p.rutinas[0].rutina.disparador.zona if p.rutinas else ZONA_DEFECTO
    return _derivar(base, zona, quitadas) == p


def preparar_plantilla(
    clave,
    *,
    zona: str = ZONA_DEFECTO,
    nombre_negocio: str | None = None,
    sin_rutinas: frozenset[str] = frozenset(),
) -> ResultadoPreparacion:
    """Arma la propuesta que ve el usuario. No crea ni guarda nada.

    - `zona`: zona IANA del usuario; se aplica a las rutinas sugeridas.
    - `nombre_negocio`: opcional, solo para el copy de la propuesta.
    - `sin_rutinas`: ids de rutinas sugeridas que el usuario quitó.
    """
    if not plantillas_habilitadas():
        return ResultadoPreparacion(False, "flag_apagado")
    if not isinstance(clave, str) or clave not in PLANTILLAS:
        return ResultadoPreparacion(False, "plantilla_desconocida")
    if nombre_negocio is not None:
        if not isinstance(nombre_negocio, str):
            return ResultadoPreparacion(False, "nombre_negocio_invalido")
        nombre_negocio = " ".join(nombre_negocio.split()) or None
        if nombre_negocio is not None and not _texto_valido(nombre_negocio):
            return ResultadoPreparacion(False, "nombre_negocio_invalido")
    if not isinstance(sin_rutinas, (set, frozenset)) or not all(isinstance(x, str) for x in sin_rutinas):
        return ResultadoPreparacion(False, "sin_rutinas_invalido")

    base = PLANTILLAS[clave]
    ids = {s.rutina.id for s in base.rutinas}
    if not set(sin_rutinas) <= ids:
        return ResultadoPreparacion(False, "rutina_desconocida")

    plantilla = _derivar(base, zona, sin_rutinas)
    # Revalida con la zona del usuario: una zona inválida invalida la rutina.
    v = validar_plantilla(plantilla)
    if not v.valida:
        return ResultadoPreparacion(False, v.razon)
    return ResultadoPreparacion(
        True,
        "ok",
        PropuestaPlantilla(plantilla, nombre_negocio, huella_propuesta(plantilla, nombre_negocio)),
    )


def confirmar_plantilla(propuesta, huella_confirmada) -> Validacion:
    """¿Se puede aplicar esta propuesta? Solo decide; no crea nada.

    La huella que manda la app debe ser la de la propuesta que se mostró, y
    la propuesta debe seguir siendo válida, coincidir con su huella y salir
    tal cual del catálogo. Si alguien cambia un agente, un nivel o una rutina
    después de mostrarla, la confirmación no vale y hay que preparar de nuevo.
    """
    if not plantillas_habilitadas():
        return Validacion(False, "flag_apagado")
    if not isinstance(propuesta, PropuestaPlantilla):
        return Validacion(False, "propuesta_no_reconocida")
    v = validar_plantilla(propuesta.plantilla)
    if not v.valida:
        return v
    # Antes de la huella: un nombre que no es texto haría fallar json.dumps.
    if not _nombre_negocio_normalizado(propuesta.nombre_negocio):
        return Validacion(False, "nombre_negocio_invalido")
    calculada = huella_propuesta(propuesta.plantilla, propuesta.nombre_negocio)
    if not isinstance(huella_confirmada, str) or calculada != propuesta.huella or calculada != huella_confirmada:
        return Validacion(False, "huella_no_coincide")
    if not _sale_del_catalogo(propuesta.plantilla):
        return Validacion(False, "plantilla_fuera_de_catalogo")
    return _OK


# ── Copy ──────────────────────────────────────────────────────────────────


def describir_propuesta(propuesta: PropuestaPlantilla) -> str:
    """Texto de la vista previa para la app. Sin emojis."""
    p = propuesta.plantilla
    titulo = f"{p.nombre} · {propuesta.nombre_negocio}" if propuesta.nombre_negocio else p.nombre
    lineas = [
        titulo,
        f"Área: {p.area}",
        "Proyectos: " + ", ".join(p.proyectos),
        "Agentes:",
    ]
    for a in p.agentes:
        lineas.append(f"- {a.nombre} ({a.rol}, nivel {a.nivel_autonomia}: {_DESCRIPCION_NIVEL[a.nivel_autonomia]})")
    if p.rutinas:
        lineas.append("Rutinas sugeridas (quedan en pausa hasta que las actives):")
        lineas.extend(f"- {s.descripcion}" for s in p.rutinas)
    lineas.append(f"Primer resultado: {p.primer_valor}")
    lineas.append("Nada se crea hasta que confirmes. Después puedes cambiar todo.")
    return "\n".join(lineas)
