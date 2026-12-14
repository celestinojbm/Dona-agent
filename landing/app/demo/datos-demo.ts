"use client";

// landing/app/demo/datos-demo.ts — Datos de ejemplo e interceptor de /api/*
// para la demo privada del panel (/demo). NO es producción.
//
// Solo se monta en vistas previas de Vercel (ver page.tsx). Mientras el panel
// demo está montado, cada fetch a /api/* del mismo origen se responde aquí con
// datos de ejemplo: nunca llega al backend, a Supabase ni a Stripe.
//   - /api/chat responde un texto fijo.
//   - /api/billing-portal y /api/checkout devuelven un error controlado, nunca
//     una URL de Stripe.
//   - Cualquier otra ruta /api/* no prevista responde 404 controlado.
// Los mocks salen de app/dashboard/*.test.tsx (copiados: un test no se puede
// importar desde el bundle de la app).
//
// Es .ts y no .tsx a propósito (alcance acotado a page.tsx + este archivo):
// por eso PanelDemo usa createElement en lugar de JSX.

import { createElement, useLayoutEffect } from "react";
import DashboardClient from "@/app/dashboard/dashboard-client";
import type { UsuarioResumen } from "@/lib/dashboard-types";
import type {
  AccionAutomatizacion,
  OportunidadDetectada,
} from "@/lib/automation-types";
import type { Reporte } from "@/lib/reportes-types";
import type { AssetGaleria } from "@/lib/assets-types";

// ── Sesión falsa ─────────────────────────────────────────────────────────

export const SESION_DEMO = { user: { email: "demo@ejemplo.com" } };

// ── Datos de ejemplo ─────────────────────────────────────────────────────

/** RESUMEN_BASE de dashboard-shell.test.tsx, con identidad de demo. */
export const RESUMEN_DEMO: UsuarioResumen = {
  usuario: { id: "demo", email: "demo@ejemplo.com", telefono: "" },
  creditos: {
    saldo_actual: 170,
    creditos_mensuales: 100,
    ultimo_movimiento: null,
  },
  suscripcion: {
    estado: "active",
    plan: "premium",
    stripe_customer_id: "",
    stripe_subscription_id: "",
    current_period_end: null,
    cancel_at_period_end: false,
    actualizado: null,
  },
  transacciones_recientes: [
    { delta: -150, razon: "gen_video (150cr)", saldo_resultante: 170, creado: null },
    { delta: 500, razon: "recarga", saldo_resultante: 320, creado: null },
  ],
  resumen: { puede_cancelar: true, dashboard_ready: true },
};

const BASE_ACCION = {
  result_json: "{}",
  error_message: "",
  approved_at: null,
  rejected_at: null,
  completed_at: null,
} as const;

/** Acciones de seccion-action-center.test.tsx: 2 activas + 2 terminales. */
function accionesIniciales(): AccionAutomatizacion[] {
  return [
    {
      ...BASE_ACCION,
      id: 1,
      opportunity_id: "opp_1",
      playbook_id: "diagnostico_a_plan_semanal",
      tipo_accion: "generar_plan_semanal",
      titulo: "Plan semanal de contenido",
      descripcion: "Genera un plan semanal de publicaciones para tu negocio.",
      razon_recomendacion: "Tu diagnóstico está completo.",
      estado: "pending",
      riesgo: "low",
      costo_creditos_estimado: 8,
      requires_approval: false,
      created_at: "2026-12-10T15:00:00Z",
      updated_at: "2026-12-10T15:00:00Z",
      next_required_action: "execute_available",
      execution_block_reason: "",
    },
    {
      ...BASE_ACCION,
      id: 2,
      opportunity_id: "opp-reactivacion-1",
      playbook_id: "reactivacion-clientes",
      tipo_accion: "borrador_campana_email",
      titulo: "Campaña de reactivación para 14 clientes",
      descripcion: "Prepara un borrador de correo para clientes sin compras en 60 días.",
      razon_recomendacion: "El 30% de tu cartera lleva más de 2 meses sin actividad.",
      estado: "needs_approval",
      riesgo: "medium",
      costo_creditos_estimado: 20,
      requires_approval: true,
      created_at: "2026-12-11T15:00:00Z",
      updated_at: "2026-12-11T15:00:00Z",
      next_required_action: "approval_required",
      execution_block_reason: "",
    },
    {
      ...BASE_ACCION,
      id: 3,
      opportunity_id: "opp_3",
      playbook_id: "diagnostico_negocio",
      tipo_accion: "diagnostico_negocio",
      titulo: "Diagnóstico de negocio",
      descripcion: "Resume ventas, gastos y oportunidades del último mes.",
      razon_recomendacion: "Primer paso para recomendar acciones.",
      estado: "completed",
      riesgo: "low",
      costo_creditos_estimado: 5,
      requires_approval: false,
      result_json: JSON.stringify({
        resumen: "Ventas estables; gasto en insumos por encima del promedio.",
        siguiente_paso: "Revisar proveedores de insumos.",
      }),
      created_at: "2026-12-01T15:00:00Z",
      updated_at: "2026-12-01T15:05:00Z",
      completed_at: "2026-12-01T15:05:00Z",
      next_required_action: "none",
      execution_block_reason: "",
    },
    {
      ...BASE_ACCION,
      id: 4,
      opportunity_id: "opp_4",
      playbook_id: "promocion_fin_de_semana",
      tipo_accion: "borrador_promocion",
      titulo: "Promoción de fin de semana",
      descripcion: "Borrador de promoción 2x1 para el sábado.",
      razon_recomendacion: "Los sábados concentran el 40% de tus pedidos.",
      estado: "rejected",
      riesgo: "medium",
      costo_creditos_estimado: 10,
      requires_approval: true,
      created_at: "2026-11-28T15:00:00Z",
      updated_at: "2026-11-29T15:00:00Z",
      rejected_at: "2026-11-29T15:00:00Z",
      next_required_action: "none",
      execution_block_reason: "",
    },
  ];
}

/** OPORTUNIDAD_BASE de seccion-oportunidades.test.tsx + una más. */
export const OPORTUNIDADES_DEMO: OportunidadDetectada[] = [
  {
    id: "opp-reactivacion-1",
    tipo: "reactivacion_clientes",
    titulo: "Reactivar clientes inactivos",
    descripcion:
      "Tienes 14 clientes sin compras en 60 días; una campaña de reactivación puede recuperarlos.",
    razon: "El 30% de tu cartera lleva más de 2 meses sin actividad.",
    prioridad: 1,
    impacto_estimado: "alto",
    riesgo: "medium",
    fuente_datos: ["crm", "finanzas"],
    playbook_sugerido: "reactivacion-clientes",
  },
  {
    id: "opp-insumos-2",
    tipo: "optimizacion_gastos",
    titulo: "Bajar el gasto en insumos",
    descripcion:
      "El gasto en insumos subió frente al mes anterior; comparar proveedores puede reducirlo.",
    razon: "Insumos es tu primera categoría de gasto este mes.",
    prioridad: 2,
    impacto_estimado: "medio",
    riesgo: "low",
    fuente_datos: ["finanzas"],
    playbook_sugerido: "comparar-proveedores",
  },
];

/** REPORTE_MES de seccion-reportes.test.tsx. */
export const REPORTE_MES_DEMO: Reporte = {
  periodo: "mes",
  etiqueta: "noviembre 2026",
  año: 2026,
  mes: 11,
  inicio: "2026-11-01T00:00:00",
  fin: "2026-12-01T00:00:00",
  ventas: 1500,
  gastos: 500,
  utilidad: 1000,
  num_pedidos: 3,
  num_transacciones: 8,
  top_categorias: [
    { categoria: "insumos", total: 300 },
    { categoria: "renta", total: 200 },
  ],
  comparacion_semana_previa: null,
  hay_datos: true,
};

export const REPORTE_SEMANA_DEMO: Reporte = {
  periodo: "semana",
  etiqueta: "07/12 → 14/12",
  inicio: "2026-12-07T00:00:00",
  fin: "2026-12-14T00:00:00",
  ventas: 400,
  gastos: 150,
  utilidad: 250,
  num_pedidos: 2,
  num_transacciones: 3,
  pedidos_entregados: 1,
  pedidos_pendientes: 1,
  top_categorias: [{ categoria: "insumos", total: 150 }],
  comparacion_semana_previa: { delta_ventas_pct: 10 },
  hay_datos: true,
};

/** Sin url_publica: la galería muestra el ícono por tipo y no ofrece descarga. */
export const ASSETS_DEMO: AssetGaleria[] = [
  {
    id: 1,
    tipo: "image",
    url_publica: "",
    prompt: "Post para Instagram: promoción de temporada",
    modelo: "gemini-2.5-flash-image",
    creado: "2026-12-09T15:00:00Z",
  },
  {
    id: 2,
    tipo: "doc",
    url_publica: "",
    prompt: "Plan semanal de contenido",
    modelo: "claude",
    creado: "2026-12-08T15:00:00Z",
  },
  {
    id: 3,
    tipo: "web",
    url_publica: "",
    prompt: "Landing de la campaña de reactivación",
    modelo: "claude",
    creado: "2026-12-05T15:00:00Z",
  },
];

export const RESPUESTA_CHAT_DEMO =
  "Esta es una demostración con datos de ejemplo. Aquí Dona no está " +
  "conectada: en el panel real, tu mensaje lo procesa Dona con el contexto " +
  "de tu negocio.";

// ── Interceptor de /api/* ────────────────────────────────────────────────

const ERROR_SIN_COBROS = {
  error: "demo_sin_cobros",
  mensaje: "La demostración no abre pagos ni el portal de facturación.",
};

function json(cuerpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(cuerpo), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function esperar(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** URL same-origin bajo /api/, o null si el fetch no es del panel. */
function rutaApi(input: RequestInfo | URL): URL | null {
  const crudo =
    typeof input === "string"
      ? input
      : input instanceof URL
        ? input.href
        : input.url;
  let url: URL;
  try {
    url = new URL(crudo, window.location.href);
  } catch {
    return null;
  }
  if (url.origin !== window.location.origin) return null;
  if (!url.pathname.startsWith("/api/")) return null;
  return url;
}

/**
 * Crea el manejador con estado propio (las acciones cambian de estado al
 * aprobar/rechazar/ejecutar, solo en memoria y solo mientras dure la visita).
 */
function crearApiDemo() {
  let acciones = accionesIniciales();

  function actualizar(
    id: number,
    cambios: Partial<AccionAutomatizacion>,
  ): AccionAutomatizacion | undefined {
    const ahora = new Date().toISOString();
    acciones = acciones.map((a) =>
      a.id === id ? { ...a, ...cambios, updated_at: ahora } : a,
    );
    return acciones.find((a) => a.id === id);
  }

  return function responder(url: URL): Response {
    const ruta = url.pathname.replace(/\/+$/, "");
    const ahora = new Date().toISOString();

    if (ruta === "/api/dashboard-data") return json(RESUMEN_DEMO);

    if (ruta === "/api/automation/acciones") {
      return json({ acciones, count: acciones.length });
    }
    if (ruta === "/api/automation/acciones/generar") {
      return json({
        oportunidades_evaluadas: OPORTUNIDADES_DEMO.length,
        acciones: [],
        perfil_estado: "ready",
      });
    }
    const op = ruta.match(
      /^\/api\/automation\/acciones\/(\d+)\/(aprobar|rechazar|ejecutar)$/,
    );
    if (op) {
      const id = Number(op[1]);
      const cambios: Partial<AccionAutomatizacion> =
        op[2] === "aprobar"
          ? {
              estado: "approved",
              approved_at: ahora,
              next_required_action: "execute_available",
            }
          : op[2] === "rechazar"
            ? { estado: "rejected", rejected_at: ahora, next_required_action: "none" }
            : {
                estado: "completed",
                completed_at: ahora,
                next_required_action: "none",
                result_json: JSON.stringify({
                  modo: "demostración",
                  nota: "Resultado de ejemplo: no se ejecutó nada real.",
                }),
              };
      const accion = actualizar(id, cambios);
      if (!accion) return json({ error: "accion_no_encontrada" }, 404);
      return json(
        op[2] === "ejecutar"
          ? { accion, ejecucion: { estado_final: accion.estado } }
          : { accion },
      );
    }
    if (/^\/api\/automation\/acciones\/\d+\/high-(preview|confirmar)$/.test(ruta)) {
      return json({ error: "demo_sin_acciones_externas" }, 409);
    }

    if (ruta === "/api/automation/oportunidades") {
      return json({
        oportunidades: OPORTUNIDADES_DEMO,
        count: OPORTUNIDADES_DEMO.length,
        perfil_estado: "ready",
      });
    }

    if (ruta === "/api/reportes") {
      const reporte =
        url.searchParams.get("periodo") === "semana"
          ? REPORTE_SEMANA_DEMO
          : REPORTE_MES_DEMO;
      return json({ reporte });
    }

    if (ruta === "/api/assets") {
      return json({ assets: ASSETS_DEMO, count: ASSETS_DEMO.length });
    }

    if (ruta === "/api/chat") return json({ respuesta: RESPUESTA_CHAT_DEMO });

    if (ruta === "/api/billing-portal" || ruta === "/api/checkout") {
      return json(ERROR_SIN_COBROS, 503);
    }

    // signOut() de next-auth: CSRF + signout locales; termina en la home
    // (página de pausa) sin tocar la sesión real.
    if (ruta === "/api/auth/csrf") return json({ csrfToken: "demo" });
    if (ruta === "/api/auth/signout") return json({ url: "/" });

    return json({ error: "demo_no_disponible" }, 404);
  };
}

/**
 * Reemplaza window.fetch para que /api/* responda con datos de ejemplo.
 * El resto (assets de Next, RSC) pasa al fetch original. Devuelve la
 * función que lo restaura.
 */
export function instalarApiDemo(): () => void {
  const original = window.fetch;
  const responder = crearApiDemo();

  const fetchDemo: typeof window.fetch = async (input, init) => {
    const url = rutaApi(input);
    if (!url) return original(input, init);
    // Latencia corta para que se vean los estados de carga; el chat, más.
    await esperar(url.pathname.startsWith("/api/chat") ? 700 : 200);
    return responder(url);
  };

  window.fetch = fetchDemo;
  return () => {
    if (window.fetch === fetchDemo) window.fetch = original;
  };
}

/**
 * Panel real con sesión falsa. El interceptor se instala en un layout
 * effect: React corre todos los layout effects del commit antes que los
 * effects normales, que es donde las secciones del panel hacen sus fetch.
 */
export function PanelDemo() {
  useLayoutEffect(() => instalarApiDemo(), []);
  return createElement(DashboardClient, { session: SESION_DEMO });
}
