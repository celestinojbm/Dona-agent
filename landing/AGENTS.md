# AGENTS.md — Landing de Dona

Estas instrucciones aplican dentro de `landing/`.

## Contexto de producto — Dirección B

Celestino eligió la **dirección B**: Dona es una **plataforma multimodelo**
(Estudio, Flujos, créditos). Es la única dirección válida para la landing y el
panel. Fuente de la decisión:
[`../docs/rediseno/fase-0/README.md`](../docs/rediseno/fase-0/README.md).
Antes de cambios visuales, UX o copy, lee:

- `../docs/vision/DONA_LANDING_PREMIUM_REDESIGN_BRIEF.md` — la dirección B
  completa. Manda en público, promesa, menú y copy.
- `../docs/vision/DONA_CANONICAL_CONTEXT.md` — permisos, créditos, riesgo y
  legal. Aún no está actualizado a la dirección B: si choca con ella en
  público, promesa o menú, sigue la dirección B y señala la contradicción en
  el PR.
- `../AGENTS.md`

### A quién sirve

Creadores, agencias pequeñas y emprendedores que ya usan herramientas
digitales. Foco inicial: latinos en EE. UU. y Latinoamérica. En español y
tuteando siempre.

No presentes a Dona como asistente de un negocio pequeño (portada «Hoy»,
cobros, citas). Esa dirección está descartada.

### La promesa

Texto exacto:

> Crea contenido y automatiza tareas con distintos modelos de IA desde un solo lugar. Conoce el costo antes de empezar.

No escribas «todos los mejores modelos» ni «pagando solo lo que usas».

### Menú del panel — PROPUESTA

**PROPUESTA pendiente de aprobación de Celestino para las Fases 3 y 4. No la
implementes hasta que esté aprobada.**

1. **Estudio** — con el chat como panel lateral.
2. **Flujos**
3. **Biblioteca**
4. **Aprobaciones**
5. **Créditos y uso**
6. **Ajustes** — plan, integraciones, memoria del negocio y permisos.

### Principios

- El costo en créditos se ve antes de cada ejecución.
- El selector de modelo trae «Automático» por defecto.
- Las acciones con riesgo pasan por Aprobaciones con vista previa.
- No se muestra ningún código interno en la interfaz.
- No se muestra ningún control que no funcione de verdad.

### Nota honesta

Estudio y Flujos todavía no existen en el panel, y el backend aún no aplica la
elección de modelo (`aplicaEnChat=false` en `lib/modelos-chat.ts`). Hasta
entonces son solo diseño con datos de ejemplo: márcalos como ejemplo y no los
presentes como funcionalidad disponible.

### Estilo visual

Premium, clara, moderna, editorial; tecnológica pero humana. Más estudio de
creación que chatbot. Canva no es referencia de identidad visual; referencias
de patrón: Linear, Stripe, Raycast/Vercel, Higgsfield, Kittl, Luma. WhatsApp
puede aparecer como canal de entrada, no como el producto.

<!-- BEGIN:nextjs-agent-rules -->
# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
<!-- END:nextjs-agent-rules -->
