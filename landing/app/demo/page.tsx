// landing/app/demo/page.tsx — Demo privada del panel de Dona. NO es producción.
//
// Monta el panel real (DashboardClient) con una sesión falsa y datos de
// ejemplo (ver datos-demo.ts). Solo existe en vistas previas de Vercel: en
// producción, en local y en cualquier otro entorno responde 404.
//
// VERCEL_ENV se lee en tiempo de petición (connection()), no en el build: si
// este build llegara a servirse en producción, /demo seguiría dando 404.
// La pausa (lib/pausa.ts) no cambia: /, /login y /dashboard siguen igual.

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { PanelDemo } from "./datos-demo";

export const metadata: Metadata = {
  title: "Dona · demo del panel",
  robots: { index: false, follow: false },
};

export default async function DemoPage() {
  await connection();
  if (process.env.VERCEL_ENV !== "preview") notFound();

  return (
    <>
      <PanelDemo />
      <div
        role="note"
        className="pointer-events-none fixed bottom-3 left-1/2 z-50 -translate-x-1/2 rounded-full border border-[color:var(--line)] bg-[color:var(--surface)] px-3.5 py-1.5 text-[11px] font-medium text-[color:var(--ink-2)] shadow-[0_1px_4px_rgba(11,11,18,0.18)]"
      >
        Demostración · datos de ejemplo, sin conexión a Dona
      </div>
    </>
  );
}
