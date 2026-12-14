# Línea base — panel de Dona (Fase 0)

Fecha: 14 dic 2026 (hora de Nueva York). Solo lectura: no se tocó el repositorio.
Fuente: clon `/workspace/dona-demo-check`, rama `preview/demo-panel` @ `1e1b0b8` (ya al día con origin).
Demo privada: https://dona-agent-cexouq2ym-celestinojbms-projects.vercel.app/demo (protegida por Vercel; el enlace compartido que usé caduca el 15 dic 2026, 6:05 PM ET; no se guarda en archivos).

## 1. landing/AGENTS.md (resumen)
- Reglas de producto: antes de cambios visuales, UX o copy, leer `docs/vision/DONA_CANONICAL_CONTEXT.md` y `../AGENTS.md`.
- Tono visual: "premium, clara, moderna, editorial, tecnológica pero humana; más aceleradora autónoma/plataforma de ejecución que chatbot". Canva NO es referencia. Referencias nombradas: LumaLabs, Higgsfield, Kittl, Lovable, Linear, Stripe, Raycast/Vercel/Arc.
- Regla explícita: "No reduzcas el landing a chatbot de WhatsApp"; la narrativa debe preservar a Dona como **plataforma-agente multimodelo con activos, workflows, créditos, permisos, ejecución y medición**.
- Aviso de Next.js: "This is NOT the Next.js you know" — leer `node_modules/next/dist/docs/` antes de escribir código (Next 16.5.0, React 19.3.1).
- `landing/CLAUDE.md` solo contiene `@AGENTS.md`.

## 2. docs/vision (lo que existe)
| Archivo | Qué dice | Relevancia |
|---|---|---|
| `DONA_CANONICAL_CONTEXT.md` (24 may 2026) | Define a Dona como "plataforma-agente multimodelo de negocio y ejecución controlada". Capas: entrada conversacional, contexto/memoria, diagnóstico, playbooks, **Studio multimodelo**, Tool Intelligence Layer, **Action Center**, **créditos**, ejecución, medición. §2 "Qué NO es Dona": chatbot, CRM genérico, solo growth, wrapper de modelos, galería de herramientas. §8 créditos = "capacidad operativa". §9 niveles de permiso (autónomo / aprobación simple / fuerte / CRITICAL). §10 formato mínimo de una acción. §13 segmentos: incluye microemprendedores y negocios pequeños pero dice "no construir para todos a la vez". | **Alimenta B directamente.** A es compatible con §3, §7.7, §9–10 pero choca con el lenguaje de §1–2 ("no es chatbot/CRM", "multimodelo") → habría que reescribirlo. |
| `DONA_LANDING_PREMIUM_REDESIGN_BRIEF.md` (28 may 2026) | Brief de la **landing pública** (no del panel): "Dona convierte intención en producción"; mostrar activos, workflows, permisos, costos, Control Room; referencias Luma, Higgsfield, Kittl, Lovable. | Fase 5 (página pública). Empuja hacia B. |
| `landing-premium-prototypes/` | README + un HTML de prototipos de landing. | Solo referencia visual. |
| `docs/ux/f23-multi-model-referencias.md` (21 oct 2026) | Estudio del selector de modelos (Cursor, Claude Desktop, ChatGPT, Manus, Relevance AI): "Auto" como opción, selector por chat y agente, cambio de modelo sin reiniciar el hilo. **Menciona identidad "negro + aguamarina #00E5B0"** (hoy desfasada: el panel es claro editorial). | Relevante para B (selector/combinación de modelos). |

Menciones de **Studio / flujos / créditos multimodelo** (relevantes para B):
- `DONA_CANONICAL_CONTEXT.md`: "Studio multimodelo (texto, documentos, imagen, video, voz/audio, código, research, assets comerciales)", "Créditos operativos", "workflows/playbooks".
- `landing/lib/planes.ts`: el plan Premium (US$20/mes) ya anuncia "**Studio, Flow y Memory**, Acciones con vista previa y aprobación, créditos incluidos cada mes…"; Pro (US$40/mes) "Agents con límites por herramienta, Control Room, Multi-negocio…". Es decir, la marca pública ya promete Studio/Flow/Memory aunque **el panel no tiene ninguna de esas pantallas**.
- `landing/lib/modelos-chat.ts` + `components/selector-modelo.tsx`, `comparacion-modelos.tsx`, `plan-vivo-panel.tsx`: piezas de selector/comparación de modelos y "plan vivo". Hoy el catálogo tiene todos los modelos con `aplicaEnChat: false` → el usuario solo ve "Automático" (el backend aún no lee la preferencia de modelo).
- `/api/assets` + Galería: ya existen activos generados (imagen, video, documento, audio, web).

## 3. Estructura actual del panel (landing/)
- Ruta real: `app/dashboard/page.tsx` (hoy pausada en producción por `lib/pausa.ts`). La demo privada es `app/demo/page.tsx` + `datos-demo.ts` (monta `DashboardClient` con sesión falsa y mocks de `/api/*`; 404 fuera de vistas previas de Vercel).
- Archivos (líneas): `dashboard-client.tsx` **1189** (shell + 3 secciones inline: inicio, créditos y plan, integraciones), `seccion-chat.tsx` **841**, `seccion-action-center.tsx` **796**, `seccion-analitica.tsx` 423, `seccion-reportes.tsx` 301, `seccion-oportunidades.tsx` 278, `seccion-galeria.tsx` 242, `tour.tsx` 319. Cada sección tiene su `.test.tsx`.
- Navegación: barra lateral con 9 entradas; la sección activa vive en la URL (`?s=chat`) vía replaceState. En 390 px la barra se convierte en un menú (hamburguesa + hoja lateral). Hay un tour de bienvenida la primera vez (`localStorage dona_tour_visto`).
- Tema: claro por defecto (editorial, gris cálido) + oscuro con clase `.dark` (next-themes, `enableSystem=false`, botón de luna en la barra). **El modo oscuro SÍ existe y se capturó** (no sigue prefers-color-scheme; se activa con el botón/localStorage `theme`).
- Dependencias de animación: `framer-motion` 12 **y** `gsap` 3 (dos librerías) + `app/useCinematicMotion.ts`. Íconos `lucide-react`; toasts `sonner`; `@radix-ui` (accordion, dialog); Tailwind 4.
- API del panel: `/api/dashboard-data`, `/api/chat`, `/api/assets`, `/api/reportes`, `/api/automation`, `/api/billing-portal`, `/api/checkout` (+ webhook, auth, engineering).

### Las 9 entradas del menú y qué hace cada una
| # | Entrada (id) | Qué hace hoy | Datos / código |
|---|---|---|---|
| 1 | **Inicio** (`inicio`) | Saludo "Hola — N acciones esperan tu aprobación"; 3 tarjetas (Créditos, Por aprobar, Plan); atajo "Pídele algo a Dona…"; "Últimos movimientos" de créditos. | inline en `dashboard-client.tsx`; `/api/dashboard-data` |
| 2 | **Chat** (`chat`) | Chat web con Dona, "paridad total con WhatsApp": texto, 1 imagen o nota de voz, sugerencias de arranque, selector de modelo (solo "Automático" hoy), burbujas de sistema para errores. Sin streaming. | `seccion-chat.tsx` → `/api/chat` → backend `generar_respuesta` |
| 3 | **Acciones** (`acciones`, con insignia de pendientes) | Action Center: "Generar acciones"; acciones por riesgo (LOW "listas para ejecutar", MEDIUM "esperan tu OK", HIGH "aprobación explícita", CRITICAL "bloqueada"); Aprobar / Rechazar / "Ejecutar (dry-run)"; Historial colapsado. | `seccion-action-center.tsx` → `/api/automation` |
| 4 | **Oportunidades** (`oportunidades`) | Radar de oportunidades detectadas (prioridad, impacto, riesgo, "por qué ahora", herramienta/playbook sugerido). Solo lectura. | `seccion-oportunidades.tsx` |
| 5 | **Analítica** (`analitica`) | KPIs (ventas, gastos, utilidad, pedidos con deltas), actividad de créditos (barras), créditos disponibles, resumen de acciones, distribución de gastos. | `seccion-analitica.tsx` |
| 6 | **Reportes** (`reportes`) | Ventas / gastos / utilidad / pedidos y top categorías, con selector mes / semana. Datos capturados por WhatsApp. | `seccion-reportes.tsx` → `/api/reportes` |
| 7 | **Galería** (`outputs`) | Activos que Dona generó (imagen, video, documento, audio, web); solo ver y descargar. | `seccion-galeria.tsx` → `/api/assets` |
| 8 | **Créditos y plan** (`creditos`) | Saldo, renovación mensual, plan + "Gestionar facturación" (portal de Stripe), paquetes de créditos (100 / 500 / 2,000 → US$10 / 40 / 120 en la demo), movimientos recientes. | inline en `dashboard-client.tsx`; Stripe |
| 9 | **Integraciones** (`integraciones`) | Gmail y Google Calendar con botón "Conectar" **desactivado** y aviso de que conectarlos desde la web "todavía no está disponible". | inline en `dashboard-client.tsx` |

Gates: Acciones/Oportunidades solo con suscripción no cancelada; Inicio/Créditos dependen de `/api/dashboard-data`; el Control Room interno vive fuera del panel (`/interno/control-room`).

## 4. Los "errores conocidos" del brief, verificados en la demo y el código
| Error del brief | ¿Confirmado? | Evidencia |
|---|---|---|
| Textos internos visibles ("gen_video (150cr)", "recarga", "Ejecutar (dry-run)") | **Sí** | Inicio y Créditos muestran "gen_video (150cr)" y "recarga" (`datos-demo.ts` líneas 53–54, mismos códigos que devuelve el backend); botón "Ejecutar (dry-run)" en Acciones (`seccion-action-center.tsx:753`). |
| "Por aprobar" muestra "02" | **Sí** | `dashboard-client.tsx:670` usa `padStart(2, "0")`. |
| "Hola —" con raya | **Sí** | `dashboard-client.tsx:640-641`. |
| Gráfico de créditos con píldoras gigantes | **Sí** | Analítica: con 2 movimientos, la barra violeta ocupa media tarjeta; la leyenda dice "Recargas en grafito · consumos en gris" y la barra es violeta (ver `antes/05-analitica-*`). |
| Montos con centavos en cifras grandes | **Sí** | Reportes y Analítica: "$1,500.00", "$500.00", "$1,000.00". |
| Etiquetas en mayúsculas de 10 px | **Sí** | 20 líneas con `text-[9px]/[10px]/[11px]` en `app/dashboard/*.tsx` (chat 4, galería 3, oportunidades 4, shell 3, analítica 5, acciones 1) + `uppercase`/`.eyebrow`; el aviso de la demo usa 11 px. |
| Integraciones: Conectar desactivado, Desconectar sin acción | **Sí** | `dashboard-client.tsx:856-874`. |
| Favicon por defecto de Vercel | **Probable** | `app/favicon.ico` pesa 25,931 bytes, el mismo tamaño que el favicon de la plantilla de create-next-app (no comparé el contenido; no se ve en capturas de página). Los 5 SVG de plantilla siguen en `public/` (confirmado). |
| Colores viejos (#00E5B0, #7C3AED, #2563EB) | **Sí, pero fuera de `app/dashboard`** | Aparecen en `app/globals.css`, `app/engineering/*`, `components/comparacion-modelos.tsx`, `plan-vivo-panel.tsx`, `primer-valor-hero.tsx`. Además hay ~14 líneas con hex escrito a mano dentro de `app/dashboard/*.tsx`. |
| Nombres de modelos en Galería | **Sí** | Las tarjetas muestran el modelo en la línea de metadatos (datos demo: `gemini-2.5-flash-image`, `claude`; `datos-demo.ts` líneas 226–242). |

## 5. Capturas "antes"
36 capturas en `antes/` = 9 secciones × 2 anchos (1440 y 390) × 2 temas (claro y oscuro). Nombre: `NN-seccion-ANCHO-tema.png`. Páginas completas (full-page).
Notas de método:
- Se abrió con el enlace compartido de Vercel (MCP `get_access_to_vercel_url`) y Playwright. Tema oscuro activado con `localStorage.theme='dark'` (el panel no sigue prefers-color-scheme). Tour de bienvenida omitido con `dona_tour_visto=1`.
- Las capturas largas salen de 1425 px y 375 px de ancho: el navegador sin interfaz reserva 15 px para la barra de desplazamiento; el viewport CSS era 1440 y 390.
- Chat e Integraciones a 390 px y Chat a 1440 miden exactamente la altura del viewport (el panel usa altura de pantalla completa y desplaza por dentro).
- La pastilla "Demostración · datos de ejemplo…" (fija abajo) se ve en todas las capturas y en móvil tapa contenido: es parte de la demo, no del panel.
- Consola: 1 error, ajeno al panel: la barra de comentarios de Vercel (`vercel.live/_next-live/feedback`) bloqueada por la CSP en vistas previas.
- Observaciones visuales: en móvil el contenido de Acciones se estrecha (título "Campaña de reactivación para 14 clientes" en columna angosta); el chat ocupa alto completo con el estado vacío centrado y el compositor abajo; el menú móvil es un botón de hamburguesa que abre una hoja lateral.
