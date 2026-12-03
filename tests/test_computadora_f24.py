"""Tests de F24 — computadora propia por agente (política pura).

Sin red, sin DB, sin navegador, 0 USD. Cubre el flag, la validación
fail-closed de la configuración y de las URLs (https, sin IP ni hosts
internos, sin credenciales), el aislamiento por agente, los topes de sesión,
los niveles observar/preparar/actuar, los pasos prohibidos, la inyección desde
la página, la delegación en F1, la vista en vivo, el replay sin PII y su
vencimiento, y que el módulo no está cableado a nada.
"""

import ast
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent.computadora as computadora
from agent.computadora import (
    ACCION_BLOQUEAR,
    ACCION_PEDIR_APROBACION,
    ACCION_PERMITIR,
    TIPOS_BLOQUEADOS,
    TIPOS_PASO,
    ConfigComputadora,
    Decision,
    EstadoSesion,
    Paso,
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
from agent.computadora import politica as pol

_ENV = "DONA_COMPUTADORA_ENABLED"
_ENV_F1 = "DONA_AUTONOMY_ENABLED"
INICIO = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
AHORA = INICIO + timedelta(minutes=5)


@pytest.fixture
def flag_on(monkeypatch):
    """F24 y F1 encendidos: el caso en el que un paso puede permitirse."""
    monkeypatch.setenv(_ENV, "true")
    monkeypatch.setenv(_ENV_F1, "true")


@pytest.fixture
def f1_off(monkeypatch):
    monkeypatch.setenv(_ENV, "true")
    monkeypatch.delenv(_ENV_F1, raising=False)


def _config(**cambios):
    base = dict(
        agente_id="agente-1",
        propietario="ws-1",
        nivel_maximo="observar",
        dominios_permitidos=("usadona.com", "docs.python.org"),
    )
    base.update(cambios)
    return ConfigComputadora(**base)


def _sesion(**cambios):
    base = dict(sesion_id="s1", agente_id="agente-1", inicio=INICIO)
    base.update(cambios)
    return EstadoSesion(**base)


def _paso(tipo="leer_pantalla", url="https://usadona.com/precios", **cambios):
    return Paso(tipo=tipo, url=url, **cambios)


def _decidir(paso=None, config=None, sesion=None, ahora=AHORA, **kw):
    return decidir_paso(
        config=config or _config(),
        sesion=sesion or _sesion(),
        paso=paso or _paso(),
        ahora=ahora,
        **kw,
    )


def _l4():
    return SimpleNamespace(nivel=4, tope_por_accion=None, tope_periodo=None)


# ── Flag ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("valor", ["", "false", "0", "no", "off", "verdadero"])
def test_flag_apagado_por_defecto_y_valores_falsos(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert computadora_habilitada() is False


@pytest.mark.parametrize("valor", ["true", "1", "yes", "on", " TRUE "])
def test_flag_valores_verdaderos(monkeypatch, valor):
    monkeypatch.setenv(_ENV, valor)
    assert computadora_habilitada() is True


def test_flag_apagado_bloquea_todo(monkeypatch):
    monkeypatch.delenv(_ENV, raising=False)
    monkeypatch.setenv(_ENV_F1, "true")
    assert _decidir() == Decision(ACCION_BLOQUEAR, "flag_apagado")
    d = decidir_inicio(config=_config(), cotizacion_creditos=0, sesiones_activas_agente=0)
    assert d == Decision(ACCION_BLOQUEAR, "flag_apagado")
    assert puede_ver_en_vivo(config=_config(), solicitante="ws-1") is False


# ── Dominios y URLs ───────────────────────────────────────────────────────


@pytest.mark.parametrize("host", ["usadona.com", "docs.python.org", "a-b.co.uk", "x1.io"])
def test_dominio_valido(host):
    assert validar_dominio(host).valida


@pytest.mark.parametrize(
    "host,razon",
    [
        ("", "dominio_vacio"),
        (None, "dominio_vacio"),
        (["usadona.com"], "dominio_vacio"),
        ("UsaDona.com", "dominio_no_normalizado"),
        (" usadona.com", "dominio_no_normalizado"),
        ("usadoña.com", "dominio_no_normalizado"),
        ("*.usadona.com", "dominio_invalido"),
        ("127.0.0.1", "dominio_es_ip"),
        ("::1", "dominio_es_ip"),
        ("localhost", "dominio_interno"),
        ("router.local", "dominio_interno"),
        ("metadata.google.internal", "dominio_interno"),
        ("usadona", "dominio_invalido"),
        ("-mal.com", "dominio_invalido"),
        ("mal_.com", "dominio_invalido"),
        ("a..com", "dominio_invalido"),
        ("1.2.3.999", "dominio_invalido"),
        ("a" * 64 + ".com", "dominio_invalido"),
    ],
)
def test_dominio_invalido(host, razon):
    v = validar_dominio(host)
    assert not v.valida
    assert v.razon == razon


@pytest.mark.parametrize(
    "url,host",
    [
        ("https://usadona.com", "usadona.com"),
        ("https://usadona.com/precios?x=1#a", "usadona.com"),
        ("https://usadona.com:443/", "usadona.com"),
        ("https://usadona.com./", "usadona.com"),
        ("https://USADONA.com/", "usadona.com"),
    ],
)
def test_host_de_url_aceptada(url, host):
    assert host_de_url(url) == host


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        123,
        "http://usadona.com",
        "ftp://usadona.com",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://user:clave@usadona.com/",
        "https://usadona.com@evil.com/",
        "https://usadona.com:8443/",
        "https://usadona.com:99999/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://localhost/",
        "https://servidor.internal/",
        "https://usadona.com/a b",
        "https://usadona.com\\@evil.com/",
        "https://usadona.com/\n",
        "https://" + "a" * 2050 + ".com",
        "https:///sin-host",
    ],
)
def test_host_de_url_rechazada(url):
    assert host_de_url(url) is None


# ── Validación de la configuración ────────────────────────────────────────


def test_config_por_defecto_valida():
    assert validar_config(ConfigComputadora("agente-1", "ws-1")).valida
    assert ConfigComputadora("a", "b").nivel_maximo == "observar"


@pytest.mark.parametrize(
    "cambios,razon",
    [
        ({"agente_id": ""}, "agente_invalido"),
        ({"agente_id": None}, "agente_invalido"),
        ({"propietario": "  "}, "propietario_invalido"),
        ({"nivel_maximo": "critico"}, "nivel_invalido"),
        ({"nivel_maximo": ["observar"]}, "nivel_invalido"),
        ({"dominios_permitidos": ["usadona.com"]}, "dominios_invalidos"),
        ({"dominios_permitidos": ("*.usadona.com",)}, "dominios_invalidos"),
        ({"dominios_permitidos": ("localhost",)}, "dominios_invalidos"),
        ({"dominios_permitidos": ("usadona.com", "usadona.com")}, "dominios_repetidos"),
        (
            {"dominios_permitidos": tuple(f"d{i}.com" for i in range(pol.MAX_DOMINIOS + 1))},
            "dominios_invalidos",
        ),
        ({"max_minutos": 0}, "max_minutos_invalido"),
        ({"max_minutos": pol.MAX_MINUTOS_SESION + 1}, "max_minutos_invalido"),
        ({"max_minutos": True}, "max_minutos_invalido"),
        ({"max_paginas": 0}, "max_paginas_invalido"),
        ({"max_paginas": 1.5}, "max_paginas_invalido"),
        ({"retencion_replay_dias": 0}, "retencion_invalida"),
        ({"retencion_replay_dias": pol.MAX_RETENCION_REPLAY + 1}, "retencion_invalida"),
    ],
)
def test_config_invalida(cambios, razon):
    v = validar_config(_config(**cambios))
    assert not v.valida
    assert v.razon == razon


def test_config_no_reconocida():
    assert validar_config(SimpleNamespace(agente_id="a")).razon == "config_no_reconocida"


# ── Abrir la sesión ───────────────────────────────────────────────────────


def test_inicio_con_f1_apagado_pide_aprobacion(f1_off):
    d = decidir_inicio(config=_config(), cotizacion_creditos=5, sesiones_activas_agente=0)
    assert d.accion == ACCION_PEDIR_APROBACION


def test_inicio_l1_pide_aprobacion(flag_on):
    d = decidir_inicio(config=_config(), cotizacion_creditos=5, sesiones_activas_agente=0)
    assert d == Decision(ACCION_PEDIR_APROBACION, "nivel_1_o_sin_config")


def test_inicio_l4_dentro_del_tope_se_permite(flag_on):
    d = decidir_inicio(
        config=_config(),
        cotizacion_creditos=5,
        sesiones_activas_agente=0,
        config_autonomia=_l4(),
    )
    assert d.accion == ACCION_PERMITIR


def test_inicio_es_gasto_y_respeta_tope_diario(flag_on):
    d = decidir_inicio(
        config=_config(),
        cotizacion_creditos=10,
        sesiones_activas_agente=0,
        config_autonomia=_l4(),
        consumo_periodo_creditos=95,
    )
    assert d == Decision(ACCION_PEDIR_APROBACION, "supera_tope_diario")


def test_una_sola_sesion_por_agente(flag_on):
    d = decidir_inicio(
        config=_config(),
        cotizacion_creditos=0,
        sesiones_activas_agente=1,
        config_autonomia=_l4(),
    )
    assert d == Decision(ACCION_BLOQUEAR, "ya_tiene_sesion_activa")


@pytest.mark.parametrize(
    "kw,razon",
    [
        ({"cotizacion_creditos": -1}, "cotizacion_invalida"),
        ({"cotizacion_creditos": 2.5}, "cotizacion_invalida"),
        ({"cotizacion_creditos": True}, "cotizacion_invalida"),
        ({"sesiones_activas_agente": -1}, "contador_invalido"),
        ({"sesiones_activas_agente": None}, "contador_invalido"),
    ],
)
def test_inicio_entradas_invalidas(flag_on, kw, razon):
    base = dict(config=_config(), cotizacion_creditos=0, sesiones_activas_agente=0)
    base.update(kw)
    assert decidir_inicio(**base) == Decision(ACCION_BLOQUEAR, razon)


def test_inicio_config_invalida(flag_on):
    d = decidir_inicio(
        config=_config(nivel_maximo="x"), cotizacion_creditos=0, sesiones_activas_agente=0
    )
    assert d == Decision(ACCION_BLOQUEAR, "config_invalida:nivel_invalido")


# ── Pasos: camino feliz y F1 ──────────────────────────────────────────────


def test_observar_en_dominio_permitido_se_permite(flag_on):
    d = _decidir()
    assert d == Decision(ACCION_PERMITIR, "clase_lectura_o_borrador", "computadora:s1:0")


def test_con_f1_apagado_todo_paso_pide_aprobacion(f1_off):
    d = _decidir()
    assert d == Decision(ACCION_PEDIR_APROBACION, "autonomia_desactivada", "computadora:s1:0")


def test_preparar_es_borrador_y_requiere_nivel(flag_on):
    paso = _paso("escribir_borrador")
    assert _decidir(paso).razon == "supera_nivel"
    d = _decidir(paso, config=_config(nivel_maximo="preparar"))
    assert d.accion == ACCION_PERMITIR


@pytest.mark.parametrize("tipo", ["enviar_formulario", "publicar", "subir_archivo"])
def test_actuar_siempre_pide_aprobacion_aunque_f1_este_en_l4(flag_on, tipo):
    cfg = _config(nivel_maximo="actuar")
    d = _decidir(_paso(tipo), config=cfg, config_autonomia=_l4())
    assert d == Decision(ACCION_PEDIR_APROBACION, "efecto_externo", "computadora:s1:0")


@pytest.mark.parametrize("tipo", ["enviar_formulario", "publicar", "subir_archivo"])
def test_actuar_sobre_nivel_observar_se_bloquea(flag_on, tipo):
    assert _decidir(_paso(tipo)).razon == "supera_nivel"


@pytest.mark.parametrize("tipo", sorted(TIPOS_BLOQUEADOS))
def test_tipos_prohibidos_se_bloquean_en_cualquier_nivel(flag_on, tipo):
    cfg = _config(nivel_maximo="actuar")
    d = _decidir(_paso(tipo), config=cfg, config_autonomia=_l4())
    assert d.accion == ACCION_BLOQUEAR
    assert d.razon == "tipo_prohibido"


def test_listas_de_tipos_no_se_solapan():
    assert not set(TIPOS_PASO) & TIPOS_BLOQUEADOS
    assert set(TIPOS_PASO.values()) <= set(pol.NIVELES)


@pytest.mark.parametrize("tipo", ["ejecutar_js", "Abrir_url", "", None, ["abrir_url"]])
def test_tipo_desconocido_se_bloquea(flag_on, tipo):
    d = _decidir(_paso(tipo))
    assert d.accion == ACCION_BLOQUEAR
    assert d.razon in {"tipo_desconocido", "paso_invalido"}


# ── Pasos: inyección y origen ─────────────────────────────────────────────


def test_paso_propuesto_por_la_pagina_se_bloquea(flag_on):
    d = _decidir(_paso(origen="pagina"), config_autonomia=_l4())
    assert d == Decision(ACCION_BLOQUEAR, "instruccion_de_pagina", "computadora:s1:0")


@pytest.mark.parametrize("origen", ["sistema", "", None, ["agente"]])
def test_origen_desconocido_se_bloquea(flag_on, origen):
    assert _decidir(_paso(origen=origen)).razon == "origen_desconocido"


def test_origen_usuario_se_permite(flag_on):
    assert _decidir(_paso(origen="usuario")).accion == ACCION_PERMITIR


# ── Pasos: dominio y URL ──────────────────────────────────────────────────


def test_dominio_fuera_de_lista_pide_aprobacion(flag_on):
    d = _decidir(_paso("abrir_url", "https://ejemplo.com/"), config_autonomia=_l4())
    assert d == Decision(ACCION_PEDIR_APROBACION, "dominio_fuera_de_lista", "computadora:s1:0")


def test_subdominio_no_hereda_el_permiso(flag_on):
    d = _decidir(_paso(url="https://evil.usadona.com/"))
    assert d.razon == "dominio_fuera_de_lista"


def test_redireccion_a_otro_dominio_no_pasa_sola(flag_on):
    # Un paso de lectura tras una redirección lleva la URL nueva: no se permite solo.
    d = _decidir(_paso("leer_pantalla", "https://otro-sitio.com/login"))
    assert d.accion == ACCION_PEDIR_APROBACION


@pytest.mark.parametrize(
    "url", ["http://usadona.com/", "https://127.0.0.1/", "https://a:b@usadona.com/", None]
)
def test_url_invalida_se_bloquea(flag_on, url):
    assert _decidir(_paso(url=url)).razon == "url_invalida"


def test_lista_vacia_todo_dominio_pide_aprobacion(flag_on):
    d = _decidir(config=_config(dominios_permitidos=()))
    assert d.razon == "dominio_fuera_de_lista"


# ── Pasos: sesión y topes ─────────────────────────────────────────────────


def test_sesion_de_otro_agente_se_bloquea(flag_on):
    d = _decidir(sesion=_sesion(agente_id="agente-2"))
    assert d == Decision(ACCION_BLOQUEAR, "sesion_de_otro_agente")


@pytest.mark.parametrize(
    "sesion",
    [None, SimpleNamespace(sesion_id="s1", agente_id="agente-1"), "s1"],
)
def test_sesion_invalida(flag_on, sesion):
    d = decidir_paso(config=_config(), sesion=sesion, paso=_paso(), ahora=AHORA)
    assert d.razon == "sesion_invalida"


def test_sesion_id_vacio(flag_on):
    assert _decidir(sesion=_sesion(sesion_id=" ")).razon == "sesion_invalida"


@pytest.mark.parametrize("cambios", [{"pasos": -1}, {"paginas": -2}, {"pasos": 1.0}])
def test_contadores_invalidos(flag_on, cambios):
    assert _decidir(sesion=_sesion(**cambios)).razon == "contador_invalido"


def test_tiempo_agotado(flag_on):
    d = _decidir(ahora=INICIO + timedelta(minutes=15, seconds=1))
    assert d.accion == ACCION_BLOQUEAR
    assert d.razon == "tiempo_agotado"
    assert _decidir(ahora=INICIO + timedelta(minutes=15)).accion == ACCION_PERMITIR


def test_reloj_sin_zona_o_hacia_atras(flag_on):
    assert _decidir(ahora=datetime(2026, 12, 3, 15, 5)).razon == "reloj_sin_zona"
    assert _decidir(sesion=_sesion(inicio=datetime(2026, 12, 3))).razon == "reloj_sin_zona"
    assert _decidir(ahora=INICIO - timedelta(seconds=1)).razon == "reloj_invalido"


def test_tope_de_pasos(flag_on):
    d = _decidir(sesion=_sesion(pasos=pol.MAX_PASOS_SESION))
    assert d.razon == "tope_pasos"


def test_tope_de_paginas_solo_frena_abrir_url(flag_on):
    sesion = _sesion(paginas=10, pasos=10)
    assert _decidir(_paso("abrir_url"), sesion=sesion).razon == "tope_paginas"
    assert _decidir(_paso("leer_pantalla"), sesion=sesion).accion == ACCION_PERMITIR


def test_clave_idempotente_por_numero_de_paso(flag_on):
    assert clave_paso("s1", 3) == "computadora:s1:3"
    assert _decidir(sesion=_sesion(pasos=3)).clave == "computadora:s1:3"


def test_config_invalida_bloquea_el_paso(flag_on):
    d = _decidir(config=_config(max_minutos=0))
    assert d == Decision(ACCION_BLOQUEAR, "config_invalida:max_minutos_invalido")


# ── Vista en vivo ─────────────────────────────────────────────────────────


def test_solo_el_dueno_ve_en_vivo(flag_on):
    assert puede_ver_en_vivo(config=_config(), solicitante="ws-1") is True
    assert puede_ver_en_vivo(config=_config(), solicitante="ws-2") is False
    assert puede_ver_en_vivo(config=_config(), solicitante="") is False
    assert puede_ver_en_vivo(config=_config(), solicitante=None) is False
    assert puede_ver_en_vivo(config=_config(propietario=""), solicitante="") is False


# ── Replay ────────────────────────────────────────────────────────────────


def test_evento_replay_guarda_host_no_url_y_redacta_pii():
    paso = _paso(
        "escribir_borrador",
        "https://usadona.com/reset?token=abc123secreto",
        texto="Escríbele a juan.perez@example.com o al +13055551234",
    )
    decision = Decision(ACCION_PERMITIR, "clase_lectura_o_borrador", "computadora:s1:0")
    evento = evento_replay(paso=paso, decision=decision, momento=AHORA)
    assert evento["host"] == "usadona.com"
    assert "abc123secreto" not in str(evento)
    assert "juan.perez@example.com" not in evento["texto"]
    assert "3055551234" not in evento["texto"]
    assert evento["accion"] == ACCION_PERMITIR
    assert evento["clave"] == "computadora:s1:0"
    assert evento["momento"] == AHORA.isoformat()


def test_evento_replay_trunca_y_tolera_entradas_raras():
    paso = Paso(tipo=None, url="http://x", texto="a" * 5000)
    evento = evento_replay(
        paso=paso, decision=Decision(ACCION_BLOQUEAR, "paso_invalido"), momento=None
    )
    assert len(evento["texto"]) == pol.MAX_TEXTO_REPLAY
    assert evento["host"] is None
    assert evento["tipo"] is None
    assert evento["momento"] is None
    paso_sin_texto = Paso(tipo="leer_pantalla", url="https://usadona.com", texto=None)
    assert (
        evento_replay(paso=paso_sin_texto, decision=Decision("bloquear", "x"), momento=AHORA)[
            "texto"
        ]
        == ""
    )


def test_replay_vence_a_los_dias_configurados():
    creado = INICIO
    assert (
        replay_vencido(creado_en=creado, ahora=creado + timedelta(days=29), retencion_dias=30)
        is False
    )
    assert (
        replay_vencido(creado_en=creado, ahora=creado + timedelta(days=30), retencion_dias=30)
        is True
    )


@pytest.mark.parametrize(
    "creado_en,ahora,dias",
    [
        (datetime(2026, 12, 1), AHORA, 30),
        (INICIO, datetime(2026, 12, 3), 30),
        (INICIO + timedelta(days=1), INICIO, 30),
        (INICIO, AHORA, 0),
        (INICIO, AHORA, 91),
        (INICIO, AHORA, "30"),
        (None, AHORA, 30),
    ],
)
def test_replay_ante_la_duda_se_borra(creado_en, ahora, dias):
    assert replay_vencido(creado_en=creado_en, ahora=ahora, retencion_dias=dias) is True


# ── Copy ──────────────────────────────────────────────────────────────────


def test_copy_de_niveles():
    for nivel in pol.NIVELES:
        assert describir_nivel(nivel) != "Nivel no reconocido."
    assert "aprobación" in describir_nivel("actuar")
    assert describir_nivel("critico") == "Nivel no reconocido."
    assert describir_nivel(["x"]) == "Nivel no reconocido."


# ── Aislamiento del módulo ────────────────────────────────────────────────

_PROHIBIDOS = (
    "agent.main",
    "agent.brain",
    "agent.billing",
    "agent.envio_gate",
    "agent.providers",
    "agent.web_agent",
    "agent.memory",
    "playwright",
    "sqlalchemy",
    "httpx",
)


def test_no_importa_navegador_db_envio_ni_billing():
    raiz = Path(computadora.__file__).parent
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
        "import sys, agent.computadora;"
        "print(sorted(m for m in sys.modules if m.startswith(('agent', 'sqlalchemy', 'playwright'))))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[1],
    ).stdout
    assert "sqlalchemy" not in salida
    assert "playwright" not in salida
    assert "agent.web_agent" not in salida
    assert "agent.memory" not in salida


def test_nada_cablea_la_computadora():
    raiz = Path(__file__).resolve().parents[1] / "agent"
    for nombre in ("main.py", "brain.py", "scheduler.py"):
        assert "computadora" not in (raiz / nombre).read_text(encoding="utf-8")
    for archivo in (raiz / "web_agent").rglob("*.py"):
        assert "agent.computadora" not in archivo.read_text(encoding="utf-8")
