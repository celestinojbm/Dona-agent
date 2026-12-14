# Ideas de funciones para Dona (dirección B)

Fecha: 14 dic 2026 (hora de Nueva York). Dirección elegida por Celestino: **B, plataforma multimodelo** (menú B: **Estudio, Flujos, Biblioteca, Aprobaciones, Créditos y uso, Ajustes**; en `direccion-B.md` "Studio" es lo mismo que "Estudio").
Método: lectura de páginas oficiales (docs, precios, ayuda) y de los repositorios. **Solo afirmo lo que dicen las fuentes**; lo demás va marcado **[no verificado]**. No conecté, registré ni instalé nada (ni Composio ni OmniRoute); todo fue investigación web de solo lectura y no toqué el repositorio. Precios y límites cambian: valen para la fecha de consulta.

Las estimaciones de costo, esfuerzo y riesgo son **mías**, no medidas.

---
## 1. Conectores tipo Composio a WhatsApp, correo y CRM ("asistente personal completo")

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
## 2. Skills: enseñas una tarea repetitiva una vez y Dona la repite sola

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
## 3. Loops: repetir una tarea hasta que esté de verdad terminada (criterios de aceptación y condición de salida)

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
## 4. Modo plan: Dona muestra el plan paso a paso, tú lo corriges y luego construye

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
## 5. Subagentes: tareas independientes en paralelo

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
## 6. Hooks: disparadores automáticos cuando una tarea termina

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
## 7. Auditoría de resultados estilo Playwright para encontrar errores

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
## 8. Elegir el modelo adecuado según la tarea (pesado, cotidiano, rápido)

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
## 9. Enrutar a otros modelos cuando uno se agota (tipo OmniRoute)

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
## 10. Todo guardado en GitHub el mismo día (o historial de versiones y respaldo equivalente para no técnicos)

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
## Tabla final — ideas para las maquetas de Fase 3/4 (solo interfaz, datos de ejemplo)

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

## Lo que no verifiqué
- Términos de WhatsApp sobre automatización no oficial (no los leí en esta pasada).
- Condiciones de tratamiento de datos de Composio.
- Detalle de las pantallas de Studio/flujos de cada producto.
- Alcance actual del WhatsApp del backend de Dona.
