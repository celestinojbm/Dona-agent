// landing/app/hoy/sedes.tsx — Ventas de cada sede frente a su meta del día.

import { enDolares } from "./acciones";
import { ESPERADO, ESPERADO_EN_ORDEN, type Region, type Sede } from "./ejemplo";
import { ARO, MUESCA, MUESCA_EN_ORDEN } from "./formas";
import { Icono, Marca, NOMBRE_TONO } from "./piezas";
import s from "./hoy.module.css";

const DISTRIBUCION = "Distribución";
export const nombreDeSede = (nombre: string) =>
  nombre === DISTRIBUCION ? nombre : `Sede ${nombre}`;

const noticia = (nombre: string, enOrden: boolean) =>
  ({
    Norte: "Le quedan 6 cajas de leche entera, que se acaban mañana.",
    Centro: enOrden ? "Su cámara fría ya volvió a 3 °C." : "Tiene la cámara fría a 7 °C.",
    Este: "Tiene una factura vencida por cobrar.",
    [DISTRIBUCION]: enOrden
      ? "No vende. Su línea de empaque ya está en marcha."
      : "No vende. Tiene una línea de empaque parada.",
  })[nombre] ?? "Nada pendiente.";

export function detalleDeSede(sede: Sede | undefined, enOrden: boolean) {
  if (!sede) return "Toca una sede para ver cómo va.";
  const { nombre, ventas, avance } = sede;
  if (ventas === null || avance === null) return `${nombre}. ${noticia(nombre, enOrden)}`;
  const d = avance - (enOrden ? ESPERADO_EN_ORDEN : ESPERADO);
  const ritmo =
    d < 0 ? `${-d} puntos por debajo de` : d > 0 ? `${d} puntos por encima de` : "justo en";
  return `Sede ${nombre} lleva ${enDolares(ventas)}, ${ritmo} lo esperado a esta hora. ${noticia(nombre, enOrden)}`;
}

function BotonSede({
  sede,
  enOrden,
  elegida,
  alElegir,
}: {
  sede: Sede;
  enOrden: boolean;
  elegida: boolean;
  alElegir: () => void;
}) {
  const { nombre, ventas, avance, tono } = sede;
  const vende = ventas !== null && avance !== null;
  return (
    <button
      type="button"
      className={s.sede}
      aria-pressed={elegida}
      aria-label={[
        nombre,
        vende ? `${avance} % de la meta, ${enDolares(ventas)}` : "no vende",
        tono && NOMBRE_TONO[tono].toLowerCase(),
      ]
        .filter(Boolean)
        .join(", ")}
      onClick={alElegir}
    >
      <span className={s.aro}>
        <svg viewBox="0 0 88 88" fill="none" strokeWidth="7.5" aria-hidden="true">
          <path d={ARO} stroke="var(--track)" />
          {vende && (
            <>
              <path
                className={s.valor}
                style={{ "--p": avance } as React.CSSProperties}
                d={ARO}
                pathLength={100}
                stroke="var(--ink)"
              />
              <path d={enOrden ? MUESCA_EN_ORDEN : MUESCA} stroke="var(--bg)" strokeWidth="4.8" />
            </>
          )}
        </svg>
        {vende ? (
          <span>{avance}&nbsp;%</span>
        ) : (
          <span className={s.apagado}>
            <Icono nombre="flecha" medida={26} />
          </span>
        )}
        {tono && (
          <span className={s.marcaAro}>
            <Marca tono={tono} medida={24} />
          </span>
        )}
      </span>
      <b>{nombre === DISTRIBUCION ? "Distrib." : nombre}</b>
      <small>{vende ? enDolares(ventas) : "No vende"}</small>
    </button>
  );
}

interface SedesProps {
  regiones: Region[];
  enOrden: boolean;
  elegida: string;
  alElegir: (nombre: string) => void;
}

export default function Sedes({ regiones, enOrden, elegida, alElegir }: SedesProps) {
  return (
    <div className={s.regiones}>
      {regiones.map((region) => (
        <section key={region.nombre}>
          <h3>Región {region.nombre}</h3>
          <ul>
            {region.sedes.map((sede) => (
              <li key={sede.nombre}>
                <BotonSede
                  sede={sede}
                  enOrden={enOrden}
                  elegida={elegida === sede.nombre}
                  alElegir={() => alElegir(elegida === sede.nombre ? "" : sede.nombre)}
                />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
