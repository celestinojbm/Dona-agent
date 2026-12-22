/** @vitest-environment jsdom */
// landing/app/hoy/pantalla-hoy.test.tsx — Comportamiento de la pantalla Hoy.
//
// Lo que no se puede romper: en Hoy nada envía, la acción se envía solo desde
// dentro, un pedido con una cantidad mala no se aprueba, y aprobar nunca hace
// que algo aparezca como arreglado.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PantallaHoy from "./pantalla-hoy";

const NBSP = /\u00a0/g;
const texto = () => (document.body.textContent ?? "").replace(NBSP, " ");
const ir = (hash: string) =>
  act(() => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
/** Un clic como en el navegador: si es un enlace, cambia la dirección. */
const clic = (el: HTMLElement) => {
  const sigue = fireEvent.click(el);
  const hash = el.closest("a")?.getAttribute("href");
  if (sigue && hash) ir(hash);
};
const enlace = (name: string | RegExp) => screen.getByRole("link", { name });
const boton = (name: string | RegExp) => screen.getByRole("button", { name });
const volver = () => clic(enlace("Volver a Hoy"));
const pendientes = () => {
  const nav = screen.getAllByRole("navigation", { name: "Secciones" })[0];
  const cuenta = within(nav).getByRole("button", { name: /^Acciones/ }).textContent ?? "";
  return Number(/\d+/.exec(cuenta)?.[0] ?? 0);
};
const enviar = (el: HTMLElement) => {
  fireEvent.click(el);
  act(() => {
    vi.advanceTimersByTime(700);
  });
};

const ACCIONES = [
  ["camara", "Ver aviso de la cámara fría", /cámara fría$/, "Aprobar y avisar", /7 °C y sigue/],
  ["empaque", "Ver aviso de la línea de empaque", /empaque$/, "Avisar a mantenimiento", /frena 3/],
  ["leche", "Ver pedido, $312, de leche entera", /24 cajas de leche/, "Aprobar pedido, $312", /\$312 en total/],
  ["entrada", "Ver aviso de la cámara de entrada", /entrada$/, "Avisar a seguridad", /no envía imagen/],
  ["factura", "Ver recordatorio de la factura vencida", /factura vencida/, "Enviar recordatorio", /\$1,850 venció/],
  ["agua", "Ver pedido, $140, de agua de 1 L", /20 cajas de agua/, "Aprobar pedido, $140", /\$140 en total/],
] as const;

beforeEach(() => {
  vi.useFakeTimers();
  window.history.replaceState(null, "", "/hoy");
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  window.scrollTo = vi.fn() as typeof window.scrollTo;
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Hoy abre, no envía", () => {
  it("dice que los datos son inventados", () => {
    render(<PantallaHoy />);
    expect(screen.getAllByText("Datos de ejemplo").length).toBeGreaterThan(0);
    expect(screen.getByText("Cadena, sedes y cifras inventadas.")).toBeInTheDocument();
  });

  it("no tiene ningún botón de los que envían", () => {
    render(<PantallaHoy />);
    for (const [, , , envia] of ACCIONES)
      expect(screen.queryByRole("button", { name: envia })).toBeNull();
    expect(pendientes()).toBe(6);
  });

  it.each(ACCIONES)("%s: abre lo suyo, enfoca el título y se puede volver", (id, ver, titulo, envia, carta) => {
    render(<PantallaHoy />);
    expect(enlace(ver)).toHaveAttribute("href", `#accion-${id}`);
    clic(enlace(ver));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(titulo);
    expect(screen.getByRole("heading", { level: 1 })).toHaveFocus();
    expect(texto()).toMatch(carta);
    expect(boton(envia)).toBeInTheDocument();
    expect(pendientes()).toBe(6);
    volver();
    expect(enlace(ver)).toHaveFocus();
    expect(pendientes()).toBe(6);
  });

  it.each(ACCIONES)("%s: se envía solo desde dentro, una vez", (_id, ver, _titulo, envia) => {
    render(<PantallaHoy />);
    clic(enlace(ver));
    fireEvent.click(boton(envia));
    fireEvent.click(boton("Enviando"));
    expect(pendientes()).toBe(6);
    act(() => {
      vi.advanceTimersByTime(700);
    });
    expect(pendientes()).toBe(5);
    expect(screen.queryByRole("button", { name: envia })).toBeNull();
    expect(screen.getByText(/enviado a las 11:2[12]/)).toHaveFocus();
    volver();
    expect(screen.queryByRole("link", { name: ver })).toBeNull();
    expect(document.activeElement?.textContent).toMatch(/enviado/);
  });

  it("entra directo a una acción por su dirección", () => {
    window.history.replaceState(null, "", "/hoy#accion-factura");
    render(<PantallaHoy />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("factura vencida");
  });

  it("el sí de Hoy abre la acción; el de dentro lleva al botón, sin aprobar", () => {
    render(<PantallaHoy />);
    clic(enlace("sí, abrir la acción para leerla y aprobarla"));
    clic(enlace("sí, ir al botón de aprobar"));
    expect(boton("Aprobar y avisar")).toHaveFocus();
    expect(pendientes()).toBe(6);
    volver();
    expect(enlace("sí, abrir la acción para leerla y aprobarla")).toHaveFocus();
  });
});

describe.each([
  { nombre: "leche entera", ver: /de leche entera$/, base: 24, precio: 13 },
  { nombre: "agua de 1 L", ver: /de agua de 1 L$/, base: 20, precio: 7 },
])("Cantidad del pedido de $nombre", ({ nombre, ver, base, precio }) => {
  const plata = (n: number) => `$${(n * precio).toLocaleString("en-US")}`;
  const campo = () => screen.getByLabelText<HTMLInputElement>("Cajas");
  const escribe = (value: string) => fireEvent.change(campo(), { target: { value } });
  const todoDice = (n: number) => {
    const cajas = n === 1 ? "1 caja" : `${n} cajas`;
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(`Pedir ${cajas} de ${nombre}`);
    expect(texto()).toContain(`pedir ${cajas} de ${nombre} para Sede Norte, por ${plata(n)} en total`);
    expect(boton(`Aprobar pedido, ${plata(n)}`)).toHaveAttribute("aria-disabled", "false");
    expect(screen.getAllByText(plata(n))).toHaveLength(2);
  };
  beforeEach(() => {
    render(<PantallaHoy />);
    clic(enlace(ver));
  });

  it("cambia todo a la vez al escribir, con los botones y con las flechas", () => {
    todoDice(base);
    escribe("36");
    todoDice(36);
    expect(screen.getByText(`Propuso ${base} cajas. Tú pediste 36.`)).toBeInTheDocument();
    fireEvent.click(boton("Agregar una caja"));
    todoDice(37);
    fireEvent.click(boton("Quitar una caja"));
    fireEvent.keyDown(campo(), { key: "ArrowDown" });
    todoDice(35);
    volver();
    expect(enlace(ver)).toHaveTextContent(`Ver pedido, ${plata(35)}`);
  });

  it.each([
    ["0", /al menos 1/],
    ["", /cuántas cajas/],
    ["   ", /cuántas cajas/],
    ["-5", /enteros/],
    ["2.5", /enteros/],
    ["abc", /enteros/],
    ["1e3", /enteros/],
    ["201", /máximo por pedido son 200/],
    ["99999999999999999999", /máximo/],
  ])("con «%s» avisa y no deja aprobar", (malo, motivo) => {
    escribe(malo);
    const nota = document.getElementById("hoy-nota");
    expect(nota).toHaveTextContent(motivo);
    expect(nota).toHaveTextContent(`El pedido sigue en ${base} cajas.`);
    expect(campo()).toBeInvalid();
    enviar(boton("Aprobar pedido"));
    expect(pendientes()).toBe(6);
    expect(campo()).toHaveFocus();
    volver();
    clic(enlace(ver));
    expect(campo()).toHaveValue(String(base));
    todoDice(base);
  });

  it("respeta los topes, el singular y los ceros de delante", () => {
    escribe("1");
    todoDice(1);
    expect(texto()).toMatch(/entregarla /);
    expect(boton("Quitar una caja")).toHaveAttribute("aria-disabled", "true");
    escribe("200");
    fireEvent.click(boton("Agregar una caja"));
    todoDice(200);
    escribe("030");
    todoDice(30);
  });

  it("al enviar se cierra la cantidad, y reiniciar la devuelve", () => {
    escribe("30");
    enviar(boton(`Aprobar pedido, ${plata(30)}`));
    expect(screen.queryByLabelText("Cajas")).toBeNull();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("30 cajas");
    volver();
    fireEvent.click(boton("Volver a empezar el ejemplo"));
    expect(enlace(ver)).toHaveTextContent(`Ver pedido, ${plata(base)}`);
    expect(pendientes()).toBe(6);
  });
});

describe("Aprobar no es arreglar", () => {
  it("aprobada la cámara, sigue a 7 °C y nada sale en orden", () => {
    render(<PantallaHoy />);
    clic(enlace("Ver aviso de la cámara fría"));
    enviar(boton("Aprobar y avisar"));
    volver();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/está a 7\s°C/);
    expect(screen.queryByText(/^En orden/)).toBeNull();
  });

  it("ya en orden: 3 °C, 7 pasos, 4 pendientes y ventas de las 12:40", () => {
    render(<PantallaHoy />);
    fireEvent.click(boton("Ya en orden"));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/volvió a 3\s°C/);
    expect(screen.getAllByText(/^En orden/).length).toBeGreaterThanOrEqual(3);
    expect(screen.queryByText(/^Urgente/)).toBeNull();
    expect(screen.getAllByRole("list").some((l) => within(l).queryAllByRole("listitem").length === 7)).toBe(true);
    expect(pendientes()).toBe(4);
    expect(screen.getByRole("heading", { name: "$57,480 hoy" })).toBeInTheDocument();
  });
});

describe("Cambiar el texto", () => {
  it("se guarda sin enviar y se ve al abrir la acción", () => {
    render(<PantallaHoy />);
    fireEvent.click(boton("Cambiar el aviso de la cámara fría"));
    const campo = screen.getByLabelText("Lo que recibe Mantenimiento");
    fireEvent.change(campo, { target: { value: "  " } });
    fireEvent.click(boton("Guardar"));
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe el texto antes de guardarlo.");
    fireEvent.change(campo, { target: { value: "Texto nuevo" } });
    fireEvent.click(boton("Guardar"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(pendientes()).toBe(6);
    clic(enlace("Ver aviso de la cámara fría"));
    expect(screen.getByText("Texto nuevo")).toBeInTheDocument();
  });

  it("un pedido no deja cambiar solo el texto", () => {
    render(<PantallaHoy />);
    clic(enlace(/de leche entera$/));
    expect(screen.queryByRole("button", { name: "Cambiar" })).toBeNull();
  });
});

describe("Sedes", () => {
  it("elegir una sede desde una acción vuelve a Hoy y la muestra", () => {
    render(<PantallaHoy />);
    clic(enlace("Ver aviso de la cámara de entrada"));
    fireEvent.click(boton("Todas las sedes"));
    fireEvent.click(boton("Costa"));
    ir("#hoy");
    expect(texto()).toContain("Sede Costa lleva $6,050, 5 puntos por encima de lo esperado");
    expect(boton("Sede Costa")).toHaveFocus();
  });

  it("Escape cierra el menú y devuelve el foco", () => {
    render(<PantallaHoy />);
    fireEvent.click(boton("Todas las sedes"));
    expect(boton("Costa")).toBeVisible();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.getElementById("hoy-menu")).not.toBeVisible();
  });
});
