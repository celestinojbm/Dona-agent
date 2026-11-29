"""REVOKEs de arranque para las tablas de las migraciones 005–011.

Prod no corre `alembic upgrade head`: create_all crea las tablas y
`_MIGRACIONES` solo hace ENABLE ROW LEVEL SECURITY. Sin el REVOKE, anon y
authenticated conservan los grants por defecto de Supabase, incluida la
secuencia de `lista_espera`. Estos tests no tocan una base real.
"""

from __future__ import annotations

import pytest

from agent.rls_policy import (
    ROLES_NAVEGADOR,
    TABLAS_REVOKE_ARRANQUE,
    TABLAS_RLS,
    sentencias_revocar_arranque,
)

_TABLAS_005_011 = {
    "uso_proveedor_accion",
    "autonomia_por_accion",
    "autorizaciones_accion",
    "reservas_credito",
    "plan_tarea",
    "notificaciones_plan",
    "onboarding_primer_valor",
    "eventos_onboarding",
    "preferencia_modelo",
    "lista_espera",
    "lista_espera_limite",
}


def test_lista_espera_esta_en_la_politica_rls():
    assert "lista_espera" in TABLAS_RLS
    assert "lista_espera_limite" in TABLAS_RLS


def test_revocar_arranque_cubre_las_tablas_005_a_011():
    assert set(TABLAS_REVOKE_ARRANQUE) == _TABLAS_005_011
    assert len(TABLAS_REVOKE_ARRANQUE) == len(set(TABLAS_REVOKE_ARRANQUE))


def test_cada_tabla_revoca_tabla_y_secuencia_sin_reabrir():
    sentencias = sentencias_revocar_arranque()
    assert sentencias == sentencias_revocar_arranque()
    assert len(sentencias) == len(TABLAS_REVOKE_ARRANQUE) * 2
    for tabla in TABLAS_REVOKE_ARRANQUE:
        de_tabla = [
            s
            for s in sentencias
            if f"to_regclass('public.{tabla}')" in s and f'ON TABLE "{tabla}"' in s
        ]
        de_seq = [s for s in sentencias if f"pg_get_serial_sequence('\"{tabla}\"'" in s]
        assert len(de_tabla) == 1
        assert len(de_seq) == 1
        for sentencia in (de_tabla[0], de_seq[0]):
            assert sentencia.startswith("DO $$")
            assert "to_regclass" in sentencia
            assert "GRANT" not in sentencia
            for rol in ROLES_NAVEGADOR:
                assert f"rolname = '{rol}'" in sentencia
                assert "REVOKE ALL" in sentencia
        assert "ON SEQUENCE" in de_seq[0]
        assert "column_name = 'id'" in de_seq[0]
        assert "seq IS NULL" in de_seq[0]
        # lista_espera_limite no tiene secuencia: el bloque debe poder salir
        # antes de pg_get_serial_sequence si no hay columna id.
        assert de_seq[0].index("column_name = 'id'") < de_seq[0].index("pg_get_serial_sequence")


def test_nombre_de_tabla_no_interpolable():
    with pytest.raises(ValueError):
        sentencias_revocar_arranque(("lista_espera; DROP TABLE mensajes",))


class _Conn:
    def __init__(self, ejecutadas: list[str]) -> None:
        self._ejecutadas = ejecutadas

    async def execute(self, stmt) -> None:
        self._ejecutadas.append(getattr(stmt, "text", str(stmt)))


class _Begin:
    def __init__(self, ejecutadas: list[str]) -> None:
        self._ejecutadas = ejecutadas

    async def __aenter__(self) -> _Conn:
        return _Conn(self._ejecutadas)

    async def __aexit__(self, *args) -> bool:
        return False


def _parchear_engine(monkeypatch, memory, ejecutadas: list[str]) -> None:
    class _Engine:
        def begin(self):
            return _Begin(ejecutadas)

    # AsyncEngine.begin es de solo lectura; se sustituye el engine entero.
    monkeypatch.setattr(memory, "engine", _Engine())


@pytest.mark.asyncio
async def test_migrar_columnas_en_postgres_aplica_los_revokes(monkeypatch):
    import agent.memory as memory

    ejecutadas: list[str] = []
    monkeypatch.setattr(memory, "_ES_POSTGRES", True)
    _parchear_engine(monkeypatch, memory, ejecutadas)

    await memory._migrar_columnas()

    texto = "\n".join(ejecutadas)
    for sentencia in sentencias_revocar_arranque():
        assert sentencia in texto


@pytest.mark.asyncio
async def test_migrar_columnas_en_sqlite_no_aplica_los_revokes(monkeypatch):
    import agent.memory as memory

    ejecutadas: list[str] = []
    monkeypatch.setattr(memory, "_ES_POSTGRES", False)
    _parchear_engine(monkeypatch, memory, ejecutadas)

    await memory._migrar_columnas()

    texto = "\n".join(ejecutadas)
    assert "REVOKE ALL" not in texto
    assert all("pg_get_serial_sequence" not in sql for sql in ejecutadas)
    assert any(
        "ALTER TABLE lista_espera ENABLE ROW LEVEL SECURITY" in sql for sql in ejecutadas
    )
