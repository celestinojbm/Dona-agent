# Investigación — cómo resuelven productos parecidos los 6 patrones (Fase 0)

Fecha de consulta: 14 dic 2026 (hora de Nueva York). Método: lectura de páginas oficiales (ayuda, changelog, notas de prensa, docs de desarrolladores) con enlace en cada hallazgo. **Solo afirmo lo que dice la fuente**; lo demás va marcado **[no verificado]**. No pude ver capturas de pantalla de los productos (solo texto), así que los detalles visuales (disposición, color, animación) quedan **[no verificado]** salvo que la fuente los describa. Precios y límites cambian: valen para la fecha de consulta.

> Nota de nombres: Square renombró **Managerbot → Squaremates** (ayuda de Square: "Squaremates (formerly Managerbot)"; disponibilidad general el 12 nov 2026). Uso "Managerbot/Squaremates" para el mismo producto.

---
## Patrón (a) — Portada diaria / "Hoy" de un asistente de negocio

**1. Square Squaremates (ex Managerbot) — la portada ES el asistente.**
- Qué hace: "Squaremates opens as your default landing page. Your business ideas are displayed there"; cada idea se puede abrir o ver todas con "View all"; cada idea viene con una acción sugerida ("going deeper into the data… or starting a task"). Desde el 12 nov 2026 es "the front door to Square Dashboard". Resúmenes diarios por local (ventas, % de mano de obra, tendencias) "there when the day starts".
- Hallazgo de diseño de Square: en prototipos con chat tipo "pregúntame lo que sea", los vendedores "actually don't want to have to ask. They want to be led"; reposicionaron el chat: "no longer the main event".
- Fuentes: https://squareup.com/help/us/en/article/8617-use-managerbot-to-manage-business-tasks-and-insights · https://squareup.com/us/en/the-bottom-line/inside-square/managerbot-ai-business-manager · https://squareup.com/us/en/press/managerbot-open-beta · https://investors.block.xyz/investor-news/news-details/2026/Square-Expands-its-Agentic-Platform-with-Squaremates-and-Powerful-New-AI-Tools/default.aspx
- Copiar: portada = lista de "ideas" priorizadas, cada una con su siguiente paso; el chat como seguimiento, no como entrada principal; "ver todas" para no abrumar.
- No copiar: el enfoque multi-local/turnos/inventario de restaurantes; el resumen "diario con correo" (Square lo anuncia como "coming soon", no existe aún).

**2. Shopify Home + Sidekick suggestions (antes Pulse).**
- Qué hace: "up to 5" tarjetas con acciones sugeridas en la página de inicio del admin; investiga datos de la tienda y fuentes públicas (feriados, tendencias); cada tarjeta trae citas con enlaces a las fuentes; al elegir la acción se abre una conversación con una lista de tareas; "Sidekick doesn't change your live store without your approval".
- Limitación: solo disponible para algunas tiendas con ventas recientes (hay que pensar el estado vacío).
- Fuentes: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/pulse · https://changelog.shopify.com/posts/proactive-business-recommendations-from-sidekick (10 dic 2025)
- Copiar: tope de 5 tarjetas; cada afirmación con su fuente/dato; la acción abre un plan paso a paso.
- No copiar: depender de "Network Intelligence" (datos de toda la red de Shopify); Dona no tiene ese volumen.

**3. QuickBooks (Intuit) Business Feed.**
- Qué hace: lista única donde los agentes dejan "work that needs your human review": "not the starting line—it's the finish line"; una "tile" por agente cuando completó algo o detectó algo; "Our AI Agents… never post transactions or take action without your approval"; **un feed vacío es normal** ("Not at all! It's common to see an empty Business Feed").
- Fuente: https://quickbooks.intuit.com/global/resources/product-update/quickbooks-business-feed/ (página de QuickBooks Australia/global) · visión general: https://quickbooks.intuit.com/learn-support/en-us/help-article/accounting-bookkeeping/overview-agents-quickbooks-online/L9irCAtK4_US_en_US
- Copiar: el estado vacío positivo ("nada pendiente"); la portada como bandeja de "lo terminado que necesita tu OK".
- No copiar: organizar por "agente" (Accounting/Finance/Customer…) — es jerga interna; para un dueño de negocio conviene organizar por tema (cobros, clientes, citas).

**4. Linear Pulse (referencia de ritmo, no de negocio).**
- Qué hace: feed de actualizaciones de proyectos, con resúmenes diarios o semanales en el Inbox "around 6:00 AM in your local time"; el admin fija una cadencia por defecto (lunes / entre semana / nunca) y cada persona la sobrescribe; pestañas "For me / Popular / Recent".
- Fuente: https://linear.app/docs/pulse
- Copiar: resumen a una hora fija de la mañana, con cadencia que el usuario controla.
- No copiar: es de proyectos de software, no de ventas/cobros.

**5. Toast IQ (restaurantes).** Evidencia débil: la página de producto solo muestra indicaciones de ejemplo ("Create a short, easy-to-read daily briefing for my staff") y títulos "Catch what matters" / "Approve it. Done."; **no describe una pantalla de inicio** [no verificado]. Fuente: https://pos.toasttab.com/products/toast-iq. No lo cuento como ejemplo del patrón.

---
## Patrón (b) — Cola de aprobaciones con vista previa del borrador

**1. Square — "propone, tú apruebas".**
- Principio: "Managerbot proposes an action, and sellers approve. Every action requires the seller's approval before it executes." Turnos: "Every draft is presented for the seller's review and approval before anything is published." Marketing: borrador de campaña "to review, edit, and approve before it goes out". Reversibilidad dicha en la ayuda: se puede pedir deshacer muchos cambios, pero algunas acciones (una campaña ya enviada) no se pueden revertir.
- Fuentes: https://squareup.com/us/en/press/managerbot-open-beta · https://squareup.com/help/us/en/article/8617-use-managerbot-to-manage-business-tasks-and-insights
- Copiar: el verbo "revisar, editar y aprobar" sobre un borrador; decir antes si se puede deshacer.
- No copiar: (no se ve en las fuentes cómo es la pantalla de aprobación [no verificado]).

**2. Shopify Sidekick — borrador sin publicar + "Start review".**
- Pantalla descrita: en el chat aparece una tarjeta "Store changes" con botón **Start review** "to review and publish the changes that Sidekick drafted"; botón **Apply** para aplicar contenido generado. En cambios de tema, Sidekick construye "an unpublished copy of your live theme", ofrece "Review the draft in Canvas" o "Preview the unpublished storefront"; la tienda real no cambia hasta que publiques. Insignia "Tested by Sidekick" cuando una simulación (SimGym) midió mejor tasa de añadir al carrito.
- Fuentes: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/set-up · https://help.shopify.com/en/manual/ai-powered-tools/sidekick/pulse
- Copiar: la vista previa de lo "no publicado" con enlace para verlo como lo vería el cliente; un botón claro de "Revisar".
- No copiar: insignias de "probado" si Dona no puede respaldarlas con una medición real (regla de Dona: no inventar cifras).

**3. QuickBooks Business Feed — aprobar/ajustar.** Ver (a)3: "quickly review, approve, or adjust suggestions"; los agentes "never post transactions or take action without your approval". Fuente: https://quickbooks.intuit.com/global/resources/product-update/quickbooks-business-feed/. Copiar: "aprobar o ajustar", no solo sí/no.

**4. Mercury — agentes preparan, personas aprueban dinero.**
- Con permiso "Read & write", un agente puede "update transaction notes and categories, and prepare payments for approval", pero "can't move money on their own. Payments and transfers they prepare must be approved in Mercury"; reglas de aprobación por monto, aprobadores múltiples, separación de funciones; pantalla **Agent Controls** con pestañas Agents / Activity / Explore: quién conectó cada agente, permisos, actividad reciente y botón Disconnect.
- Fuentes: https://support.mercury.com/hc/en-us/articles/55316029154708-Managing-AI-agents-connected-to-Mercury · https://support.mercury.com/hc/en-us/articles/28776049990548-Navigating-approvals
- Copiar: umbrales por monto (encaja con los niveles LOW/MEDIUM/HIGH de Dona); bitácora de lo que hizo el agente; permisos legibles.
- No copiar: roles de equipo/departamentos (Dona es de un solo dueño).

**5. Ramp Policy Agent — Aprobar / Rechazar / Necesita revisión + el porqué.**
- Ramp evitó puntajes de confianza ("Confidence scores are hallucinations") y usa tres categorías: Approve, Reject, **Needs review** ("Edge case when the model is unsure"); "Every decision needs a 'why'", con citas a la política del cliente; "unsure doesn't look like an error state"; "autonomy slider": el usuario decide cuánto delega, con reglas duras (límites en dólares, listas de bloqueo); "Start with suggestions, graduate to actions".
- Fuentes: https://engineering.ramp.com/post/how-to-build-agents-users-can-trust (10 jul 2025) · https://ramp.com/blog/ramp-policy-agent-ga-launch (13 ene 2026)
- Copiar: cada acción pendiente muestra "por qué" y de dónde salió el dato; "Necesita tu revisión" como estado normal; un control de cuánto delegar.
- No copiar: cifras de ahorro de Ramp (4–5 h/semana, "7x") — son de sus clientes corporativos, no aplican a Dona.

*Adicional (para patrón c):* **Intercom Fin** muestra cada recomendación con diff rojo/verde y permite "Edit, accept, or reject" antes de publicar (ver abajo).

**Para Dona (qué ya existe):** el Action Center actual ya tiene riesgo LOW/MEDIUM/HIGH/CRITICAL, aprobar/rechazar e historial; falta la **vista previa del borrador**, el **"por qué"** y mostrar costo/reversibilidad (el propio `DONA_CANONICAL_CONTEXT.md` §10 los exige).

---
## Patrón (c) — Tarjetas de sugerencias descartables (con motivo)

**1. Shopify Sidekick suggestions.** "If a suggestion isn't relevant… you can dismiss its card. After you dismiss a card, you can share why it wasn't relevant. Sidekick uses this feedback to personalize future suggestions. Sharing feedback is optional." Fuente: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/pulse. **Copiar:** descartar en 1 clic + motivo opcional que mejora lo siguiente. **No copiar:** ocultar el efecto; en Dona conviene decir "no volveré a sugerir esto".

**2. Linear Triage Intelligence.** Las sugerencias se pueden "Accept, decline, or view more information about why a suggestion was made"; al pasar el cursor se ve por qué aparece; por tipo de propiedad el equipo elige mostrar / ocultar / **aplicar automáticamente**; se pueden dar "additional guidance" reactivas si las sugerencias se repiten mal; pulgares arriba/abajo opt-in. Tarda 1–4 min en generar. Fuente: https://linear.app/docs/triage-intelligence. **Copiar:** aceptar / rechazar / "ver por qué" en la misma tarjeta; escalar a automático solo cuando el usuario lo decida. **No copiar:** configuración por equipo/subequipo.

**3. Intercom Fin — recomendaciones de contenido.** Cada una trae puntaje de impacto, resumen, fecha, conversaciones de origen y acciones "Edit, accept, or reject before it goes live"; ordenadas por impacto; "Pending suggestion reviews will expire automatically after being 4 weeks old". Fuente: https://www.intercom.com/help/en/articles/11394959-use-ai-powered-content-recommendations-to-improve-fin (requiere add-on Pro). **Copiar:** caducidad automática de sugerencias viejas; mostrar los datos de origen. **No copiar:** diff rojo/verde (es para texto de ayuda, no para dueños de negocio).

**4. Square — ideas de negocio.** Cada idea trae acción sugerida y se abre para más detalle; un cliente dice que Managerbot evoluciona "including the stuff I tell it I need" (testimonio, no función documentada). **Si se pueden descartar o dar motivo: [no verificado]** (las fuentes no lo dicen). Fuentes: ayuda y prensa de (a).

**5. Ramp — "Needs review" con motivo de duda** (ver b5): el "por qué no estoy seguro" se muestra al usuario. Útil como motivo del lado de la IA (la IA explica su duda), complementa el motivo del lado del usuario de Shopify.

---
## Patrón (d) — Chat con respuestas en tarjetas y botones

**1. Square Squaremates.** Al hacer clic en el cuadro de redacción aparecen "suggested prompts that need attention based on your business insights"; si no puede resolver soporte, "A card or button will appear in the chat, select it to opt in" (no redirige solo); al preguntar por el plan, muestra detalles y un botón **Subscribe** que abre la suscripción con el plan recomendado preseleccionado; en disponibilidad general crea "rich artifacts… a polished, graphical sales breakdown or a fully designed, on-brand email campaign rather than simply a block of text". Fuentes: https://squareup.com/help/us/en/article/8617-use-managerbot-to-manage-business-tasks-and-insights · https://investors.block.xyz/investor-news/news-details/2026/Square-Expands-its-Agentic-Platform-with-Squaremates-and-Powerful-New-AI-Tools/default.aspx. **Copiar:** resultados como piezas visuales (gráfica, borrador de correo) y botones de siguiente paso; el botón que "pre-llena" la decisión. **No copiar:** apps generadas dentro del chat (Squaremates Apps): fuera del alcance de Dona.

**2. Shopify Sidekick.** Respuestas con botones: ícono para ir a la página indicada, **Apply**, tarjeta **Store changes** con **Start review**; gráficas de línea, dona y barras; "builds a to-do list" de varios pasos; hace "clarifying questions"; menciones y modo "Target" para dar contexto; sugerencias al abrir sin conversación. Fuentes: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/set-up · https://help.shopify.com/en/manual/ai-powered-tools/sidekick/help-and-guidance. **Copiar:** un máximo de 1–2 botones por respuesta; lista de tareas visible; pregunta aclaratoria en vez de adivinar. **No copiar:** consultas ShopifyQL.

**3. Shopify — acciones de apps dentro de Sidekick (docs de desarrolladores).** Una extensión puede "render an admin UI extension inline" (`admin.app.intent.render`, API 2026-04 o posterior) o llevar al comerciante a la página correcta (`admin.app.intent.link`); límites: 5 intents y 20 herramientas por app. Fuente: https://shopify.dev/docs/apps/build/sidekick/build-app-actions. **Copiar (idea):** el chat puede incrustar una mini-interfaz enfocada en vez de mandar al usuario a otra pantalla. **No copiar:** el modelo de extensiones de terceros.

**4. Toast IQ.** La página de producto promete "Update your menu from the same place you adjust staffing. All in one chat" y "Approve it. Done."; es texto de marketing: **cómo se ven las tarjetas [no verificado]**. Fuente: https://pos.toasttab.com/products/toast-iq.

---
## Patrón (e) — Página de memoria editable ("Lo que Dona sabe de tu negocio")

**1. ChatGPT — Settings → Personalization → Memory.**
- Qué hace: un "memory summary" **editable** (campo de corrección o resaltar texto y corregir), lista de "saved memories" (eliminar; en algunos planes búsqueda, orden y versiones), **Sources** bajo cada respuesta para ver qué recuerdo se usó (y marcar relevante/no relevante), botón **"Don't mention this again"** (no borra el origen) y "Delete and turn off memory". Aclara que borrar un chat no borra la memoria guardada, y que el borrado puede tardar; OpenAI puede conservar registros hasta 30 días.
- Fuente: https://help.openai.com/en/articles/8590148-memory-in-chatgpt
- Copiar: resumen en lenguaje natural + corrección directa; "no vuelvas a mencionar esto"; mostrar de dónde vino el dato.
- No copiar: dos experiencias a la vez (improved vs legacy) — confunde; opciones por plan/región.

**2. Shopify Sidekick memory.**
- Aprende 4 tipos (preferencias explícitas, conversaciones pasadas, preferencias implícitas, actividad reciente de las últimas ~12 h); lo guardado "doesn't expire" hasta que cambie o se lo pidas; conversaciones se borran ~3 meses después del último mensaje; se puede **apagar la memoria por conversación** solo antes del primer mensaje; "To review what Sidekick remembers, ask for a summary"; para olvidar, se lo pides en el chat.
- Fuente: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/memory
- Copiar: explicar en lenguaje llano qué tipos de cosas recuerda; interruptor de memoria por conversación.
- No copiar: administrar la memoria solo por chat — **no hay página visual de memoria** según esta fuente (hueco que Dona puede cubrir).

**3. Notion Agent — Memories.**
- Settings → Notion AI → Memory: "Saved memories" abre una base de datos de recuerdos que se pueden **editar o quitar**, más una página "About" con el resumen que el agente lee; privadas por usuario; interruptor "Use memories"; ejemplos de qué recuerda (rol, proyectos, páginas frecuentes, correcciones); "aren't meant for one-time requests"; portables vía MCP.
- Fuente: https://www.notion.com/help/view-your-notion-agent-memories
- Copiar: lista de recuerdos individuales editable + resumen; texto que dice para qué sirve y para qué no.
- No copiar: base de datos genérica (demasiado "técnica" para un dueño de negocio).

**4. Ramp — contexto colaborativo.** "Allow users to modify that context in the platform when they disagree with the LLM output"; la política de gastos vive en un editor completo y alimenta las decisiones del agente. Fuente: https://engineering.ramp.com/post/how-to-build-agents-users-can-trust. **Copiar:** la memoria es un documento editable que **de verdad cambia** el comportamiento, y se corrige desde la misma pantalla donde la IA se equivoca.

**5. Linear — "additional guidance" en capas.** Indicaciones en texto a nivel de subequipo, equipo o espacio; todas se consideran y "the most local guidance is considered first and weighted most heavily"; se recomienda usarlas de forma reactiva. Fuente: https://linear.app/docs/triage-intelligence. **Copiar:** una caja de instrucciones libres además de los hechos aprendidos.

---
## Patrón (f) — Ajustes de facturación, plan y créditos

*(Productos para negocios pequeños)*
**1. Square — el plan se consulta en el chat.** "Squaremates can answer questions about your current Square subscription, including your plan type and features included"; si la función requiere otro nivel, "recommend a specific upgrade… Click Subscribe". Squaremates se describe como "free" (ayuda) y la beta abierta fue "at no additional cost". Fuentes: ayuda de Square (arriba) y prensa de abril 2026. **Copiar:** responder "¿qué plan tengo?" en el chat; botón de mejora con el plan ya elegido. **No copiar:** nada de costo oculto: Dona sí cobra créditos, así que debe mostrarlos.

**2. Shopify Sidekick — límite diario por tienda.** "Sidekick has a daily usage limit for each store, based on your Shopify plan… shared" y el mensaje de límite "includes the date and time when you can try again". Fuente: https://help.shopify.com/en/manual/ai-powered-tools/sidekick/set-up. **Copiar:** decir exactamente cuándo se renueva. **No copiar:** límite opaco (no dice cuánto es).

**3. Toast IQ.** "Included with Toast POS at no additional cost." Fuente: https://pos.toasttab.com/products/toast-iq. Solo sirve como referencia de mensaje "incluido", no de pantalla de facturación.

**4. Stripe Billing — créditos con libro mayor.** Créditos promocionales y pagados con fecha de inicio y fin; "Every transaction with credits is recorded in an immutable ledger" (API de credit balance transactions). Fuente: https://stripe.com/blog/introducing-credits-for-usage-based-billing (11 feb 2025). **Copiar:** historial de movimientos con concedido / usado / vencido. (Es base técnica de Dona: ya usa Stripe.)

**5. Mercury — controles.** Ver (b)4: permisos y actividad visibles y revocables; útil para la sección de integraciones/permisos dentro de Ajustes.

*(Las plataformas de créditos — más útiles para la dirección B — están en la sección siguiente.)*

---
## Dirección B — plataformas multimodelo con créditos

| Plataforma | Cómo presenta créditos y facturación (según su ayuda oficial) | Fuente |
|---|---|---|
| **Poe** (Quora) | "Points" compartidos entre todos los bots; cada bot muestra el costo aprox. por mensaje y un botón **Rates**; precio de referencia "$30 per 1M points"; usuarios gratis reciben puntos diarios que no se acumulan; se puede fijar **presupuesto por mensaje** (global o por chat/canvas); en cada mensaje, menú → *info* muestra el costo desglosado; Settings → "View Points History"; "auto-manage context" equilibra memoria y gasto. | https://help.poe.com/hc/en-us/articles/19944206309524-Poe-FAQs |
| **Krea** | "Compute units"; Settings → Usage; plan gratis con 100 diarias; los planes individuales **no** acumulan sobrantes, los de negocio sí; "compute packs" que vencen a los 90 días. | https://www.krea.ai/docs/user-guide/help-and-support/compute-units |
| **Magnific (antes Freepik)** | Créditos solo para herramientas de IA; **el costo se ve antes de generar**; saldo junto al perfil en todas las páginas; tres tipos (del plan, de traspaso, extra) con **orden de consumo** documentado; créditos extra vencen a los 3 años y se pierden si cancelas; aviso en la app cuando quedan pocos; modo "Relax" con generaciones de imagen gratuitas en planes superiores. | https://www.magnific.com/ai/docs/ai-credits-and-limits |
| **Higgsfield** | "El costo exacto se muestra en el botón Generate antes de confirmar"; tabla de tipos de crédito (suscripción, paquete, auto-recarga, promo) con vencimiento y orden de gasto; auto-recarga por umbral; paquetes vencen a 90 días; generaciones ilimitadas/gratis solo en el sitio web, no vía MCP/CLI. Precios (en la página oficial, 14 dic 2026): Starter 270 créditos $19/mes; Plus 1,200 créditos $59/mes (o $30/mes anual); Ultra desde 3,000 créditos $129/mes. | https://higgsfield.ai/creator-hub/help-center/credits/how-credits-work · https://higgsfield.ai/pricing.md |
| **Leonardo.Ai** | "Tokens"; cada función y modelo tiene su costo y "Before generating, you will see how many Tokens an action costs, generally on the button itself"; al pasar el cursor sobre el contador: desglose de tokens rápidos del plan, "rollover bank" (hasta 3 meses de sobrantes), top-ups (no vencen mientras la cuenta esté abierta) y generaciones ilimitadas si el plan las incluye; gratis 150 diarios. | https://intercom.help/leonardo-ai/en/articles/9044700-tokens-frequently-asked-questions |

**Studio / flujos (workflows):** de estas fuentes solo verifiqué cómo muestran **créditos y facturación**. No investigué a fondo cómo es cada "Studio"/lienzo/flujo [no verificado]; solo hay pistas: Poe tiene "interactive canvases" con presupuesto propio, Higgsfield menciona superficies "Canvas" y "Supercomputer" además del sitio. Para Fase 0 basta con los patrones de créditos; el estudio de pantallas de Studio/flujos haría falta solo si se elige B.

**Patrones que se repiten en B (verificados en ≥3 fuentes):** (1) **el costo aparece antes de la acción** (Higgsfield, Leonardo, Magnific, Poe); (2) **distinguir créditos que vencen de los que no**, con orden de consumo claro; (3) **saldo visible en todas las pantallas**; (4) **aviso de poco saldo y recarga fácil** (Magnific, Higgsfield auto-recarga); (5) historial de uso (Poe, Krea, Stripe ledger).

---
## 8 hallazgos clave (resumen)
1. **Square tiró la idea del "chatbot como entrada":** los vendedores querían que los guiaran, no preguntar; la portada son ideas priorizadas con su siguiente paso y el chat quedó como seguimiento. (Square, 28 abr 2026)
2. **Todos los productos serios de negocio aplican "propone → revisa → aprueba"** (Square, Shopify, QuickBooks, Mercury) y lo dicen en la interfaz. Mercury lo hace con montos: el agente prepara, la persona mueve el dinero.
3. **Shopify limita a 5 tarjetas, con citas, y deja descartar con motivo opcional**: es el patrón más directo para "sugerencias descartables".
4. **La vista previa de lo "no publicado" es el formato ganador** (Shopify: copia sin publicar del tema + "Preview the unpublished storefront").
5. **"Necesita revisión" no es un error** (Ramp) y **"feed vacío es normal"** (QuickBooks): estados vacíos y de duda deben ser tranquilizadores.
6. **Memoria:** ChatGPT y Notion dan una página editable con resumen + recuerdos individuales + "No vuelvas a mencionar esto"; **Shopify solo la gestiona por chat** → una página visual "Lo que Dona sabe de tu negocio" sería una ventaja real. Ramp añade que la memoria debe cambiar de verdad las decisiones y poder corregirse donde la IA se equivoca.
7. **Plataformas de créditos (B):** el patrón común es mostrar el costo antes de generar y desglosar saldo por tipo con vencimiento (Higgsfield, Leonardo, Magnific, Poe). Las de negocio pequeño (Square, Toast) hacen lo contrario: lo presentan como "incluido".
8. **Evidencia que NO encontré:** ejemplos verificados de descartar ideas en Square, de la pantalla de aprobación de Square, y de Studio/flujos de las plataformas de créditos — no los afirmo.


---

## Ideas de funciones para Dona (dirección B)

Fecha: 14 dic 2026 (hora de Nueva York). Dirección elegida por Celestino: **B, plataforma multimodelo** (menú B: **Estudio, Flujos, Biblioteca, Aprobaciones, Créditos y uso, Ajustes**; en `direccion-B.md` "Studio" es lo mismo que "Estudio").
Método: lectura de páginas oficiales (docs, precios, ayuda) y de los repositorios. **Solo afirmo lo que dicen las fuentes**; lo demás va marcado **[no verificado]**. No conecté, registré ni instalé nada (ni Composio ni OmniRoute); todo fue investigación web de solo lectura y no toqué el repositorio. Precios y límites cambian: valen para la fecha de consulta.

Las estimaciones de costo, esfuerzo y riesgo son **mías**, no medidas.

---
### 1. Conectores tipo Composio a WhatsApp, correo y CRM ("asistente personal completo")

**Quién lo ofrece hoy**
- **Composio**: +2,000 "toolkits", manejo de OAuth y eventos ("triggers") hacia tu webhook. Plan Platform **Hobby $0**: 100,000 llamadas a herramientas al mes (hasta 20,000 por apps gestionadas por Composio) y 50,000 eventos; **Pro $29/mes** con $29 de crédito de uso incluido, luego $0.0003 por llamada adicional y $0.003–0.006 por evento. La oferta "For You" (conectar apps a Claude, Codex, Cursor) es **Free $0**: 10,000 llamadas/mes, hasta 3 miembros; "Standard $18 por asiento/mes" figura como "Coming soon". https://composio.dev/pricing/platform · https://composio.dev/pricing/for-you
- **WhatsApp en Composio**: "Only supports WhatsApp Business accounts, not WhatsApp Personal accounts"; exige una cuenta de WhatsApp Business (WABA); tiene ventana de 24 horas para responder y las plantillas deben existir y estar aprobadas en Meta antes de enviarlas. https://docs.composio.dev/toolkits/whatsapp
- **Precio oficial de WhatsApp Business Platform (Meta)**: cobra por mensaje entregado de empresa a usuario, por categoría (marketing, utilidad, autenticación, servicio) y país; desde el 1 jul 2025 por mensaje; hay ventanas gratuitas (punto de entrada, cupo mensual de mensajes de servicio). https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing
- **Lindy**: rutinas integradas de correo (clasificar, redactar respuestas, seguimientos) que se activan con un interruptor; "Nothing goes out without your approval" en los borradores de correo. https://docs.lindy.ai/teammate/routines · https://docs.lindy.ai/features/inbox-management/email-drafting
- **Notion Custom Agents**: leen páginas y ciertas apps conectadas (Slack, correo, calendario) y corren por horario o eventos. https://www.notion.com/help/custom-agents
- **Gumloop** (disparadores de apps como correo o Slack) y **Make** (agentes sobre +3,000 apps) ofrecen conectores equivalentes. https://docs.gumloop.com/core-concepts/agent_triggers · https://www.make.com/ai-agents

**Cómo se vería en Dona**
- **Ajustes → "Conexiones"**: tarjetas "WhatsApp Business", "Gmail", "Google Calendar", "CRM" con estado Conectado / No conectado y botón "Conectar"/"Desconectar" que sí funcione. Cada tarjeta dice qué puede hacer Dona ("leer tus correos", "preparar respuestas") y qué **nunca** hace sin tu OK ("enviar mensajes").
- **Estudio**: chips de contexto ("Usar mis correos de hoy", "Usar mi WhatsApp").
- **Aprobaciones**: todo envío o cambio en una app conectada llega aquí como borrador.
- Texto para el usuario: "Conecta tus herramientas. Dona prepara; tú decides qué sale."

**¿Encaja?** **Parcial.** Encaja la idea de conectar apps y aprobar antes de enviar (es la base de "plataforma con permisos"). No encaja "asistente personal completo" si eso significa que Dona actúe sola; y el panel actual ya tiene Integraciones con "Conectar" desactivado (ver `baseline.md`). WhatsApp personal no lo soporta Composio; el backend de Dona ya tiene WhatsApp (whapi/meta, ver `FEATURE_MAP.md`), así que la conexión ya existe por otro camino **[alcance no verificado]**.

**Costo, riesgo, esfuerzo**
- Costo: Composio empieza gratis pero cobraría por uso al crecer; los mensajes de WhatsApp de empresa a usuario pueden costar según categoría y país (Meta). Añadir un proveedor tercero implica que las credenciales de los usuarios pasen por él **[condiciones de Composio no revisadas]**.
- Riesgo: permisos amplios sobre correo y CRM; envíos no deseados; privacidad de clientes. **WhatsApp no oficial** (automatizar la app o la web con librerías no oficiales, QR de sesión) arriesga violar los términos y bloquear el número **[no verificado en esta pasada: no leí los términos de WhatsApp]**; no lo recomiendo. Solo vía oficial (WhatsApp Business Platform).
- Esfuerzo: alto si se construye de verdad (OAuth, permisos, bitácora). En maqueta, bajo.

**Recomendación:** **Después** para la función real. En las maquetas de Fase 3, solo la pantalla de **Conexiones dentro de Ajustes** (UI y datos de ejemplo), porque arregla un error conocido.

---
### 2. Skills: enseñas una tarea repetitiva una vez y Dona la repite sola

**Quién lo ofrece hoy**
- **Anthropic Agent Skills**: "modular capabilities"; cada skill agrupa instrucciones, metadatos y recursos opcionales; "Create once, use automatically"; Claude la usa "automatically when relevant". https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- **OpenAI (ChatGPT y Codex)**: skills basadas en el "open agent skills standard"; una skill es una carpeta con `SKILL.md` e instrucciones, recursos y scripts opcionales; los plugins distribuyen skills y conectores. https://learn.chatgpt.com/docs/build-skills
- **Shopify Sidekick** "follows the instructions that you save as skills". https://help.shopify.com/en/manual/ai-powered-tools/sidekick
- **Notion Custom Agents**: "Set them up once to handle repetitive tasks". https://www.notion.com/help/custom-agents

**Cómo se vería en Dona**
- **Flujos → pestaña "Recetas"** (nombre llano para "skills"): tarjetas "Cotización semanal", "Publicación de Instagram", "Respuesta a clientes" con "Usar receta", "Editar" y "Ejecutar".
- Botón **"Guardar como receta"** al terminar una tarea en Estudio o en el chat: "¿Quieres que Dona recuerde cómo lo hiciste?".
- Al ejecutar, la receta muestra el **costo en créditos** y termina en Aprobaciones si hay una acción externa.
- Texto: "Enséñale a Dona una vez. Ella lo repite igual cada vez."

**¿Encaja?** **Sí.** Es el concepto de reutilización que una plataforma multimodelo necesita y coincide con "playbooks" del contexto de visión. Sin jerga: "receta".

**Costo, riesgo, esfuerzo:** costo bajo en interfaz; cada ejecución consume créditos. Riesgo: una receta mal guardada repite errores; toda receta con acciones externas debe pasar por Aprobaciones. Esfuerzo: medio (guardar pasos, versionar, probar).

**Recomendación:** **Ahora** en las maquetas (Flujos → Recetas), solo interfaz.

---
### 3. Loops: repetir una tarea hasta que esté de verdad terminada (criterios de aceptación y condición de salida)

**Quién lo ofrece hoy**
- **Claude Code `/goal`**: "Claude keeps working until it's met, a model judges it impossible, or an error you have to fix clears the goal"; tras cada turno "a model checks whether the condition holds". Se detiene también con `/goal clear`. https://code.claude.com/docs/en/goal
- **OpenAI Codex Goals**: "a scoped, user-controlled completion contract"; defines el resultado, cómo se comprueba y qué restricciones se mantienen; "can be paused, resumed, cleared, completed, or stopped by budget". https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex.md
- **n8n**: nodos de bucle y lógica de flujo; la documentación habla de repetir acciones sobre elementos. https://docs.n8n.io/build/flow-logic/loop — son bucles de datos, no "hasta cumplir criterios".
- (Patrón "Ralph loop" en la comunidad: https://github.com/lnilluv/pi-ralph-loop ; no lo revisé a fondo.)

**Cómo se vería en Dona**
- **Estudio / Flujos → "Trabajar hasta que quede listo"**: el usuario escribe la tarea y una lista de **"¿Cómo sabré que está bien?"** (casillas de criterios). Se muestra **"Límite de intentos"** y **"Límite de créditos"**.
- Durante el trabajo: progreso por intento ("Intento 2 de 5 · 3 de 4 criterios cumplidos") y al final: **"Listo"**, **"No se pudo: te explico por qué"** o **"Se acabó el límite"**.
- Texto: "Dona repite y revisa sola hasta cumplir lo que pediste, o hasta llegar a tu límite."

**¿Encaja?** **Sí, con límites.** Encaja con el control de gasto de Dona; el punto clave de las fuentes es que el bucle **necesita condición de salida y presupuesto**.

**Costo, riesgo, esfuerzo:** costo variable: cada intento consume créditos → obligatorio mostrar y limitar. Riesgo: bucle infinito o caro, o "terminado" declarado por el propio modelo sin evidencia. Esfuerzo: medio-alto en producto real; bajo en maqueta.

**Recomendación:** **Ahora** en las maquetas (Estudio con criterios, intentos y límite de créditos).

---
### 4. Modo plan: Dona muestra el plan paso a paso, tú lo corriges y luego construye

**Quién lo ofrece hoy**
- **Cursor Plan Mode**: el agente investiga, "ask clarifying questions"; "When you're happy with the plan, it creates a Markdown file"; "You can edit the plan directly, including adding or removing to-dos"; luego "build directly from your plan". https://cursor.com/blog/plan-mode
- **Claude Code**: flujo "explore → plan → code → commit". https://academy.claude.com/courses/claude-code-101/the-explore-plan-code-commit-workflow
- **GitHub Copilot**: "Research, plan, and iterate on code changes". https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/research-plan-iterate
- **Dona ya tiene** `plan-vivo-panel.tsx` y `comparacion-modelos.tsx` (ver `baseline.md`), es decir, piezas previas de un "plan vivo".

**Cómo se vería en Dona**
- **Estudio → interruptor "Planificar primero"**. Dona muestra una lista numerada de pasos, cada uno con **modelo sugerido** y **créditos estimados**; el usuario puede **editar, quitar o reordenar** pasos.
- Botones: "Aprobar plan y empezar", "Cambiar plan". Total estimado de créditos visible arriba.
- Texto: "Revisa el plan antes de gastar créditos."

**¿Encaja?** **Sí.** Da control y transparencia de costo, y aprovecha código existente.

**Costo, riesgo, esfuerzo:** costo: una llamada extra de planificación (créditos). Riesgo: pasos largos que confunden; el plan debe ser corto. Esfuerzo: medio.

**Recomendación:** **Ahora** en las maquetas (Estudio).

---
### 5. Subagentes: tareas independientes en paralelo

**Quién lo ofrece hoy**
- **Claude Code subagents**: corren en su propia ventana de contexto y devuelven solo el resumen; sus peticiones "count toward the same usage limits"; puede usarlos para "faster, lower-cost models". https://code.claude.com/docs/en/sub-agents
- **Manus Wide Research**: "hundreds of independent agents that work in parallel", cada uno con su contexto; luego el agente principal junta resultados. https://www.manus.im/docs/features/wide-research
- **Relevance AI Workforces**: equipos de agentes especialistas en un lienzo visual con traspasos y monitoreo. https://relevanceai.com/docs/get-started/core-concepts/workforces
- **Notion Custom Agents**: pueden "Hand off part of a job to other Custom Agents". https://www.notion.com/help/custom-agents

**Cómo se vería en Dona**
- **Estudio → vista de "Tareas en paralelo"**: tarjetas lado a lado ("Investigar competencia", "Redactar textos", "Crear imágenes") con estado (En curso / Listo / Necesita revisión) y créditos por tarea.
- **Flujos**: un paso "Hacer en paralelo" que se divide en ramas.
- Texto: "Dona reparte el trabajo para terminar antes."

**¿Encaja?** **Parcial.** Útil para tareas grandes, pero multiplica el gasto y la complejidad visual; para un usuario no técnico conviene mostrarlo como "tareas en paralelo", sin la palabra "subagente".

**Costo, riesgo, esfuerzo:** costo alto (varias llamadas a la vez); riesgo de resultados inconsistentes al juntarlos. Esfuerzo: alto en producto; medio en maqueta.

**Recomendación:** **Después.** Si se incluye algo en maquetas, una sola vista de progreso de tareas paralelas dentro de Estudio.

---
### 6. Hooks: disparadores automáticos cuando una tarea termina

**Quién lo ofrece hoy**
- **Claude Code hooks**: "user-defined shell commands" que corren en puntos del ciclo de vida; "deterministic control: certain actions always happen rather than relying on the LLM". https://code.claude.com/docs/en/hooks-guide
- **Codex hooks**. https://learn.chatgpt.com/docs/hooks
- **Gumloop triggers**: programados, por app o por webhook. https://docs.gumloop.com/core-concepts/agent_triggers
- **ChatGPT Scheduled tasks**: tareas únicas o recurrentes, y tareas por evento de app ("incoming message or pull request activity"). https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt
- **Composio triggers**: eventos de apps conectadas al webhook, cobrados por evento entregado. https://docs.composio.dev/docs/triggers · https://composio.dev/pricing/platform
- **Notion Custom Agents** y **Lindy Routines**: horario o "cuando algo pasa". https://www.notion.com/help/custom-agents · https://docs.lindy.ai/teammate/routines

**Cómo se vería en Dona**
- **Flujos → "Cuando pase esto…"**: frase guiada: "Cuando **termine una tarea** → **avísame por correo** / **guarda en Biblioteca** / **pide mi aprobación**". Lista de reglas con interruptor.
- **Ajustes → Notificaciones**.
- Texto: "Dile a Dona qué hacer cuando algo termina."

**¿Encaja?** **Parcial.** Las reglas "al terminar, avisa / guarda / pide aprobación" encajan; "hooks" como comandos de shell no (usuario no técnico). Cualquier acción externa automática debe pasar por Aprobaciones.

**Costo, riesgo, esfuerzo:** costo bajo-medio; riesgo de acciones automáticas no deseadas o bucles de disparadores. Esfuerzo: medio.

**Recomendación:** **Después** (maqueta mínima opcional dentro de Flujos).

---
### 7. Auditoría de resultados estilo Playwright para encontrar errores

**Quién lo ofrece hoy**
- **Playwright MCP**: automatiza el navegador con "structured accessibility snapshots"; herramientas de verificación (texto visible, elemento visible, lista, valor) que devuelven "Done" o un error y generan la línea `expect(...)`. https://playwright.dev/mcp/introduction · https://playwright.dev/mcp/tools/assertions
- **OpenAI computer use / agente de pruebas**. https://developers.openai.com/api/docs/guides/tools-computer-use · https://github.com/openai/openai-testing-agent-demo
- **Ramp Policy Agent**: primera revisión automática con "Approve / Reject / Needs review" y explicación del porqué (ver sección de patrones, b5). https://engineering.ramp.com/post/how-to-build-agents-users-can-trust
- **Shopify Sidekick**: prueba algunos cambios de tema en una copia sin publicar antes de mostrarlos (ver patrones, b2). https://help.shopify.com/en/manual/ai-powered-tools/sidekick/pulse

**Cómo se vería en Dona**
- **Aprobaciones → "Revisión de Dona"** en cada borrador: lista de comprobaciones con ✓ / ⚠ ("Sin errores de ortografía", "El precio coincide con tu catálogo", "Se ve bien en el celular") y capturas del resultado.
- **Estudio**: botón "Revisar resultado" antes de aprobar.
- **Biblioteca**: sello "Revisado" con fecha.
- Texto: "Dona revisa su propio trabajo y te muestra qué encontró."

**¿Encaja?** **Sí.** Refuerza la propuesta de control y aprobación; Playwright aplica sobre todo a resultados web (páginas, landings); para imágenes o textos se revisan otras cosas (ortografía, datos).

**Costo, riesgo, esfuerzo:** costo medio (ejecutar navegador y revisiones); riesgo de falsos "todo bien". Esfuerzo: alto en producto; bajo-medio en maqueta.

**Recomendación:** **Ahora** en las maquetas (Aprobaciones con lista de revisión), solo interfaz.

---
### 8. Elegir el modelo adecuado según la tarea (pesado, cotidiano, rápido)

**Quién lo ofrece hoy**
- **OpenAI GPT-5**: "a real-time router that quickly decides which to use based on conversation type, complexity, tool needs, and your explicit intent". https://openai.com/index/introducing-gpt-5/
- **Dona (repo)**: `docs/ux/f23-multi-model-referencias.md` estudia Cursor, Claude Desktop, ChatGPT, Manus y Relevance AI: "Auto (elige por tarea y coste)", selector por chat; `lib/modelos-chat.ts` deja hoy solo "Automático".
- **OpenRouter**: enrutado automático y selección de proveedor preferido (disponible en planes de pago, no en Free). https://openrouter.ai/pricing
- **Poe**: muchos bots/modelos con costo en puntos por bot. https://help.poe.com/hc/en-us/articles/19944206309524-Poe-FAQs

**Cómo se vería en Dona**
- **Estudio → selector "Calidad"**: tres opciones con palabras llanas: **"Rápido"** (tareas simples), **"Equilibrado"** (día a día), **"Máxima calidad"** (trabajos difíciles), más **"Automático (Dona elige)"** por defecto. Cada opción muestra **créditos aproximados** antes de generar.
- **Ajustes → "Modelos"**: preferencia por defecto y "Mostrar qué modelo usó Dona" (opcional).
- **Créditos y uso**: gasto por tipo de calidad.
- Texto: "Elige rapidez o calidad. Dona te dice cuánto cuesta antes."

**¿Encaja?** **Sí.** Es central en la dirección B, siempre que el usuario vea el costo y no nombres técnicos de modelos.

**Costo, riesgo, esfuerzo:** costo: depende del modelo elegido; riesgo: confundir al usuario con nombres de modelos o cobrar de más sin avisar. Esfuerzo: medio en interfaz; el backend hoy no aplica la elección (ver `baseline.md`).

**Recomendación:** **Ahora** en las maquetas (Estudio).

---
### 9. Enrutar a otros modelos cuando uno se agota (tipo OmniRoute)

**Qué es OmniRoute (según sus fuentes)**
- Pasarela (gateway) de IA **autoalojada**, gratuita y de código abierto (MIT), con un único endpoint compatible con OpenAI; descripción del repo: "~11.8B free tokens a month. 505 providers, 76 with free access. 297 free models… Smart routing, quota-aware fallback". Creado el 13 feb 2026. https://github.com/cheaper-inference/OmniRoute · https://omniroute.online
- **Cómo consigue lo "gratis/ilimitado":** el propio README dice "Bring your own provider accounts. These are third-party free tiers, not a token grant from OmniRoute" y que cada proveedor "sets its own limits, availability and terms". Junta cuotas gratuitas de muchos proveedores (Gemini, Groq, Cerebras, Cloudflare, OpenRouter free, etc.) y, con `model: "auto"`, pasa al siguiente si uno se agota. https://github.com/cheaper-inference/OmniRoute/blob/main/docs/getting-started/FREE-TIERS-GUIDE.md
- La guía de niveles gratuitos aclara: "not a guarantee of unlimited capacity"; su catálogo auditado estima **"~111M free tokens/month"** de asignaciones recurrentes cuantificadas, cifra muy por debajo del "~11.8B" del encabezado del repo (incluye proveedores "uncapped" y créditos de registro). "Every provider can rate-limit, change models, suspend access, or go offline."
- Incluye **"Web Cookie providers"**: usar un servicio de IA "through your existing browser session instead of an API key", copiando la cabecera `Cookie` de una petición real del navegador (Claude Web, ChatGPT Web, Gemini Web, Grok Web…). https://github.com/cheaper-inference/OmniRoute/blob/main/docs/getting-started/WEB-COOKIE-GUIDE.md
- Marca proveedores con `tos: avoid` (p. ej. **Kiro AI**, **OpenCode Free**) que "are excluded from automatic routing by default". Admite usar varias cuentas "If provider terms permit multiple accounts" y advierte "Do not create extra accounts to evade a provider's quota".
- Tiene **detección de baneos**: busca en errores del proveedor señales de cuenta "suspended / deactivated / ToS-banned" y deja esa conexión en estado terminal `banned`. https://github.com/cheaper-inference/OmniRoute/blob/main/docs/security/BAN_DETECTION.md
- Privacidad: algunos proveedores gratuitos registran las peticiones (p. ej. Logfare: "every request is logged for research"). La guía lista como contrapartidas: límites, KYC, "training on prompts, weaker privacy, no SLA… account-policy risk".

**Riesgos de ofrecerlo dentro de un producto comercial** ⚠️
1. **Términos de los proveedores:** los términos de consumo de OpenAI prohíben "Automatically or programmatically extract data or Output" y "circumvent any rate limits or restrictions"; los de Anthropic prohíben "crawl, scrape, or otherwise harvest data". Automatizar sesiones web con cookies de cuenta de consumidor para revender ese acceso a clientes de Dona choca con ese tipo de cláusulas **[mi lectura de las cláusulas; no es asesoría legal]**. https://openai.com/policies/terms-of-use/ · https://www.anthropic.com/legal/consumer-terms
2. **Baneo de cuentas y cortes:** el propio proyecto documenta baneos; un producto comercial que dependa de eso deja a sus clientes sin servicio sin aviso.
3. **Privacidad y datos de clientes:** proveedores gratuitos pueden entrenar con los prompts o registrarlos; enviar datos de clientes de Dona ahí sería un riesgo de privacidad.
4. **Calidad y modelo servido:** la guía admite que "limits, latency, privacy, reliability, and model versions can differ".
5. **Cuentas múltiples para saltar cuotas:** prohibido por el propio proyecto si los términos del proveedor no lo permiten.
6. **Licencia MIT:** permite usar el código, pero no cambia los términos de los proveedores de modelos.

**Alternativa legítima: OpenRouter**
- **Model Fallbacks**: "The `models` parameter lets you automatically try other models if the primary model's providers are down, rate-limited, or refuse to reply"; se da una lista en orden de prioridad. https://openrouter.ai/docs/guides/routing/model-fallbacks
- Precio: Free (25+ modelos gratis, 50 peticiones/día, sin auto-routing); Standard de pago por uso con 5.5% de comisión de plataforma; 700+ modelos. https://openrouter.ai/pricing
- La idea 9 en su versión segura = **respaldo automático entre proveedores con contrato/API oficial**, sin costo extra para el usuario y con registro de qué modelo respondió.

**Cómo se vería en Dona**
- **Ajustes → "Continuidad"**: interruptor "Si un modelo no responde, Dona usa otro equivalente" y lista de preferencias. Aviso: "Puede cambiar la calidad; te mostramos qué modelo respondió."
- **Estudio**: nota discreta "Respondido por [modelo de respaldo]".
- **Créditos y uso**: costo real por modelo.

**¿Encaja?** **Parcial.** El respaldo entre modelos **sí** (mejora la fiabilidad). La versión "gratis ilimitado" tipo OmniRoute con cuotas de terceros o cookies **No**: riesgo de términos, baneos y privacidad en un producto comercial.

**Costo, riesgo, esfuerzo:** el respaldo cuesta lo que cueste el modelo de respaldo (puede variar); riesgo alto solo en la versión no oficial. Esfuerzo: medio (backend, fuera del alcance de este proyecto de diseño).

**Recomendación:** **Después**, y solo la versión segura (respaldo entre APIs oficiales). La versión "gratis ilimitado": **nunca**.

---
### 10. Todo guardado en GitHub el mismo día (o historial de versiones y respaldo equivalente para no técnicos)

**Quién lo ofrece hoy**
- **GitHub**: plan Free con "Unlimited public/private repositories"; los repositorios pueden ser privados. https://github.com/pricing · https://docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories
- **GitHub Copilot coding agent**: trabaja sobre issues y abre cambios para revisar. https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/kick-off-a-task
- **Zapier**: versiones y borradores de Zaps; "version rollback" para recuperar pasos de una versión anterior (planes Professional, Team y Company). https://help.zapier.com/hc/en-us/articles/14094586364941-Restore-your-Zap-to-a-prior-version-with-version-rollback
- **Google Drive**: historial de versiones y "Keep forever"; una versión puede borrarse tras 30 días o 100 versiones nuevas salvo que se fije. https://support.google.com/drive/answer/2409045?hl=en

**Cómo se vería en Dona**
- **Biblioteca → "Historial"** en cada activo: lista "Versión de hoy 3:10 PM", "Ayer", con "Ver", "Comparar" y **"Volver a esta versión"**. Indicador "Guardado automáticamente" y "Última copia de respaldo: hoy".
- **Ajustes → "Respaldo"**: "Guardar copia en Google Drive" (opción para no técnicos) y, avanzado, "Conectar GitHub" para quien lo use.
- Texto: "Nada se pierde: Dona guarda cada versión y puedes volver atrás."

**¿Encaja?** **Parcial.** El historial de versiones y respaldo **sí**; **GitHub como destino visible, no**: es una herramienta de programadores. Para no técnicos conviene un historial dentro de Biblioteca y respaldo a Drive o similar.

**Costo, riesgo, esfuerzo:** costo bajo (almacenamiento); riesgo: exponer datos de clientes en repositorios, secretos subidos por error. Esfuerzo: medio.

**Recomendación:** **Ahora** en las maquetas como **historial de versiones en Biblioteca**; GitHub solo como opción avanzada en Ajustes, **después**.

---
### Tabla final — ideas para las maquetas de Fase 3/4 (solo interfaz, datos de ejemplo)

| Orden | Idea | Encaje | Dónde vive | Por qué |
|---|---|---|---|---|
| 1 | 8. Elegir modelo por tarea (Rápido / Equilibrado / Máxima calidad + Automático, con créditos a la vista) | Sí | Estudio, Ajustes, Créditos y uso | Central en B; costo visible antes de generar (patrón de Higgsfield, Leonardo, Poe). |
| 2 | 4. Modo plan (plan editable con créditos por paso) | Sí | Estudio | Control y transparencia; Dona ya tiene piezas de "plan vivo". |
| 3 | 3. Loops con criterios y límite de intentos/créditos | Sí | Estudio / Flujos | Muestra trabajo autónomo con condición de salida y presupuesto. |
| 4 | 2. Skills → "Recetas" | Sí | Flujos, Biblioteca | Reutilización; coincide con playbooks. |
| 5 | 7. Revisión/auditoría de resultados | Sí | Aprobaciones | Refuerza "propone → revisa → aprueba". |
| 6 | 10. Historial de versiones y respaldo | Parcial | Biblioteca, Ajustes | Útil para no técnicos; GitHub solo avanzado. |
| 7 | 1. Conexiones (WhatsApp Business, correo, CRM) | Parcial | Ajustes, Aprobaciones | Solo pantalla de conexiones en Fase 3; función real después. |
| 8 | 5. Tareas en paralelo | Parcial | Estudio | Después: costo y complejidad. |
| 9 | 6. Reglas "cuando termine…" | Parcial | Flujos, Ajustes | Después. |
| 10 | 9. Respaldo entre modelos (versión segura) | Parcial | Ajustes | Después; "gratis ilimitado" tipo OmniRoute: nunca. |

**Top 3–4 para las maquetas:** 8 (elegir modelo por tarea), 4 (modo plan), 3 (loops con criterios y límite) y 2 (recetas).

### Lo que no verifiqué
- Términos de WhatsApp sobre automatización no oficial (no los leí en esta pasada).
- Condiciones de tratamiento de datos de Composio.
- Detalle de las pantallas de Studio/flujos de cada producto.
- Alcance actual del WhatsApp del backend de Dona.
