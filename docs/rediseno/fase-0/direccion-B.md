# Dirección B — Dona, la plataforma multimodelo

**Borrador de una página · Fase 0 · 14 dic 2026**

## A quién sirve
Creadores, agencias pequeñas y emprendedores con mentalidad digital que quieren producir contenido y activos (imagen, video, texto, documentos, voz, código) con varios modelos de IA y automatizarlo con flujos, pagando por uso con créditos. Más técnicos y más cómodos con "elegir un modelo" que el dueño típico de un negocio pequeño.

## La promesa en una línea
**"Todos los mejores modelos en un solo lugar: crea, encadena en flujos y ejecuta con permisos, pagando solo lo que usas."**

## Pantallas principales (menú de 6; no es el menú que asumen las Fases 3–4)
| Entrada | Qué es | Qué muestra |
|---|---|---|
| **Studio** | Donde se crea | Entrada de texto o archivo, selector de modelo ("Auto" por defecto), **costo en créditos visible en el botón antes de generar**, resultados en tarjetas. |
| **Flujos** | Cadenas reutilizables (playbooks) | Pasos con modelo por paso, ejecución de prueba, programación. |
| **Biblioteca** | Todos los activos creados | Búsqueda, versiones, descargar, reusar como entrada de un flujo. |
| **Aprobaciones** | Cola de acciones con permiso | Vista previa, costo, riesgo, aprobar/rechazar (el Action Center de hoy). |
| **Créditos y uso** | Saldo y gasto | Saldo por tipo (del plan, extra) con vencimiento, historial, límites de gasto, avisos de poco saldo, recarga. |
| **Ajustes** | Cuenta | Plan, integraciones, memoria del negocio, permisos. |
*(El Chat viviría dentro de Studio como panel lateral.)*

## Qué se queda y qué se va del código actual
- **Se queda:** Action Center (→ Aprobaciones); Galería (→ Biblioteca); créditos, paquetes y portal de Stripe (→ Créditos y uso); `selector-modelo`, `comparacion-modelos` y `plan-vivo-panel` (serían piezas centrales de Studio y Flujos); chat multimodal; tour.
- **Se va o se reduce a segundo plano:** Inicio como portada, Oportunidades, Analítica y Reportes de ventas/gastos del negocio (quedarían como un reporte dentro de Ajustes o fuera del panel); lenguaje de "tu negocio del día".
- **Hay que construir desde cero:** Studio y Flujos **no existen** en el panel. Hoy el selector de modelo muestra solo "Automático" porque el backend aún no lee la preferencia (`aplicaEnChat` en `false` para todos los modelos en `lib/modelos-chat.ts`).
- Sí coincide con el texto de visión y con el plan Premium ("Studio, Flow y Memory") que ya anuncia `lib/planes.ts`.

## Patrones de la investigación que usa
(b) Aprobaciones con vista previa — Shopify, Mercury, Ramp (como control de ejecución). (d) Resultados en tarjetas — Square/Shopify. (e) Memoria editable — ChatGPT, Notion. (f) y sección "Dirección B": costo antes de generar y saldo por tipo con vencimiento y orden de consumo — Higgsfield, Leonardo, Magnific, Poe, Krea; historial con libro mayor — Stripe. Los patrones (a) Hoy y (c) sugerencias casi no se usan. Fuentes en `investigacion.md`.

## Riesgos
1. **Prometer sin respaldo:** hay que construir Studio y Flujos y conectar el backend de modelos; hasta entonces solo serían maquetas.
2. **Competencia directa con productos especializados** (Higgsfield, Krea, Magnific/Freepik, Leonardo, Poe) que ya muestran precios y créditos maduros; no encontré evidencia en esta investigación de qué haría a Dona distinta ahí [no verificado].
3. **Costos reales por uso:** cada generación cuesta; los créditos y márgenes deben diseñarse con cuidado (el contexto de visión pide no tratar créditos como dinero).
4. Audiencia: un dueño de negocio pequeño no quiere elegir modelos; el mensaje "multimodelo" es técnico para latinos con negocio pequeño [supuesto mío, no verificado con usuarios].
5. Mayor deriva respecto a las Fases 3–4 ya definidas (hay que proponer un menú y pantallas nuevos).

## Esfuerzo aproximado (estimación mía, no medida)
Alto. Fase 2 igual que A, pero Fase 3 pasa de "rediseñar y fusionar" a "diseñar y construir" dos pantallas nuevas (Studio, Flujos) más el backend de selección de modelos; estimo 8–12 PRs de interfaz, y trabajo de backend para aplicar la elección de modelo, que queda fuera de este proyecto (la carpeta agent/ no se toca).

## Encaje con las fases siguientes
Obligaría a reescribir las Fases 3 y 4 con otro menú (Studio, Flujos, Biblioteca, Aprobaciones, Créditos y uso, Ajustes).
