"""Tests de F30 — plantillas de empresa para el onboarding (política pura).

Sin red, sin DB, 0 USD. Cubre el flag, el catálogo, la validación fail-closed
(autonomía máxima L2, rutinas en pausa y sin gasto ni envío, un responsable),
la sugerencia por rubro, la propuesta con huella, la confirmación ligada a la
huella, el copy y que el módulo no depende de DB, envío, billing ni del cerebro.
"""

import ast
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

import agent.plantillas as plantillas
from agent.plantillas import (
    CHIPS_PRIMER_VALOR,
    NIVEL_MAXIMO_PLANTILLA,
    PLANTILLAS,
    AgenteSugerido,
    PropuestaPlantilla,
    RutinaSugerida,
    confirmar_plantilla,
    describir_propuesta,
    huella_propuesta,
    listar_plantillas,
    plantillas_habilitadas,
    preparar_plantilla,
    sugerir_plantilla,
    validar_plantilla,
)
from agent.rutinas import Disparador, Rutina, validar_rutina

_ENV = "DONA_PLANTILLAS_EMPRESA_ENABLED"


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setenv(_ENV, "true")


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.delenv(_ENV, raising=False)


def _base():
    return PLANTILLAS["servicios_profesionales"]


def _rutina_sugerida(**kw):
    base = dict(
        id="extra",
        disparador=Disparador("programado", "diaria", hora=9),
        tipo_accion="resumen",
        clase_accion="lectura",
        cotizacion_creditos=0,
        activa=False,
    )
    base.update(kw)
    return RutinaSugerida(Rutina(**base), "Resumen diario.")


# ── Flag ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["true", "1", "yes", "on", " TRUE "])
def test_flag_encendido(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert plantillas_habilitadas()


@pytest.mark.parametrize("valor", ["", "false", "0", "no", "off", "si"])
def test_flag_apagado(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert not plantillas_habilitadas()


def test_flag_apagado_no_ofrece_nada(flag_off):
    assert not plantillas_habilitadas()
    assert listar_plantillas() == ()
    assert sugerir_plantilla("tengo un restaurante") is None
    r = preparar_plantilla("restaurante")
    assert (r.valido, r.razon, r.propuesta) == (False, "flag_apagado", None)


def test_flag_apagado_no_confirma(flag_on, monkeypatch):
    r = preparar_plantilla("restaurante")
    monkeypatch.delenv(_ENV)
    v = confirmar_plantilla(r.propuesta, r.propuesta.huella)
    assert (v.valida, v.razon) == (False, "flag_apagado")


# ── Catálogo ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("clave", sorted(PLANTILLAS))
def test_catalogo_valido(clave):
    p = PLANTILLAS[clave]
    assert p.clave == clave
    assert validar_plantilla(p).razon == "ok"


@pytest.mark.parametrize("clave", sorted(PLANTILLAS))
def test_catalogo_respeta_los_limites_de_seguridad(clave):
    p = PLANTILLAS[clave]
    assert all(a.nivel_autonomia <= NIVEL_MAXIMO_PLANTILLA for a in p.agentes)
    for s in p.rutinas:
        assert s.rutina.activa is False
        assert s.rutina.clase_accion in {"lectura", "borrador"}
        assert s.rutina.cotizacion_creditos == 0
        assert validar_rutina(s.rutina).valida


def test_listar_en_orden_del_catalogo(flag_on):
    claves = [c for c, _, _ in listar_plantillas()]
    assert claves == ["servicios_profesionales", "comercio_local", "tienda_online", "restaurante"]
    assert all(nombre and desc for _, nombre, desc in listar_plantillas())


def test_chips_son_de_f12_y_no_cobran():
    from agent.primer_valor.logica import CHIPS

    assert set(CHIPS_PRIMER_VALOR) <= set(CHIPS)
    assert "Generar imagen" not in CHIPS_PRIMER_VALOR
    assert "Ver saldo" not in CHIPS_PRIMER_VALOR


def test_nivel_maximo_es_l2():
    assert NIVEL_MAXIMO_PLANTILLA == 2


# ── Validación ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("cambios", "razon"),
    [
        ({"clave": "Con Mayus"}, "clave_invalida"),
        ({"clave": ""}, "clave_invalida"),
        ({"nombre": ""}, "nombre_invalido"),
        ({"nombre": " con espacios "}, "nombre_invalido"),
        ({"area": "x" * 61}, "nombre_invalido"),
        ({"nombre": "con\u200binvisible"}, "nombre_invalido"),
        ({"descripcion": "y" * 201}, "descripcion_invalida"),
        ({"proyectos": ()}, "numero_de_proyectos_invalido"),
        ({"proyectos": ["Lista"]}, "numero_de_proyectos_invalido"),
        ({"proyectos": ("A", "B", "C", "D")}, "numero_de_proyectos_invalido"),
        ({"proyectos": ("A", "a")}, "proyectos_duplicados"),
        ({"proyectos": ("Bien", 3)}, "nombre_de_proyecto_invalido"),
        ({"primer_valor": "Generar imagen"}, "primer_valor_no_permitido"),
        ({"primer_valor": ["Armar seguimiento"]}, "primer_valor_no_permitido"),
        ({"palabras_clave": ["lista"]}, "palabras_clave_invalidas"),
    ],
)
def test_plantillas_invalidas(cambios, razon):
    v = validar_plantilla(replace(_base(), **cambios))
    assert (v.valida, v.razon) == (False, razon)


def test_validar_rechaza_otro_tipo():
    assert validar_plantilla({"clave": "x"}).razon == "plantilla_no_reconocida"


@pytest.mark.parametrize("nivel", [0, 3, 4, True, "2", 2.0])
def test_autonomia_fuera_de_l1_l2_invalida(nivel):
    agentes = (
        AgenteSugerido("Jefe", "responsable", 1),
        AgenteSugerido("Hace", "ejecutor", nivel),
    )
    v = validar_plantilla(replace(_base(), agentes=agentes))
    assert v.razon == "nivel_de_autonomia_no_permitido"


@pytest.mark.parametrize(
    ("agentes", "razon"),
    [
        ((), "numero_de_agentes_invalido"),
        ([AgenteSugerido("A", "responsable")], "numero_de_agentes_invalido"),
        (tuple(AgenteSugerido(f"A{i}", "ejecutor") for i in range(5)), "numero_de_agentes_invalido"),
        (({"nombre": "A"},), "agente_no_reconocido"),
        ((AgenteSugerido("", "responsable"),), "nombre_de_agente_invalido"),
        ((AgenteSugerido("A", "jefe"),), "rol_desconocido"),
        ((AgenteSugerido("A", ["responsable"]),), "rol_desconocido"),
        ((AgenteSugerido("A", "responsable"), AgenteSugerido("a", "ejecutor")), "agentes_duplicados"),
        ((AgenteSugerido("A", "ejecutor"), AgenteSugerido("B", "ejecutor")), "debe_haber_un_responsable"),
        ((AgenteSugerido("A", "responsable"), AgenteSugerido("B", "responsable")), "debe_haber_un_responsable"),
        ((AgenteSugerido("A", "responsable"),), "falta_ejecutor"),
    ],
)
def test_agentes_invalidos(agentes, razon):
    v = validar_plantilla(replace(_base(), agentes=agentes))
    assert (v.valida, v.razon) == (False, razon)


@pytest.mark.parametrize(
    ("rutinas", "razon"),
    [
        ([], "numero_de_rutinas_invalido"),
        (tuple(_rutina_sugerida(id=f"r{i}") for i in range(4)), "numero_de_rutinas_invalido"),
        ((Rutina("r", Disparador("programado", "diaria", hora=9), "x", "lectura", activa=False),), "rutina_no_reconocida"),
        ((RutinaSugerida(_rutina_sugerida().rutina, ""),), "descripcion_de_rutina_invalida"),
        ((_rutina_sugerida(activa=True),), "rutina_activa_en_plantilla"),
        ((_rutina_sugerida(clase_accion="gasto"),), "rutina_con_gasto_o_envio"),
        ((_rutina_sugerida(clase_accion="envio"),), "rutina_con_gasto_o_envio"),
        ((_rutina_sugerida(clase_accion="borrador", cotizacion_creditos=5),), "rutina_invalida:clase_sin_gasto_con_costo"),
        ((_rutina_sugerida(tipo_accion="credenciales"),), "rutina_invalida:tipo_no_permitido_en_rutina"),
        ((_rutina_sugerida(disparador=Disparador("programado", "cada_minuto", hora=9)),), "rutina_invalida:frecuencia_desconocida"),
        ((_rutina_sugerida(id="a"), _rutina_sugerida(id="A")), "rutinas_duplicadas"),
    ],
)
def test_rutinas_invalidas(rutinas, razon):
    v = validar_plantilla(replace(_base(), rutinas=rutinas))
    assert (v.valida, v.razon) == (False, razon)


def test_plantilla_sin_rutinas_es_valida():
    assert validar_plantilla(replace(_base(), rutinas=())).valida


# ── Sugerencia por rubro ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("rubro", "clave"),
    [
        ("Soy abogada", "servicios_profesionales"),
        ("Despacho de CONTABILIDAD", "servicios_profesionales"),
        ("tengo un salón de belleza", "comercio_local"),
        ("barbería en Houston", "comercio_local"),
        ("una cafetería", "restaurante"),
        ("Restaurantes", "restaurante"),
        ("food truck de tacos", "restaurante"),
        ("vendo ropa por Instagram", "tienda_online"),
        ("tienda online de ropa", "tienda_online"),
        ("tienda en línea", "tienda_online"),
        ("Tienda de ropa", "comercio_local"),
    ],
)
def test_sugiere_por_rubro(flag_on, rubro, clave):
    assert sugerir_plantilla(rubro) == clave


@pytest.mark.parametrize(
    "rubro",
    [
        "",
        "   ",
        "fabrico drones",  # no encaja
        "barco",  # "bar" solo cuenta como palabra completa
        "tienda y comida",  # empate entre dos plantillas (6 letras cada una)
        None,
        ["restaurante"],
    ],
)
def test_sin_sugerencia(flag_on, rubro):
    assert sugerir_plantilla(rubro) is None


# ── Propuesta ─────────────────────────────────────────────────────────────


def test_preparar_devuelve_propuesta_valida(flag_on):
    r = preparar_plantilla("comercio_local", zona="America/Chicago", nombre_negocio="  Salón   Luna ")
    assert (r.valido, r.razon) == (True, "ok")
    p = r.propuesta
    assert isinstance(p, PropuestaPlantilla)
    assert p.nombre_negocio == "Salón Luna"
    assert all(s.rutina.disparador.zona == "America/Chicago" for s in p.plantilla.rutinas)
    assert p.huella == huella_propuesta(p.plantilla, p.nombre_negocio)
    # El catálogo no se modifica.
    assert all(s.rutina.disparador.zona == "America/New_York" for s in PLANTILLAS["comercio_local"].rutinas)


def test_preparar_quita_rutinas(flag_on):
    r = preparar_plantilla("restaurante", sin_rutinas=frozenset({"borrador_resenas"}))
    assert r.valido and r.propuesta.plantilla.rutinas == ()


@pytest.mark.parametrize(
    ("args", "kw", "razon"),
    [
        (("inventada",), {}, "plantilla_desconocida"),
        ((["restaurante"],), {}, "plantilla_desconocida"),
        (("restaurante",), {"zona": "Marte/Base"}, "rutina_invalida:zona_invalida"),
        (("restaurante",), {"zona": "America"}, "rutina_invalida:zona_invalida"),
        (("restaurante",), {"nombre_negocio": 123}, "nombre_negocio_invalido"),
        (("restaurante",), {"nombre_negocio": "x" * 61}, "nombre_negocio_invalido"),
        (("restaurante",), {"nombre_negocio": "Luna\x07"}, "nombre_negocio_invalido"),
        (("restaurante",), {"sin_rutinas": ["borrador_resenas"]}, "sin_rutinas_invalido"),
        (("restaurante",), {"sin_rutinas": frozenset({1})}, "sin_rutinas_invalido"),
        (("restaurante",), {"sin_rutinas": frozenset({"no_existe"})}, "rutina_desconocida"),
    ],
)
def test_preparar_rechaza(flag_on, args, kw, razon):
    r = preparar_plantilla(*args, **kw)
    assert (r.valido, r.razon, r.propuesta) == (False, razon, None)


def test_nombre_negocio_vacio_queda_en_none(flag_on):
    assert preparar_plantilla("restaurante", nombre_negocio="   ").propuesta.nombre_negocio is None


def test_huella_cambia_con_cualquier_detalle(flag_on):
    a = preparar_plantilla("restaurante").propuesta
    b = preparar_plantilla("restaurante", nombre_negocio="Luna").propuesta
    c = preparar_plantilla("restaurante", zona="America/Chicago").propuesta
    d = preparar_plantilla("restaurante", sin_rutinas=frozenset({"borrador_resenas"})).propuesta
    assert len({a.huella, b.huella, c.huella, d.huella}) == 4
    assert preparar_plantilla("restaurante").propuesta.huella == a.huella  # determinista


# ── Confirmación ──────────────────────────────────────────────────────────


def test_confirmar_con_la_huella_mostrada(flag_on):
    p = preparar_plantilla("tienda_online").propuesta
    assert confirmar_plantilla(p, p.huella).razon == "ok"


@pytest.mark.parametrize("huella", ["", "0" * 64, None, 123])
def test_confirmar_con_otra_huella(flag_on, huella):
    p = preparar_plantilla("tienda_online").propuesta
    v = confirmar_plantilla(p, huella)
    assert (v.valida, v.razon) == (False, "huella_no_coincide")


def test_propuesta_alterada_tras_mostrarla_no_se_confirma(flag_on):
    p = preparar_plantilla("tienda_online").propuesta
    otros = tuple(replace(a, nombre=a.nombre + " bis") for a in p.plantilla.agentes)
    alterada = replace(p, plantilla=replace(p.plantilla, agentes=otros))
    v = confirmar_plantilla(alterada, p.huella)
    assert (v.valida, v.razon) == (False, "huella_no_coincide")


def test_subir_autonomia_tras_mostrar_es_invalido(flag_on):
    p = preparar_plantilla("tienda_online").propuesta
    agentes = tuple(replace(a, nivel_autonomia=4) for a in p.plantilla.agentes)
    alterada = replace(p, plantilla=replace(p.plantilla, agentes=agentes))
    nueva = huella_propuesta(alterada.plantilla, alterada.nombre_negocio)
    alterada = replace(alterada, huella=nueva)
    v = confirmar_plantilla(alterada, nueva)
    assert (v.valida, v.razon) == (False, "nivel_de_autonomia_no_permitido")


def _con_huella_propia(plantilla, nombre_negocio=None):
    return PropuestaPlantilla(plantilla, nombre_negocio, huella_propuesta(plantilla, nombre_negocio))


@pytest.mark.parametrize("clave", sorted(PLANTILLAS))
def test_confirmar_todo_el_catalogo_con_zona_y_sin_rutinas(flag_on, clave):
    ids = frozenset(s.rutina.id for s in PLANTILLAS[clave].rutinas)
    for kw in ({}, {"zona": "America/Los_Angeles", "nombre_negocio": "Luna"}, {"sin_rutinas": ids}):
        p = preparar_plantilla(clave, **kw).propuesta
        assert confirmar_plantilla(p, p.huella).razon == "ok"


def test_confirmar_rechaza_plantilla_fuera_del_catalogo(flag_on):
    """La huella no prueba origen: una plantilla válida armada a mano no se confirma."""
    p = preparar_plantilla("restaurante").propuesta
    falsa = replace(p.plantilla, clave="inventada")
    assert validar_plantilla(falsa).valida
    alterada = _con_huella_propia(falsa)
    v = confirmar_plantilla(alterada, alterada.huella)
    assert (v.valida, v.razon) == (False, "plantilla_fuera_de_catalogo")


@pytest.mark.parametrize(
    "cambio",
    [
        lambda pl: replace(pl, area="Otra área"),
        lambda pl: replace(pl, agentes=tuple(replace(a, nombre=a.nombre + " bis") for a in pl.agentes)),
        lambda pl: replace(pl, agentes=tuple(replace(a, nivel_autonomia=1) for a in pl.agentes)),
        lambda pl: replace(
            pl,
            rutinas=tuple(replace(s, rutina=replace(s.rutina, tipo_accion="enviar_correo_masivo")) for s in pl.rutinas),
        ),
        lambda pl: replace(pl, rutinas=pl.rutinas + (_rutina_sugerida(),)),
        lambda pl: replace(pl, primer_valor="Programar recordatorio"),
    ],
)
def test_confirmar_rechaza_catalogo_alterado_con_huella_recalculada(flag_on, cambio):
    p = preparar_plantilla("tienda_online").propuesta
    alterada = _con_huella_propia(cambio(p.plantilla))
    assert validar_plantilla(alterada.plantilla).valida
    v = confirmar_plantilla(alterada, alterada.huella)
    assert (v.valida, v.razon) == (False, "plantilla_fuera_de_catalogo")


@pytest.mark.parametrize("nombre", [b"Luna", 123, "", "Luna\x07", "x" * 61, " Luna", "Salón  Luna"])
def test_confirmar_rechaza_nombre_negocio_invalido(flag_on, nombre):
    """Con la huella recalculada o sin poder calcularla: rechaza, nunca lanza."""
    p = preparar_plantilla("restaurante").propuesta
    alterada = replace(p, nombre_negocio=nombre)
    try:
        alterada = replace(alterada, huella=huella_propuesta(alterada.plantilla, nombre))
    except TypeError:
        pass
    v = confirmar_plantilla(alterada, alterada.huella)
    assert (v.valida, v.razon) == (False, "nombre_negocio_invalido")


def test_confirmar_rechaza_otro_tipo(flag_on):
    assert confirmar_plantilla({"huella": "x"}, "x").razon == "propuesta_no_reconocida"


# ── Copy ──────────────────────────────────────────────────────────────────


def test_describir_propuesta(flag_on):
    p = preparar_plantilla("servicios_profesionales", nombre_negocio="Pérez Asesores").propuesta
    t = describir_propuesta(p)
    assert t.startswith("Servicios profesionales · Pérez Asesores\n")
    assert "Área: Clientes" in t
    assert (
        "Coordinación de clientes (responsable, nivel 1: te pide confirmación antes de gastar créditos o enviar algo)"
        in t
    )
    assert "nivel 2: gasta sola hasta 10 créditos por acción; te pide el resto y cualquier envío" in t
    assert "quedan en pausa hasta que las actives" in t
    assert "Primer resultado: Armar seguimiento" in t
    assert t.endswith("Nada se crea hasta que confirmes. Después puedes cambiar todo.")


def test_describir_sin_nombre_ni_rutinas(flag_on):
    p = preparar_plantilla("restaurante", sin_rutinas=frozenset({"borrador_resenas"})).propuesta
    t = describir_propuesta(p)
    assert t.startswith("Restaurante o cafetería\n")
    assert "Rutinas" not in t


@pytest.mark.parametrize("clave", sorted(PLANTILLAS))
def test_copy_sin_emojis_ni_tono_marketinero(flag_on, clave):
    t = describir_propuesta(preparar_plantilla(clave).propuesta)
    assert all(ord(c) < 0x2600 for c in t)
    for prohibido in ("fundador", "te sugerimos", "recomendamos", "¡"):
        assert prohibido not in t.lower()


# ── Aislamiento ───────────────────────────────────────────────────────────

_PROHIBIDOS = (
    "agent.scheduler",
    "agent.automation",
    "agent.memory",
    "agent.main",
    "agent.brain",
    "agent.billing",
    "agent.envio_gate",
    "agent.providers",
    "agent.canales",
    "agent.onboarding",
    "agent.primer_valor",
    "agent.conectores",
    "apscheduler",
    "sqlalchemy",
    "httpx",
)


def test_no_importa_db_envio_billing_ni_cerebro():
    raiz = Path(plantillas.__file__).parent
    for archivo in raiz.glob("*.py"):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            nombres = []
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                nombres = [nodo.module]
            for n in nombres:
                assert not n.startswith(_PROHIBIDOS), f"{archivo.name} importa {n}"


def test_importar_no_arrastra_modulos_pesados():
    codigo = (
        "import sys, agent.plantillas;"
        "print(sorted(m for m in sys.modules if m.startswith(('agent', 'sqlalchemy', 'apscheduler'))))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[1],
    ).stdout
    assert "sqlalchemy" not in salida
    assert "agent.memory" not in salida
    assert "agent.primer_valor" not in salida


def test_no_esta_cableado():
    """Nadie fuera del paquete (y sus tests) importa agent.plantillas todavía."""
    raiz = Path(plantillas.__file__).resolve().parents[1]
    for archivo in raiz.rglob("*.py"):
        if archivo.is_relative_to(Path(plantillas.__file__).parent):
            continue
        texto = archivo.read_text(encoding="utf-8")
        assert "agent.plantillas" not in texto, f"{archivo} importa agent.plantillas"
