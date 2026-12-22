"use client";

// landing/app/hoy/editar-mensaje.tsx — Cambia el texto de un aviso o
// recordatorio. Guardar no envía.

import { useEffect, useRef, useState } from "react";
import type { Accion } from "./acciones";
import { Marca } from "./piezas";
import s from "./hoy.module.css";

interface EditarMensajeProps {
  accion: Accion;
  mensaje: string;
  alGuardar: (texto: string) => void;
  alCerrar: () => void;
}

export default function EditarMensaje({ accion, mensaje, alGuardar, alCerrar }: EditarMensajeProps) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const campo = useRef<HTMLTextAreaElement>(null);
  const [texto, setTexto] = useState(mensaje);
  const [vacio, setVacio] = useState(false);

  useEffect(() => {
    const el = dialogo.current;
    if (el && !el.open) el.showModal();
  }, []);

  return (
    <dialog ref={dialogo} className={s.dialogo} aria-labelledby="hoy-editar" onClose={alCerrar}>
      <form
        className={vacio ? s.conError : undefined}
        onSubmit={(e) => {
          e.preventDefault();
          if (!texto.trim()) {
            setVacio(true);
            campo.current?.focus();
            return;
          }
          alGuardar(texto);
          // close() devuelve el foco al botón que lo abrió.
          dialogo.current?.close();
        }}
      >
        <h2 className={s.titular} id="hoy-editar">
          Cambiar el {accion.tipo}
        </h2>
        <label htmlFor="hoy-mensaje">{accion.recibe}</label>
        <textarea
          ref={campo}
          id="hoy-mensaje"
          aria-describedby={vacio ? "hoy-mensaje-error" : undefined}
          aria-invalid={vacio}
          value={texto}
          onChange={(e) => {
            setTexto(e.target.value);
            setVacio(false);
          }}
        />
        {vacio && (
          <p className={s.error} id="hoy-mensaje-error" role="alert">
            <Marca tono="urgente" medida={18} />
            Escribe el texto antes de guardarlo.
          </p>
        )}
        <div className={s.acciones}>
          <button className={`${s.boton} ${s.principal}`} type="submit">
            Guardar
          </button>
          <button
            className={`${s.boton} ${s.secundario}`}
            type="button"
            onClick={() => dialogo.current?.close()}
          >
            Cancelar
          </button>
        </div>
      </form>
    </dialog>
  );
}
