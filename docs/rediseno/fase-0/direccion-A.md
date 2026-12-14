# Dirección A — Dona, la asistente del negocio pequeño

**Borrador de una página · Fase 0 · 14 dic 2026**

## A quién sirve
Dueños de negocios pequeños de latinos en EE. UU. y Latinoamérica (tiendas, servicios, belleza, comida, oficios) que hoy llevan ventas, cobros y citas en WhatsApp y cuadernos. No son personas técnicas: quieren saber "qué pasó ayer" y "qué hago hoy", y aprobar con un toque. Español con tú.

## La promesa en una línea
**"Dona lleva el día de tu negocio: te dice qué importa hoy, prepara el trabajo y tú solo apruebas."**

## Pantallas principales (menú de 6, el que ya asumen las fases 3 y 4)
| Entrada | Qué es | Qué muestra |
|---|---|---|
| **Hoy** | La portada (no un tablero de números) | Resumen del día en 2–3 frases; hasta 5 tarjetas de sugerencias descartables, cada una con su "por qué" y su siguiente paso; "Por aprobar"; cobros y citas del día; estado vacío tranquilo ("todo al día"). |
| **Chat** | Pedirle cosas a Dona | Respuestas con tarjetas y botones (gráfica, borrador, "Aprobar"); pregunta aclaratoria en vez de adivinar; memoria visible. |
| **Acciones** | Cola de aprobaciones (une Oportunidades) | Borrador con vista previa, costo en créditos, riesgo, si se puede deshacer, "Aprobar / Editar / Rechazar". |
| **Resultados** | Cómo va el negocio (une Analítica y Reportes) | Ventas, gastos, utilidad, pedidos, cobros pendientes; mes / semana; cifras redondeadas. |
| **Biblioteca** | Lo que Dona creó (antes Galería) | Publicaciones, documentos, imágenes, listas de clientes. |
| **Ajustes** | Cuenta | Plan y créditos, "Lo que Dona sabe de tu negocio" (memoria editable), integraciones (Gmail, Calendario, WhatsApp), permisos y límites de gasto. |

## Qué se queda y qué se va del código actual
- **Se queda (se rediseña):** shell con `?s=` en la URL; Action Center y sus niveles de riesgo LOW/MEDIUM/HIGH/CRITICAL; Oportunidades (se vuelve las tarjetas de "Hoy" y de "Acciones"); Reportes/Analítica (fusión); Chat con texto, imagen y voz; Galería → Biblioteca; portal de Stripe y paquetes de créditos (dentro de Ajustes); tour; las 8 suites de pruebas de secciones.
- **Se va o se esconde:** selector y comparador de modelos (`selector-modelo`, `comparacion-modelos`, hoy solo muestra "Automático"); `plan-vivo-panel` como pantalla propia (puede vivir dentro del Chat); nombres de modelos y códigos internos ("gen_video (150cr)", "dry-run") detrás de una capa de traducción; gráfico de barras de créditos actual; colores viejos y los 5 SVG de plantilla; `framer-motion` o `gsap` (una sola librería de animación).
- **Se añade (solo interfaz con datos de ejemplo, como pide Fase 4):** resumen del día, vista previa del borrador, sugerencias descartables con motivo, chat con tarjetas, "Lo que Dona sabe de tu negocio", Ctrl+K.

## Patrones de la investigación que usa
(a) Hoy como lista de ideas priorizadas — Square, Shopify. (b) Propone → revisa → aprueba con borrador sin publicar — Square, Shopify, Mercury, Ramp. (c) Tarjetas descartables con motivo opcional — Shopify, Linear. (d) Respuestas con tarjetas y botones — Square, Shopify. (e) Memoria editable con resumen y "no vuelvas a mencionar" — ChatGPT, Notion, Ramp. (f) Plan y créditos con saldo visible y fecha de renovación — Shopify, Square, Stripe. Detalle y fuentes en `investigacion.md`.

## Riesgos
1. **Cobros y citas hoy no tienen respaldo web:** el panel actual no tiene cobros; la integración con Google Calendar existe en el backend (zona gris) pero "Conectar" está desactivado en la web. En Fase 4 serían solo maquetas con datos de ejemplo → riesgo de **prometer lo que aún no existe** (regla: sin cifras inventadas).
2. **Choca con el texto de visión actual:** `DONA_CANONICAL_CONTEXT.md` dice "plataforma-agente multimodelo" y "no es un chat/CRM"; `landing/lib/planes.ts` promete "Studio, Flow y Memory". Hay que reescribir ambos (el brief ya prevé que Claude Code actualice docs/vision y AGENTS.md tras la puerta) y alinear el copy de planes más adelante.
3. Sugerencias proactivas necesitan datos reales (ventas, clientes); con poco historial el "Hoy" queda vacío → diseñar el estado vacío y el primer día.
4. Los créditos siguen existiendo: hay que mostrar costo antes de aprobar, sin asustar.

## Esfuerzo aproximado (estimación mía, no medida)
Medio. Menú 9→6 y fusiones: reutiliza lógica y pruebas existentes. Aproximadamente: Fase 2 (sistema) 1–2 PRs; Fase 3 seis PRs (una por pantalla); Fase 4 cinco o seis PRs pequeñas. Lo más pesado: dividir `dashboard-client.tsx` (1,189 líneas) y `seccion-chat.tsx` (841).

## Encaje con las fases siguientes
Es la que asumen las Fases 3 y 4 tal como están escritas (menú Hoy, Chat, Acciones, Resultados, Biblioteca, Ajustes).
