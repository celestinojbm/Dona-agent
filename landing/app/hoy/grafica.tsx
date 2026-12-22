"use client";

// landing/app/hoy/grafica.tsx — Temperatura de la cámara fría.
// Se dibuja a la medida de su caja para que letras y trazos no se deformen.

import { useEffect, useRef, useState } from "react";
import { FICHA } from "./formas";
import s from "./hoy.module.css";

const LECTURAS: [number, number][] = [
  [7, 3.2],
  [7.5, 3],
  [8, 3.3],
  [8.5, 3.1],
  [9, 3.4],
  [9.5, 3.1],
  [10, 3.3],
  [10.35, 3.5],
];
const ALTO_ETIQUETAS = 64;
const ARRIBA = 30;

export default function Grafica({ enOrden }: { enOrden: boolean }) {
  const caja = useRef<HTMLDivElement>(null);
  const [medida, setMedida] = useState({ ancho: 470, alto: 224 });

  useEffect(() => {
    const el = caja.current;
    if (!el) return;
    const mira = new ResizeObserver(() => {
      if (el.clientWidth) setMedida({ ancho: el.clientWidth, alto: el.clientHeight });
    });
    mira.observe(el);
    return () => mira.disconnect();
  }, []);

  const { ancho, alto } = medida;
  const util = ancho - 64;
  const fin = enOrden ? 12.667 : 11.33;
  const color = enOrden ? "var(--fine)" : "var(--urg)";
  const x = (hora: number) => Number(((util * (hora - 7)) / (fin - 7)).toFixed(1));
  const y = (grados: number) => Number((ARRIBA + (alto - ALTO_ETIQUETAS) * (1 - grados / 8)).toFixed(1));
  const punto = (hora: number, grados: number) => `${x(hora)} ${y(grados)}`;
  const curva = (...puntos: [number, number][]) => `C${puntos.map((p) => punto(...p)).join(" ")}`;

  let linea = `M${punto(...LECTURAS[0])}`;
  LECTURAS.slice(1).forEach(([hora, grados], i) => {
    const [antes, gradosAntes] = LECTURAS[i];
    const medio = (antes + hora) / 2;
    linea += curva([medio, gradosAntes], [medio, grados], [hora, grados]);
  });
  linea += curva([10.55, 3.65], [10.62, 4.45], [10.75, 5]);
  if (enOrden) {
    linea += curva([10.95, 5.85], [11.2, 7], [11.45, 7]) + curva([11.75, 7], [11.95, 6.1], [12.167, 5]);
  }
  const cola = enOrden
    ? `M${punto(12.167, 5)}${curva([12.29, 4.35], [12.4, 3], [fin, 3])}`
    : `M${punto(10.75, 5)}${curva([10.93, 5.76], [11.1, 6.75], [fin, 7])}`;
  const finX = x(fin);
  const finY = y(enOrden ? 3 : 7);

  return (
    <div
      ref={caja}
      className={s.grafica}
      role="img"
      aria-label={
        enOrden
          ? "Temperatura de 7 AM a 12:40 PM. Llegó a 7 grados y volvió a 3. Está en su rango desde las 12:10."
          : "Temperatura de 7 a 11:20 AM. Se mantuvo cerca de 3 grados y subió a 7 desde las 10:45."
      }
    >
      <svg viewBox={`0 0 ${ancho} ${alto}`} fill="none">
        <rect y={y(5)} width={util} height={y(2) - y(5)} fill="#1a1a1a" />
        <path d={linea} stroke="var(--ink)" strokeWidth="4" />
        <path d={cola} stroke={color} strokeWidth="6" />
        <path d={`M0 ${alto - 33.5}H${util}`} stroke="var(--track)" />
        <path d={FICHA} transform={`translate(${finX - 8} ${finY - 8}) scale(.333)`} fill={color} />
        <text x="12" y={y(5) + 23}>
          Normal, de 2 a 5 °C
        </text>
        <text x={finX + 16} y={finY + 7} style={{ font: "600 22px var(--d)", fill: color }}>
          {enOrden ? "3 °C" : "7 °C"}
        </text>
        {enOrden && (
          <>
            <text x={x(11.45)} y={y(7) - 12} textAnchor="middle">
              Llegó a 7 °C
            </text>
            <text x={x(11)} y={alto - 8} textAnchor="middle">
              11 AM
            </text>
          </>
        )}
        <text y={alto - 8}>7 AM</text>
        <text x={x(9)} y={alto - 8} textAnchor="middle">
          9 AM
        </text>
        <text x={util} y={alto - 8} textAnchor="middle" style={{ fill: "var(--ink)" }}>
          Ahora
        </text>
      </svg>
    </div>
  );
}
