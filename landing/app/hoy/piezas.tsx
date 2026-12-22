// landing/app/hoy/piezas.tsx — Piezas pequeñas de la pantalla Hoy.
//
// Significado de cada marca, igual en toda la pantalla:
//   persona      espera un sí
//   blanco y ✓   aprobado (no quiere decir arreglado)
//   rojo y !     urgente
//   medio lleno  atención
//   verde y ✓    ya está en orden

import type { ReactNode } from "react";
import type { Paso, Tono } from "./acciones";
import { MODELO, type Pendiente } from "./ejemplo";
import { FICHA, ICONOS, type NombreIcono } from "./formas";
import s from "./hoy.module.css";

const clases = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(" ");

/** Une cifra y unidad para que no se partan en dos líneas. */
export const fijo = (texto: string) => texto.replace(/(\d) (AM|PM|°C)/g, "$1\u00a0$2");

export function Icono({ nombre, medida = 20 }: { nombre: NombreIcono; medida?: number }) {
  return (
    <svg
      width={medida}
      height={medida}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      aria-hidden="true"
    >
      <path d={ICONOS[nombre]} />
    </svg>
  );
}

export function Marca({ tono, medida }: { tono: Tono; medida: number }) {
  return (
    <svg width={medida} height={medida} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      {tono === "urgente" && (
        <>
          <path d={FICHA} fill="var(--urg)" />
          <path d="M21.4 11.2H26.6V27.2H21.4Z M21.4 31.6H26.6V36.8H21.4Z" fill="var(--urg-on)" />
        </>
      )}
      {tono === "enOrden" && (
        <>
          <path d={FICHA} fill="var(--fine)" />
          <path d="M12.8 24.8L21.2 33.2L35.6 16" stroke="var(--fine-on)" strokeWidth="5" />
        </>
      )}
      {tono === "aprobado" && (
        <>
          <path d={FICHA} fill="var(--ink)" />
          <path d="M12 25L21 34L37 15" stroke="var(--on)" strokeWidth="4" />
        </>
      )}
      {(tono === "atencion" || tono === "informativo") && (
        <path
          d={FICHA}
          transform="translate(2.6 2.6) scale(.892)"
          stroke={tono === "atencion" ? "var(--warn)" : "var(--mut)"}
          strokeWidth="5.4"
        />
      )}
      {tono === "atencion" && (
        <path d="M4 24H44V30C44 41 41 44 30 44H18C7 44 4 41 4 30Z" fill="var(--warn)" />
      )}
    </svg>
  );
}

export const NOMBRE_TONO: Record<Tono, string> = {
  urgente: "Urgente",
  atencion: "Atención",
  informativo: "Informativo",
  aprobado: "Aprobado",
  enOrden: "En orden",
};

export function Nivel({ tono, medida, sigue = "" }: { tono: Tono; medida: number; sigue?: string }) {
  return (
    <span className={clases(s.nivel, s[tono])}>
      <Marca tono={tono} medida={medida} />
      {NOMBRE_TONO[tono] + sigue}
    </span>
  );
}

/** Botón partido en dos: texto y flecha. */
export function Corte({ children, icono }: { children: ReactNode; icono?: ReactNode }) {
  return (
    <>
      <span>{children}</span>
      <span>{icono ?? <Icono nombre="flecha" medida={23} />}</span>
    </>
  );
}

function RecorridoMini({ modelos, aprobada }: { modelos: Pendiente["modelos"]; aprobada: boolean }) {
  const fichas: [NombreIcono, number][] = [
    [modelos[0], 0],
    [modelos[1], 33],
    [aprobada ? "visto" : "persona", 74],
  ];
  return (
    <svg className={s.mini} viewBox="0 0 103 30" fill="none" aria-hidden="true">
      <path d="M14 15H47" stroke="var(--ink)" strokeWidth="5" />
      <path className={s.union} d="M59 15H77" stroke="var(--ink)" strokeWidth="5" />
      {fichas.map(([icono, x], i) => (
        <g key={x}>
          <path
            className={i === 2 ? s.ultimo : undefined}
            d={FICHA}
            transform={`translate(${x} 1) scale(.583)`}
            fill={i === 2 ? undefined : "var(--ink)"}
          />
          <path
            d={ICONOS[icono]}
            transform={`translate(${x + 7} 8) scale(.583)`}
            stroke="var(--on)"
            strokeWidth="1.9"
          />
        </g>
      ))}
    </svg>
  );
}

export function QuienLoHizo({ modelos, aprobada }: { modelos: Pendiente["modelos"]; aprobada: boolean }) {
  return (
    <span className={s.quien}>
      <RecorridoMini modelos={modelos} aprobada={aprobada} />
      {modelos.map((m) => MODELO[m]).join(" y ")}
    </span>
  );
}

interface RecorridoProps {
  pasos: Paso[];
  /** La acción ya se aprobó. */
  aprobada: boolean;
  /** El problema ya se arregló: el último paso va en verde. */
  arreglado?: boolean;
  hora: string;
  /** El "sí" del paso que espera: enlaza, nunca aprueba. */
  si?: ReactNode;
}

export function Recorrido({ pasos, aprobada, arreglado = false, hora, si }: RecorridoProps) {
  const espera = pasos.findIndex((p) => p.icono === "persona");
  return (
    <ol className={s.recorrido} style={{ "--n": pasos.length } as React.CSSProperties}>
      {pasos.map((paso, i) => {
        const ahora = !aprobada && !arreglado && i === espera;
        const hecho = aprobada || arreglado || i < espera;
        const nuevo = aprobada && !arreglado ? paso.alAprobar : undefined;
        const icono = i === espera && aprobada ? "visto" : paso.icono;
        const estado =
          arreglado && i === pasos.length - 1
            ? s.arreglado
            : hecho
              ? clases(s.hecho, !aprobada && !arreglado && i === espera - 1 && s.hueco)
              : ahora
                ? s.ahora
                : s.despues;
        const detalle = nuevo
          ? (i === espera ? `${hora}. ` : "") + nuevo.detalle
          : paso.detalle;
        return (
          <li key={i} className={estado} aria-current={ahora ? "step" : undefined}>
            <svg viewBox="0 0 48 48" fill="none" aria-hidden="true">
              <path className={s.forma} d={FICHA} transform="translate(1.2 1.2) scale(.95)" />
              <path className={s.icono} d={ICONOS[icono]} transform="translate(12 12)" strokeWidth="1.9" />
            </svg>
            {i < pasos.length - 1 && <span className={s.tramo} />}
            <b>{ahora ? <>Falta tu {si}</> : (nuevo?.titulo ?? paso.titulo)}</b>
            <p>{fijo(detalle)}</p>
          </li>
        );
      })}
    </ol>
  );
}
