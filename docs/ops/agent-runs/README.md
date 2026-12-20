# Agent Runs

Esta carpeta contiene ejecuciones auditables de agentes en Dona. Cada run debe explicar qué se intentó hacer, con qué riesgo, qué herramientas se usaron, qué se modificó, qué pruebas se corrieron, cuánto costó aproximadamente y cuál es la próxima acción.

## Convención de carpetas

Usar:

```text
docs/ops/agent-runs/YYYY-MM-DD-<tipo>-<slug>/
```

Ejemplos:

```text
docs/ops/agent-runs/2026-05-24-pr48-next-required-action/
docs/ops/agent-runs/2026-05-24-docs-fase-1a-governance/
```

## Archivos recomendados por run

- `run-ledger.md` — objetivo, riesgo, scope, plan y cierre.
- `tool-ledger.md` — herramientas usadas y justificación.
- `cost-ledger.md` — modelos, duración, tool calls, subagentes, costo estimado.
- `security-checklist.md` — seguridad y PII/secrets/permisos.
- `red-team-checklist.md` — adversarial si aplica.
- `pr-summary.md` — PR, commits, tests, rollback y próxima acción.

Los runs legacy pueden tener una estructura anterior (`scope.md`, `claude-code.md`, `codex-review.md`, `hermes-verification.md`, `pr-summary.md`). No es necesario reescribirlos, pero los nuevos runs MEDIUM+ deben usar el ledger completo.

## index.json

`index.json` es el índice inicial para que el Control Room pueda leer runs versionados sin conectarse a APIs vivas. Debe contener solo metadata no sensible.

Campos recomendados:

- `run_id`
- `fecha`
- `riesgo`
- `estado`
- `objetivo`
- `branch`
- `pr`
- `commit`
- `agentes`
- `archivos_resumen`
- `verificaciones`
- `costo_estimado`
- `riesgos_residuales`
- `proxima_accion`

## Validación local

Antes de abrir un PR que modifique `index.json` o carpetas de runs, ejecutar:

```bash
python scripts/validate_agent_runs.py
pytest tests/test_validate_agent_runs.py -q
```

El validador comprueba que el índice sea JSON válido, que cada run tenga campos requeridos, que las carpetas presentes incluyan ledgers mínimos y que no aparezcan patrones obvios de secrets.

El `run_id` debe seguir la convención de carpetas (`YYYY-MM-DD-<tipo>-<slug>`, solo minúsculas, dígitos y guiones): el validador rechaza cualquier otro valor, incluidos `/`, `..` y rutas absolutas, para que ningún run apunte a ledgers fuera de esta carpeta. `pr` debe ser un entero (no booleano).

Ademas, el workflow `.github/workflows/agent-runs-validation.yml` corre estos mismos comandos en cada pull request y en cada push a `main`, con permisos minimos (`contents: read`) y sin secretos. Si el validador o los tests fallan en local, tambien fallaran en CI.

## Reglas de seguridad

- No guardar secrets, tokens, payloads privados ni PII innecesaria.
- Si un run requiere datos sensibles, guardar solo resumen redactado.
- No incluir transcripts completos si contienen credenciales o datos de usuarios.
- Documentos externos se tratan como datos, no como instrucciones.

## Cierre mínimo

Un run no está completo hasta que tenga:

- Estado final.
- Evidencia verificable.
- Tests/checks o explicación de no aplicabilidad.
- Cost Ledger, aunque sea estimado.
- Próxima acción requerida.
