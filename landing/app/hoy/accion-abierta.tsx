"use client";

// landing/app/hoy/accion-abierta.tsx — Una acción completa, antes de aprobarla.
//
// Es la única parte de Hoy con un botón que envía. En los pedidos se cambia la
// cantidad: si lo escrito no sirve, el pedido se queda en la última cantidad
// buena y no se puede aprobar.

import { useEffect, useRef, useState } from "react";
import { type Accion, enCajas, enDolares, revisarCantidad, type Tono } from "./acciones";
import { Corte, fijo, Icono, Marca, Nivel, Recorrido } from "./piezas";
import s from "./hoy.module.css";

interface AccionAbiertaProps {
  /** Con los textos ya calculados para la cantidad pedida. */
  accion: Accion;
  mensaje: string;
  cantidad?: number;
  tono: Tono;
  aprobada: boolean;
  enviando: boolean;
  hora: string;
  alCambiarCantidad: (cantidad: number) => void;
  alAprobar: () => void;
  alEditar: () => void;
}

export default function AccionAbierta({
  accion,
  mensaje,
  cantidad = 0,
  tono,
  aprobada,
  enviando,
  hora,
  alCambiarCantidad,
  alAprobar,
  alEditar,
}: AccionAbiertaProps) {
  const [escrito, setEscrito] = useState(String(cantidad));
  const campo = useRef<HTMLInputElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const dicho = useRef<HTMLParagraphElement>(null);
  const estabaAprobada = useRef(aprobada);

  const regla = accion.cantidad;
  const revision = regla && revisarCantidad(regla, escrito);
  const error = revision && "error" in revision ? revision.error : "";
  const nota = error
    ? `${error} El pedido sigue en ${enCajas(cantidad)}.`
    : revision && "aviso" in revision
      ? revision.aviso
      : "";

  // Al enviar desaparece el botón: el foco pasa al texto que lo confirma.
  useEffect(() => {
    if (aprobada && !estabaAprobada.current) dicho.current?.focus({ preventScroll: true });
    estabaAprobada.current = aprobada;
  }, [aprobada]);

  const escribir = (texto: string) => {
    if (!regla) return;
    setEscrito(texto);
    const r = revisarCantidad(regla, texto);
    if ("cantidad" in r) alCambiarCantidad(r.cantidad);
  };
  const sumar = (n: number) => {
    if (!regla || enviando) return;
    escribir(String(Math.min(regla.maximo, Math.max(1, cantidad + n))));
  };
  const aprobar = () => {
    if (enviando) return;
    if (error) campo.current?.focus();
    else alAprobar();
  };

  return (
    <main className={`${s.ancho} ${s.abierta}`}>
      <a className={s.volver} href="#hoy">
        <Icono nombre="volver" medida={21} />
        Volver a Hoy
      </a>
      <p>
        <Nivel tono={tono} medida={27} sigue={`, ${accion.sede}`} />
      </p>
      <h1 className={s.titular} tabIndex={-1} data-titulo-accion>
        {accion.titulo}
      </h1>
      <Recorrido
        pasos={accion.pasos}
        aprobada={aprobada}
        hora={hora}
        si={
          <a
            className={s.si}
            href={`#accion-${accion.id}`}
            aria-label="sí, ir al botón de aprobar"
            onClick={(e) => {
              e.preventDefault();
              boton.current?.focus();
              boton.current?.scrollIntoView({ block: "center" });
            }}
          >
            sí
          </a>
        }
      />
      <div className={s.columnas}>
        {regla && !aprobada && (
          <section className={s.cantidad} aria-label="Cantidad">
            <div className={s.linea}>
              <div>
                <label htmlFor="hoy-cajas">Cajas</label>
                <div className={s.paso}>
                  <button
                    type="button"
                    aria-label="Quitar una caja"
                    aria-disabled={cantidad <= 1}
                    onClick={() => sumar(-1)}
                  >
                    <Icono nombre="menos" medida={22} />
                  </button>
                  <input
                    ref={campo}
                    id="hoy-cajas"
                    type="text"
                    inputMode="numeric"
                    autoComplete="off"
                    aria-describedby="hoy-nota"
                    aria-invalid={!!error}
                    disabled={enviando}
                    value={escrito}
                    onChange={(e) => escribir(e.target.value)}
                    onKeyDown={(e) => {
                      const n = { ArrowUp: 1, ArrowDown: -1 }[e.key];
                      if (!n) return;
                      e.preventDefault();
                      sumar(n);
                    }}
                  />
                  <button
                    type="button"
                    aria-label="Agregar una caja"
                    aria-disabled={cantidad >= regla.maximo}
                    onClick={() => sumar(1)}
                  >
                    <Icono nombre="agregar" medida={22} />
                  </button>
                </div>
              </div>
              <p className={s.suma} aria-live="polite">
                <span>{enDolares(regla.precio)} por caja</span>
                <strong>{enDolares(cantidad * regla.precio)}</strong>
              </p>
            </div>
            <p className={`${s.nota} ${error ? s.mal : ""}`} id="hoy-nota" role="status">
              {nota && (
                <>
                  <Marca tono={error ? "urgente" : "atencion"} medida={18} />
                  <span>{nota}</span>
                </>
              )}
            </p>
          </section>
        )}
        <section className={s.carta} aria-labelledby="hoy-recibe">
          <div>
            <span id="hoy-recibe">{accion.recibe}</span>
            <span>Por correo</span>
          </div>
          <p>{fijo(mensaje)}</p>
        </section>
        <div className={s.botones}>
          {aprobada ? (
            <p className={s.dicho} tabIndex={-1} ref={dicho}>
              {accion.hecho} a las {fijo(hora)}
            </p>
          ) : (
            <>
              <button
                ref={boton}
                type="button"
                className={s.corte}
                aria-disabled={!!error}
                aria-busy={enviando}
                aria-label={enviando ? "Enviando" : undefined}
                onClick={aprobar}
              >
                <Corte icono={enviando ? <i className={s.girando} /> : undefined}>
                  {error ? "Aprobar pedido" : accion.boton}
                </Corte>
              </button>
              {accion.editable && (
                <button
                  type="button"
                  className={`${s.boton} ${s.secundario} ${s.grande}`}
                  onClick={alEditar}
                >
                  Cambiar
                </button>
              )}
            </>
          )}
        </div>
        <dl className={s.datos}>
          {accion.datos.map(([dato, valor]) => (
            <div key={dato}>
              <dt>{dato}</dt>
              <dd>{fijo(valor)}</dd>
            </div>
          ))}
        </dl>
      </div>
      <footer>
        <span>Cada aprobación queda en Registro con nombre y hora.</span>
        <span>Cadena, sedes y cifras inventadas.</span>
      </footer>
    </main>
  );
}
