// landing/app/hoy/page.tsx — Pantalla Hoy, para verla en desarrollo.
//
// Es un diseño con datos inventados: no lee negocios, no envía nada y no
// consulta el backend. En producción responde 404 siempre, con pausa o sin
// ella, para que nadie la confunda con el producto. Se abre con `npm run dev`
// en /hoy.

import type { Metadata } from "next";
import { Funnel_Display, Funnel_Sans } from "next/font/google";
import { notFound } from "next/navigation";

const titulares = Funnel_Display({
  subsets: ["latin"],
  weight: ["500", "600"],
  variable: "--font-funnel-display",
  display: "swap",
});
const lectura = Funnel_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-funnel-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Dona, pantalla Hoy",
  robots: { index: false, follow: false },
};

export default async function PaginaHoy() {
  if (process.env.NODE_ENV !== "production") {
    // Se importa aquí para que su código no viaje en la web publicada.
    const { default: PantallaHoy } = await import("./pantalla-hoy");
    return <PantallaHoy fuentes={`${titulares.variable} ${lectura.variable}`} />;
  }
  notFound();
}
