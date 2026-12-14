# Rediseño de Dona — Dirección B: plataforma multimodelo

Fecha: 2026-12-14
Estado: dirección elegida por Celestino en la Fase 0 del rediseño.
Fuente de la decisión: [`docs/rediseno/fase-0/README.md`](../rediseno/fase-0/README.md).
Alcance: landing pública `usadona.com` y panel web en `landing/`.

Este documento define una sola dirección: la **B**. Cualquier texto anterior
que describa otra dirección (por ejemplo, Dona como asistente de un negocio
pequeño con portada «Hoy», cobros o citas) queda descartado.

No implementa nada. Es el norte para los PRs de las fases siguientes.

---

## 1. Qué es Dona en la dirección B

Dona es una **plataforma multimodelo**: un solo lugar para crear contenido y
automatizar tareas con distintos modelos de IA, con el costo en créditos
visible antes de cada ejecución y con aprobación humana para lo que tiene
riesgo.

Piezas centrales:

- **Estudio**: donde se crea (texto, imagen, documentos y más), con el chat
  como panel lateral.
- **Flujos**: tareas repetibles que Dona ejecuta paso a paso.
- **Créditos**: la unidad de costo de todo lo que Dona ejecuta.

WhatsApp sigue siendo un canal de entrada, no la identidad del producto.

---

## 2. A quién sirve

- **Creadores**, **agencias pequeñas** y **emprendedores** que ya usan
  herramientas digitales.
- Foco inicial: **latinos en EE. UU. y Latinoamérica**.
- Idioma: **español**, tuteando siempre («crea», «elige», «revisa»), nunca
  «usted».

Fuera del foco inicial: comercios que buscan un asistente para atender
clientes, cobrar o agendar citas. Dona no se presenta como ese producto.

---

## 3. La promesa

Texto exacto:

> Crea contenido y automatiza tareas con distintos modelos de IA desde un solo lugar. Conoce el costo antes de empezar.

No usar variantes que prometan más de lo que hay:

- no decir «todos los mejores modelos»;
- no decir «pagando solo lo que usas»;
- no prometer ingresos, resultados garantizados ni autonomía sin control.

---

## 4. Menú del panel — PROPUESTA

> **PROPUESTA pendiente de aprobación de Celestino para las Fases 3 y 4.**
> No implementar hasta que Celestino la apruebe.

Seis entradas:

| # | Entrada | Qué contiene |
|---|---------|--------------|
| 1 | **Estudio** | Espacio de creación. El chat vive como panel lateral, no como pantalla aparte. Selector de modelo con «Automático» por defecto. |
| 2 | **Flujos** | Tareas repetibles: qué hacen, cuánto cuestan por ejecución y cuándo corren. |
| 3 | **Biblioteca** | Todo lo creado: imágenes, documentos, textos y resultados de flujos. |
| 4 | **Aprobaciones** | Acciones con riesgo esperando decisión, cada una con vista previa, costo y opción de aprobar o rechazar. |
| 5 | **Créditos y uso** | Saldo, costo por ejecución, movimientos y recargas. |
| 6 | **Ajustes** | Plan, integraciones, memoria del negocio y permisos. |

Preguntas abiertas para Celestino (no decididas aquí):

- El panel actual tiene Inicio, Chat, Acciones, Oportunidades, Analítica,
  Reportes, Galería, Créditos y plan, e Integraciones. La propuesta no dice
  dónde quedan **Inicio**, **Oportunidades**, **Analítica** y **Reportes**:
  ¿se fusionan, se mueven o se retiran?
- Nombre del módulo: la interfaz dice «Estudio»; en otros textos aparece
  «Studio». Hay que elegir uno.

---

## 5. Principios

1. **El costo en créditos se ve antes de cada ejecución.** Nada que gaste
   créditos arranca sin mostrar cuánto cuesta y cuánto saldo queda.
2. **El selector de modelo trae «Automático» por defecto.** Dona elige el
   modelo; el usuario puede cambiarlo solo cuando la elección funcione de
   verdad.
3. **Las acciones con riesgo pasan por Aprobaciones con vista previa.**
   Publicar, enviar, gastar o modificar cuentas externas requiere ver el
   resultado y aprobarlo.
4. **No se muestra ningún código interno en la interfaz.** Ni IDs de modelo,
   ni códigos de tarea, ni nombres de variables, ni etiquetas técnicas de
   riesgo. Todo en lenguaje claro.
5. **No se muestra ningún control que no funcione.** Si una opción no hace
   nada en el backend, no aparece en la interfaz.

---

## 6. Nota honesta sobre el estado actual

- **Estudio y Flujos todavía no existen en el panel.**
- **El backend aún no aplica la elección de modelo.** En
  `landing/lib/modelos-chat.ts` todos los modelos tienen `aplicaEnChat=false`,
  así que hoy el chat solo ofrece «Automático».
- Hasta que eso cambie, Estudio, Flujos y el selector de modelo son **solo
  diseño con datos de ejemplo**. Todo mockup o prototipo debe marcar esos
  datos como ejemplo y no presentarlos como funcionalidad disponible.

---

## 7. Dirección visual

- Premium, clara, moderna, editorial; tecnológica pero humana.
- Más estudio de creación que chatbot.
- Referencias de patrón (no se copian nombres, layouts, assets ni copy):
  Linear (estados y claridad), Stripe (créditos y confianza), Raycast/Vercel
  (velocidad y pulido), Higgsfield y Kittl (resultados visuales), Luma (demo
  de alto impacto).
- Canva no es referencia de identidad visual.
- El contenido crítico se ve sin depender de JavaScript; el movimiento es
  mejora progresiva y respeta `prefers-reduced-motion`.

---

## 8. Criterios de aceptación para los PRs del rediseño

1. En la primera pantalla se entiende la promesa de la sección 3.
2. El público y el tono son los de la sección 2.
3. Cada ejecución que gasta créditos muestra el costo antes de empezar.
4. El selector de modelo abre en «Automático» y no ofrece modelos que el
   backend no aplica.
5. Las acciones con riesgo pasan por Aprobaciones con vista previa.
6. Ningún código interno aparece en la interfaz.
7. Nada presentado como disponible es solo diseño; lo que es ejemplo, se
   marca como ejemplo.
8. WhatsApp aparece como canal de entrada, no como el producto.
9. Build, lint y tests relevantes pasan antes del PR.

---

## 9. Riesgos

- **Prometer lo que no existe.** Mitigación: sección 6 y criterio 7.
- **Parecer un simple agregador de modelos.** Mitigación: mostrar flujos,
  aprobaciones y costo, no solo una lista de modelos.
- **Menú implementado sin aprobación.** Mitigación: la sección 4 es propuesta
  hasta que Celestino la apruebe.
- **Copiar referencias.** Mitigación: usar patrones, no nombres, layouts,
  assets ni copy.

---

## 10. Historial

La exploración de mayo de 2026 con tres prototipos visuales está en
[`landing-premium-prototypes/`](landing-premium-prototypes/README.md) como
material histórico. Sus etiquetas A/B/C son anteriores a esta decisión: su
«B» («Prompt to Production») no es la dirección B de este documento.

La investigación, las dos direcciones evaluadas y la decisión están en
[`docs/rediseno/fase-0/`](../rediseno/fase-0/README.md).
