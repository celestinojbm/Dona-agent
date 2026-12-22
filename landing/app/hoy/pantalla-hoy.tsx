"use client";

// landing/app/hoy/pantalla-hoy.tsx — Pantalla Hoy con datos inventados.
//
// Dos reglas de producto que las pruebas vigilan:
//   1. En Hoy ningún botón envía: todos abren la acción completa.
//   2. Aprobar no arregla. "En orden" (verde) solo sale con el ejemplo ya
//      resuelto, nunca por haber aprobado.
//
// La acción abierta vive en la dirección (#accion-leche) para que funcionen el
// botón Atrás y los enlaces directos.

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import AccionAbierta from "./accion-abierta";
import { ACCIONES, conCantidad, enDolares, type Tono } from "./acciones";
import EditarMensaje from "./editar-mensaje";
import {
  PUEDE_ESPERAR,
  type Pendiente,
  RECORRIDO_EN_ORDEN,
  REGIONES,
  REGIONES_EN_ORDEN,
  SECCIONES,
  SECCIONES_CELULAR,
  SEGUNDA,
  SEGUNDA_EN_ORDEN,
  MODELO,
  TRABAJO_MODELOS,
} from "./ejemplo";
import { LOGO } from "./formas";
import Grafica from "./grafica";
import { Corte, fijo, Icono, Nivel, QuienLoHizo, Recorrido } from "./piezas";
import Sedes, { detalleDeSede, nombreDeSede } from "./sedes";
import s from "./hoy.module.css";

const CAMARA = 0;
const URGENTES = 2;
/** Lo que tarda el envío de mentira. */
const ESPERA_ENVIO = 650;
const TODAS = "Todas las sedes";

const MENSAJES = ACCIONES.map((a) => a.mensaje);
const CANTIDADES = ACCIONES.map((a) => a.cantidad?.base);
const cambia = <T,>(lista: T[], i: number, valor: T) => lista.map((v, j) => (j === i ? valor : v));

const alCambiarDireccion = (avisar: () => void) => {
  window.addEventListener("hashchange", avisar);
  return () => window.removeEventListener("hashchange", avisar);
};
const irAHoy = () => {
  window.location.hash = "hoy";
};
/** Posición de la acción abierta, o -1 en Hoy. */
function useAccionAbierta() {
  const direccion = useSyncExternalStore(
    alCambiarDireccion,
    () => window.location.hash,
    () => "",
  );
  return ACCIONES.findIndex((a) => `#accion-${a.id}` === direccion);
}

export default function PantallaHoy({ fuentes = "" }: { fuentes?: string }) {
  const abierta = useAccionAbierta();
  const [enOrden, setEnOrden] = useState(false);
  /** Hora de envío de cada acción aprobada. */
  const [enviadas, setEnviadas] = useState<Record<number, string>>({});
  const [enviando, setEnviando] = useState<number | null>(null);
  const [mensajes, setMensajes] = useState(MENSAJES);
  const [cantidades, setCantidades] = useState(CANTIDADES);
  const [editando, setEditando] = useState<number | null>(null);
  const [sede, setSede] = useState("");
  const [menu, setMenu] = useState(false);
  const [toast, setToast] = useState({ texto: "", visto: false, visible: false });

  const raiz = useRef<HTMLDivElement>(null);
  const elegir = useRef<HTMLButtonElement>(null);
  const zonaMenu = useRef<HTMLDivElement>(null);
  const detalle = useRef<HTMLParagraphElement>(null);
  const anterior = useRef(-1);
  const salioPorElSi = useRef(false);
  const vaAUnaSede = useRef(false);
  const relojToast = useRef<number>(undefined);
  const relojEnvio = useRef<number>(undefined);

  const aprobada = (i: number) => i in enviadas || (enOrden && i < URGENTES);
  const hora = (i: number) => enviadas[i] ?? (i === 1 ? "11:22 AM" : "11:21 AM");
  const accion = (i: number) => conCantidad(ACCIONES[i], cantidades[i]);
  const tonoDe = (i: number, tono: Tono): Tono =>
    enOrden && i < URGENTES ? "enOrden" : aprobada(i) ? "aprobado" : tono;

  const pendientes = ACCIONES.filter((_, i) => !aprobada(i)).length;
  const regiones = enOrden ? REGIONES_EN_ORDEN : REGIONES;
  const todasLasSedes = regiones.flatMap((r) => r.sedes);
  const ventas = todasLasSedes.reduce((suma, x) => suma + (x.ventas ?? 0), 0);

  const avisar = useCallback((texto: string, visto = true) => {
    setToast({ texto, visto, visible: true });
    window.clearTimeout(relojToast.current);
    relojToast.current = window.setTimeout(
      () => setToast((t) => ({ ...t, visible: false })),
      3200,
    );
  }, []);

  useEffect(
    () => () => {
      window.clearTimeout(relojToast.current);
      window.clearTimeout(relojEnvio.current);
    },
    [],
  );

  const mostrarSede = useCallback(() => {
    elegir.current?.focus({ preventScroll: true });
    const quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    detalle.current?.scrollIntoView({ block: "center", behavior: quieto ? "auto" : "smooth" });
  }, []);

  // Al abrir una acción el foco va a su título; al volver, a donde estaba.
  useEffect(() => {
    const venia = anterior.current;
    if (venia === abierta) return;
    anterior.current = abierta;
    window.scrollTo({ top: 0 });
    const busca = (sel: string) => raiz.current?.querySelector<HTMLElement>(sel);
    if (abierta >= 0) busca("[data-titulo-accion]")?.focus();
    else if (vaAUnaSede.current) {
      vaAUnaSede.current = false;
      mostrarSede();
    } else
      (
        (venia === CAMARA && salioPorElSi.current && busca('[data-origen="si"]')) ||
        busca(`[data-origen="${venia}"]`)
      )?.focus();
  }, [abierta, mostrarSede]);

  useEffect(() => {
    if (!menu) return;
    const fuera = (e: MouseEvent) => {
      const en = e.target as Node;
      if (!zonaMenu.current?.contains(en) && !elegir.current?.contains(en)) setMenu(false);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenu(false);
      elegir.current?.focus();
    };
    document.addEventListener("click", fuera);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("click", fuera);
      document.removeEventListener("keydown", tecla);
    };
  }, [menu]);

  const aprobar = (i: number) => {
    const cuando = enOrden ? "12:41 PM" : i === 1 ? "11:22 AM" : "11:21 AM";
    setEnviando(i);
    relojEnvio.current = window.setTimeout(() => {
      setEnviando(null);
      setEnviadas((antes) => ({ ...antes, [i]: cuando }));
      avisar(ACCIONES[i].enviado);
    }, ESPERA_ENVIO);
  };

  const volverAHoy = () => {
    if (abierta >= 0) irAHoy();
    else window.scrollTo({ top: 0 });
  };

  const irASeccion = (nombre: string) => {
    if (nombre === "Hoy") volverAHoy();
    else if (nombre === "Acciones" && abierta >= 0) window.scrollTo({ top: 0 });
    else if (nombre === "Más") avisar("Las otras secciones se programan después", false);
    else avisar(`${nombre} se programa después`, false);
  };

  const elegirDelMenu = (nombre: string) => {
    setMenu(false);
    setSede(nombre === TODAS ? "" : nombre);
    if (abierta >= 0) {
      // Al volver a Hoy se muestra la sede (ver el efecto de arriba).
      vaAUnaSede.current = nombre !== TODAS;
      irAHoy();
    } else if (nombre !== TODAS) mostrarSede();
    else elegir.current?.focus({ preventScroll: true });
  };

  const verEjemplo = (resuelto: boolean) => {
    setEnOrden(resuelto);
    setSede("");
  };

  const reiniciar = () => {
    window.clearTimeout(relojEnvio.current);
    setEnviando(null);
    setEnviadas({});
    setMensajes(MENSAJES);
    setCantidades(CANTIDADES);
    verEjemplo(false);
    window.scrollTo({ top: 0 });
  };

  const seccionActual = abierta >= 0 ? "Acciones" : "Hoy";
  const contador = pendientes > 0 && (
    <span className={s.cuenta}>
      {pendientes}
      <span className="sr-only"> por aprobar</span>
    </span>
  );

  const enlace = (i: number) => ({
    href: `#accion-${ACCIONES[i].id}`,
    "aria-label": accion(i).ver + ACCIONES[i].de,
    "data-origen": i,
    onClick: () => {
      salioPorElSi.current = false;
    },
  });

  const cierre = (p: Pendiente) => (
    <div className={s.fin}>
      {aprobada(p.accion) ? (
        <span className={s.listo} tabIndex={-1} data-origen={p.accion}>
          {ACCIONES[p.accion].hecho}
        </span>
      ) : (
        <a
          className={`${s.boton} ${p.tono === "urgente" ? s.principal : s.secundario}`}
          {...enlace(p.accion)}
        >
          {accion(p.accion).ver}
        </a>
      )}
    </div>
  );

  const segunda = enOrden ? SEGUNDA_EN_ORDEN : SEGUNDA;

  return (
    <div className={`${s.hoy} ${fuentes}`} ref={raiz}>
      <header>
        <div className={`${s.ancho} ${s.arriba}`}>
          <div className={s.marca} role="img" aria-label="Dona">
            <svg width="96.73" height="33" viewBox="0 0 1363 465" fill="none" aria-hidden="true">
              <path d={LOGO} fill="var(--ink)" />
            </svg>
          </div>
          <nav aria-label="Secciones">
            {SECCIONES.map((nombre) => (
              <button
                key={nombre}
                type="button"
                aria-current={nombre === seccionActual ? "page" : undefined}
                onClick={() => irASeccion(nombre)}
              >
                {nombre}
                {nombre === "Acciones" && contador}
              </button>
            ))}
          </nav>
          <div className={s.lado}>
            <span className={s.etiqueta}>Datos de ejemplo</span>
            <span className={`${s.etiqueta} ${s.soloMovil}`}>Datos de ejemplo</span>
            <button
              ref={elegir}
              type="button"
              className={s.elegir}
              aria-expanded={menu}
              aria-controls="hoy-menu"
              onClick={() => setMenu(!menu)}
            >
              <span>{sede ? nombreDeSede(sede) : TODAS}</span>
              <Icono nombre="abajo" medida={16} />
            </button>
            <div className={s.menu} id="hoy-menu" ref={zonaMenu} hidden={!menu}>
              {[TODAS, ...todasLasSedes.map((x) => x.nombre)].map((nombre) => (
                <button key={nombre} type="button" onClick={() => elegirDelMenu(nombre)}>
                  {nombre}
                </button>
              ))}
            </div>
            <span className={s.avatar} role="img" aria-label="Ana">
              A
            </span>
          </div>
        </div>
      </header>

      {abierta >= 0 ? (
        <AccionAbierta
          key={ACCIONES[abierta].id}
          accion={accion(abierta)}
          mensaje={ACCIONES[abierta].cantidad ? accion(abierta).mensaje : mensajes[abierta]}
          cantidad={cantidades[abierta]}
          tono={tonoDe(abierta, ACCIONES[abierta].tono)}
          aprobada={aprobada(abierta)}
          enviando={enviando === abierta}
          hora={hora(abierta)}
          alCambiarCantidad={(n) => setCantidades((antes) => cambia(antes, abierta, n))}
          alAprobar={() => aprobar(abierta)}
          alEditar={() => setEditando(abierta)}
        />
      ) : (
        <main className={s.ancho}>
          <div className={`${s.saludo} ${s.apagado}`}>
            <p>
              {fijo(
                enOrden
                  ? "Buenas tardes, Ana. Martes 22 de diciembre, 12:40 PM."
                  : "Buenos días, Ana. Martes 22 de diciembre, 11:20 AM.",
              )}
            </p>
            <div className={s.ejemplo} role="group" aria-label="Ver el ejemplo">
              <span>Ver el ejemplo</span>
              <button type="button" aria-pressed={!enOrden} onClick={() => verEjemplo(false)}>
                Con el problema
              </button>
              <button type="button" aria-pressed={enOrden} onClick={() => verEjemplo(true)}>
                Ya en orden
              </button>
            </div>
          </div>

          <section className={s.principalHoy}>
            <div>
              <p>
                <Nivel tono={tonoDe(CAMARA, "urgente")} medida={27} sigue=", 1 de 2" />
              </p>
              <h1 className={s.titular}>
                {fijo(`La cámara fría de Sede Centro ${enOrden ? "volvió a 3 °C" : "está a 7 °C"}`)}
              </h1>
              <p className={`${s.subtitulo} ${s.apagado}`}>
                {enOrden
                  ? "Lleva 30 minutos en su rango. Dona la sigue mirando."
                  : aprobada(CAMARA)
                    ? "Mantenimiento ya tiene el aviso. Dona sigue mirando la temperatura."
                    : "Lleva 35 minutos subiendo. Si sigue así, hay que retirar el producto."}
              </p>
            </div>
            <Grafica enOrden={enOrden} />
          </section>

          <Recorrido
            pasos={enOrden ? RECORRIDO_EN_ORDEN : ACCIONES[CAMARA].pasos}
            aprobada={aprobada(CAMARA)}
            arreglado={enOrden}
            hora={hora(CAMARA)}
            si={
              <a
                className={s.si}
                href={`#accion-${ACCIONES[CAMARA].id}`}
                aria-label="sí, abrir la acción para leerla y aprobarla"
                data-origen="si"
                onClick={() => {
                  salioPorElSi.current = true;
                }}
              >
                sí
              </a>
            }
          />
          {!enOrden && (
            <div className={s.botones}>
              {aprobada(CAMARA) ? (
                <p className={s.dicho} tabIndex={-1} data-origen={CAMARA}>
                  {ACCIONES[CAMARA].hecho} a las {fijo(hora(CAMARA))}
                </p>
              ) : (
                <>
                  <a className={s.corte} {...enlace(CAMARA)}>
                    <Corte>{ACCIONES[CAMARA].ver}</Corte>
                  </a>
                  <button
                    type="button"
                    className={`${s.boton} ${s.secundario} ${s.grande}`}
                    aria-label="Cambiar el aviso de la cámara fría"
                    onClick={() => setEditando(CAMARA)}
                  >
                    Cambiar
                  </button>
                </>
              )}
            </div>
          )}

          <section className={`${s.segunda} ${aprobada(1) ? s.yaAprobada : ""}`}>
            <Nivel tono={tonoDe(1, "urgente")} medida={21} sigue=", 2 de 2" />
            <div>
              <h2>{segunda.titulo}</h2>
              <p>{fijo(segunda.detalle)}</p>
            </div>
            <QuienLoHizo modelos={segunda.modelos} aprobada={aprobada(1)} />
            {cierre(segunda)}
          </section>

          <section className={s.ventas}>
            <div>
              <h2 className={s.titular}>{enDolares(ventas)} hoy</h2>
              <p className={s.apagado}>4&nbsp;% más que el martes pasado a esta hora, en 11 sedes.</p>
            </div>
            <p>
              El aro es la meta de venta del día. La muesca marca dónde deberían ir a esta hora.
            </p>
          </section>
          <Sedes regiones={regiones} enOrden={enOrden} elegida={sede} alElegir={setSede} />
          <p className={`${s.detalle} ${s.apagado}`} ref={detalle} aria-live="polite">
            {detalleDeSede(
              todasLasSedes.find((x) => x.nombre === sede),
              enOrden,
            )}
          </p>

          <div className={s.abajo}>
            <section>
              <h2 className={s.titular}>Lo que puede esperar un poco</h2>
              {PUEDE_ESPERAR.map((p) => (
                <article
                  key={p.accion}
                  className={`${s.fila} ${aprobada(p.accion) ? s.yaAprobada : ""}`}
                >
                  <Nivel tono={tonoDe(p.accion, p.tono)} medida={21} />
                  <div>
                    <h3>{p.titulo}</h3>
                    <p>{fijo(p.detalle)}</p>
                  </div>
                  <QuienLoHizo modelos={p.modelos} aprobada={aprobada(p.accion)} />
                  {cierre(p)}
                </article>
              ))}
            </section>
            <aside className={s.modelos}>
              <h2 className={s.titular}>Tus modelos hoy</h2>
              <p>Dona elige a quién le toca cada tarea.</p>
              <ul>
                {TRABAJO_MODELOS.map(({ cuantos, modelo, hizo }) => (
                  <li key={modelo}>
                    <strong>{cuantos}</strong>
                    <div>
                      <h3>
                        <Icono nombre={modelo} />
                        {MODELO[modelo]}
                      </h3>
                      <p>{hizo}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </aside>
          </div>

          <footer>
            <span>Dona solo lee cámaras, alarmas y máquinas. Nunca las enciende ni las apaga.</span>
            <span>Cadena, sedes y cifras inventadas.</span>
            <button type="button" onClick={reiniciar}>
              Volver a empezar el ejemplo
            </button>
          </footer>
        </main>
      )}

      <nav className={s.barraMovil} aria-label="Secciones">
        {SECCIONES_CELULAR.map(([nombre, icono]) => (
          <button
            key={nombre}
            type="button"
            aria-current={nombre === seccionActual ? "page" : undefined}
            onClick={() => irASeccion(nombre)}
          >
            <Icono nombre={icono} medida={24} />
            {nombre === "Acciones" && contador}
            <span>{nombre}</span>
          </button>
        ))}
      </nav>

      <div className={`${s.toast} ${toast.visible ? s.visible : ""}`} role="status">
        {toast.visto && <Icono nombre="visto" medida={21} />}
        {toast.texto}
      </div>

      {editando !== null && (
        <EditarMensaje
          accion={ACCIONES[editando]}
          mensaje={mensajes[editando]}
          alGuardar={(texto) => {
            setMensajes((antes) => cambia(antes, editando, texto));
            avisar(
              `${ACCIONES[editando].tipo === "aviso" ? "Aviso" : "Recordatorio"} cambiado, sin enviar`,
            );
          }}
          alCerrar={() => setEditando(null)}
        />
      )}
    </div>
  );
}
