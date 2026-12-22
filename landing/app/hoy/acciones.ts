// landing/app/hoy/acciones.ts — Las 6 acciones de ejemplo de la pantalla Hoy.
//
// Todo es inventado: cadena, sedes, cifras y destinatarios. Nada se envía.
// Los textos de un pedido salen de una sola función (`conCantidad`) para que
// el título, el total, el correo y el botón nunca se contradigan.

import type { NombreIcono } from "./formas";

export type Tono = "urgente" | "atencion" | "informativo" | "aprobado" | "enOrden";

export interface Paso {
  icono: NombreIcono;
  titulo: string;
  detalle: string;
  /** Textos que reemplazan a los de arriba cuando la acción ya se aprobó. */
  alAprobar?: { titulo: string; detalle: string };
}

export interface ReglaCantidad {
  base: number;
  precio: number;
  hay: number;
  minimo: number;
  maximo: number;
}

export interface Accion {
  id: string;
  tono: Tono;
  sede: string;
  tipo: "aviso" | "pedido" | "recordatorio";
  titulo: string;
  /** Botón de dentro, el único que envía. */
  boton: string;
  /** Botón de Hoy, que solo abre la acción. */
  ver: string;
  /** Completa el nombre accesible de `ver`. */
  de: string;
  enviado: string;
  hecho: string;
  editable: boolean;
  recibe: string;
  mensaje: string;
  cantidad?: ReglaCantidad;
  pasos: Paso[];
  datos: [string, string][];
}

const faltaTuSi = (detalle = "Nada sale sin que lo apruebes."): Paso => ({
  icono: "persona",
  titulo: "Falta tu sí",
  detalle,
  alAprobar: { titulo: "Ana aprobó", detalle: "Queda en Registro." },
});
const sinDeshacer = (que: string): [string, string] => ["Se puede deshacer", `No, ${que} sale`];
const GERENTE: [string, string] = ["También puede aprobar", "Gerente de la sede"];

export const ACCIONES: Accion[] = [
  {
    id: "camara",
    tono: "urgente",
    sede: "Sede Centro",
    tipo: "aviso",
    titulo: "Avisar a mantenimiento por la cámara fría",
    boton: "Aprobar y avisar",
    ver: "Ver aviso",
    de: " de la cámara fría",
    enviado: "Aviso enviado a Mantenimiento",
    hecho: "Aviso enviado",
    editable: true,
    recibe: "Lo que recibe Mantenimiento",
    mensaje:
      "Hola. La cámara fría de Sede Centro está a 7 °C y sigue subiendo desde las 10:45 AM. Lo normal es de 2 a 5 °C. ¿Pueden pasar a revisarla ahora? El gerente de la sede los espera.",
    pasos: [
      { icono: "sede", titulo: "Sede Centro", detalle: "10:45 AM. El sensor pasó de 5 °C." },
      { icono: "ojo", titulo: "Gemini lo vio", detalle: "La subida no se detiene sola." },
      { icono: "lapiz", titulo: "Claude redactó", detalle: "El aviso para mantenimiento." },
      { icono: "cuenta", titulo: "GPT revisó", detalle: "Hay $2,140 en producto adentro." },
      faltaTuSi(),
      {
        icono: "flecha",
        titulo: "Mantenimiento",
        detalle: "Recibe el aviso en el momento.",
        alAprobar: { titulo: "Mantenimiento avisado", detalle: "El gerente de la sede los espera." },
      },
    ],
    datos: [
      ["Producto en riesgo", "$2,140"],
      ["Costo de aprobar", "Ninguno"],
      GERENTE,
      sinDeshacer("el aviso"),
    ],
  },
  {
    id: "empaque",
    tono: "urgente",
    sede: "Distribución Sur",
    tipo: "aviso",
    titulo: "Avisar a mantenimiento por la línea de empaque",
    boton: "Avisar a mantenimiento",
    ver: "Ver aviso",
    de: " de la línea de empaque",
    enviado: "Aviso enviado a Mantenimiento",
    hecho: "Aviso enviado",
    editable: true,
    recibe: "Lo que recibe Mantenimiento",
    mensaje:
      "Hola. Una línea de empaque del Centro de distribución Sur está parada desde las 10:15 AM y frena 3 entregas de hoy. ¿Pueden pasar a revisarla ahora? El jefe de turno los espera.",
    pasos: [
      { icono: "sede", titulo: "Distribución Sur", detalle: "10:15 AM. La línea se paró." },
      { icono: "ojo", titulo: "Gemini lo vio", detalle: "Hay 3 entregas detenidas." },
      { icono: "lapiz", titulo: "Claude redactó", detalle: "El aviso para mantenimiento." },
      faltaTuSi(),
      {
        icono: "flecha",
        titulo: "Mantenimiento",
        detalle: "Recibe el aviso en el momento.",
        alAprobar: { titulo: "Mantenimiento avisado", detalle: "El jefe de turno los espera." },
      },
    ],
    datos: [
      ["Entregas detenidas", "3"],
      ["Costo de aprobar", "Ninguno"],
      ["También puede aprobar", "Gerente del centro"],
      sinDeshacer("el aviso"),
    ],
  },
  {
    id: "leche",
    tono: "atencion",
    sede: "Sede Norte",
    tipo: "pedido",
    cantidad: { base: 24, precio: 13, hay: 6, minimo: 20, maximo: 200 },
    titulo: "Pedir {cajas} de leche entera",
    boton: "Aprobar pedido, {total}",
    ver: "Ver pedido, {total}",
    de: ", de leche entera",
    enviado: "Pedido enviado al proveedor",
    hecho: "Pedido enviado",
    editable: false,
    recibe: "Lo que recibe el proveedor",
    mensaje:
      "Hola. Queremos pedir {cajas} de leche entera para Sede Norte, por {total} en total. ¿Pueden entregar{las} mañana antes de las 11 AM? Gracias.",
    pasos: [
      { icono: "sede", titulo: "Inventario", detalle: "Quedan 6 cajas. El mínimo es 20." },
      { icono: "cuenta", titulo: "GPT calculó", detalle: "Se acaban mañana a las 11 AM." },
      { icono: "lapiz", titulo: "Claude preparó", detalle: "Un pedido de {cajas} por {total}." },
      faltaTuSi("Vence hoy a las 6 PM."),
      {
        icono: "flecha",
        titulo: "Proveedor",
        detalle: "Recibe la orden de compra.",
        alAprobar: { titulo: "Proveedor avisado", detalle: "Ya tiene la orden de compra." },
      },
    ],
    datos: [
      ["Total del pedido", "{total}"],
      ["Vence", "Hoy, 6 PM"],
      GERENTE,
      sinDeshacer("el pedido"),
    ],
  },
  {
    id: "entrada",
    tono: "atencion",
    sede: "Sede Norte",
    tipo: "aviso",
    titulo: "Avisar a seguridad por la cámara de entrada",
    boton: "Avisar a seguridad",
    ver: "Ver aviso",
    de: " de la cámara de entrada",
    enviado: "Aviso enviado a Seguridad",
    hecho: "Aviso enviado",
    editable: true,
    recibe: "Lo que recibe Seguridad",
    mensaje:
      "Hola. La cámara de entrada de Sede Norte no envía imagen desde las 9:40 AM. Las otras cámaras de la sede funcionan bien. ¿Pueden revisarla hoy? El gerente de la sede los recibe.",
    pasos: [
      { icono: "sede", titulo: "Sede Norte", detalle: "9:40 AM. Se perdió la imagen." },
      { icono: "ojo", titulo: "Gemini lo vio", detalle: "Las otras cámaras siguen bien." },
      { icono: "lapiz", titulo: "Claude redactó", detalle: "El aviso para seguridad." },
      faltaTuSi(),
      {
        icono: "flecha",
        titulo: "Seguridad",
        detalle: "Recibe el aviso en el momento.",
        alAprobar: { titulo: "Seguridad avisada", detalle: "El gerente de la sede los recibe." },
      },
    ],
    datos: [
      ["Sin imagen desde", "9:40 AM"],
      ["Costo de aprobar", "Ninguno"],
      GERENTE,
      sinDeshacer("el aviso"),
    ],
  },
  {
    id: "factura",
    tono: "atencion",
    sede: "Sede Este",
    tipo: "recordatorio",
    titulo: "Recordar la factura vencida a Cliente Ejemplo",
    boton: "Enviar recordatorio",
    ver: "Ver recordatorio",
    de: " de la factura vencida",
    enviado: "Recordatorio enviado a Cliente Ejemplo",
    hecho: "Recordatorio enviado",
    editable: true,
    recibe: "Lo que recibe Cliente Ejemplo",
    mensaje:
      "Hola. Su factura de $1,850 venció el 14 de diciembre y todavía no vemos el pago. Si ya lo hicieron, ¿nos pueden enviar el comprobante? Si no, ¿qué día piensan pagarla? Gracias.",
    pasos: [
      { icono: "sede", titulo: "Sede Este", detalle: "La factura venció el 14 de diciembre." },
      { icono: "cuenta", titulo: "GPT revisó", detalle: "No hay ningún pago registrado." },
      { icono: "lapiz", titulo: "Claude redactó", detalle: "Un recordatorio amable." },
      faltaTuSi(),
      {
        icono: "flecha",
        titulo: "Cliente Ejemplo",
        detalle: "Recibe el recordatorio.",
        alAprobar: { titulo: "Cliente avisado", detalle: "Ya tiene el recordatorio." },
      },
    ],
    datos: [
      ["Por cobrar", "$1,850"],
      ["Costo de aprobar", "Ninguno"],
      GERENTE,
      sinDeshacer("el recordatorio"),
    ],
  },
  {
    id: "agua",
    tono: "informativo",
    sede: "Sede Norte",
    tipo: "pedido",
    cantidad: { base: 20, precio: 7, hay: 10, minimo: 30, maximo: 200 },
    titulo: "Pedir {cajas} de agua de 1 L",
    boton: "Aprobar pedido, {total}",
    ver: "Ver pedido, {total}",
    de: ", de agua de 1 L",
    enviado: "Pedido enviado al proveedor",
    hecho: "Pedido enviado",
    editable: false,
    recibe: "Lo que recibe el proveedor",
    mensaje:
      "Hola. Queremos pedir {cajas} de agua de 1 L para Sede Norte, por {total} en total. ¿Pueden entregar{las} antes del sábado? Gracias.",
    pasos: [
      { icono: "sede", titulo: "Inventario", detalle: "Quedan 10 cajas. El mínimo es 30." },
      { icono: "cuenta", titulo: "GPT calculó", detalle: "No alcanzan para el fin de semana." },
      { icono: "lapiz", titulo: "Claude preparó", detalle: "Un pedido de {cajas} por {total}." },
      faltaTuSi("Vence el jueves."),
      {
        icono: "flecha",
        titulo: "Proveedor",
        detalle: "Recibe la orden de compra.",
        alAprobar: { titulo: "Proveedor avisado", detalle: "Ya tiene la orden de compra." },
      },
    ],
    datos: [
      ["Total del pedido", "{total}"],
      ["Vence", "Jueves"],
      GERENTE,
      sinDeshacer("el pedido"),
    ],
  },
];

export const enDolares = (n: number) => `$${n.toLocaleString("en-US")}`;
export const enCajas = (n: number) => `${n} ${n === 1 ? "caja" : "cajas"}`;

/** La acción con todos sus textos calculados para `cantidad` cajas. */
export function conCantidad(accion: Accion, cantidad?: number): Accion {
  const regla = accion.cantidad;
  if (!regla) return accion;
  const n = cantidad ?? regla.base;
  const llena = (texto: string) =>
    texto
      .replaceAll("{cajas}", enCajas(n))
      .replaceAll("{total}", enDolares(n * regla.precio))
      .replaceAll("{las}", n === 1 ? "la" : "las");
  return {
    ...accion,
    titulo: llena(accion.titulo),
    boton: llena(accion.boton),
    ver: llena(accion.ver),
    mensaje: llena(accion.mensaje),
    datos: accion.datos.map(([dato, valor]) => [dato, llena(valor)]),
    pasos: accion.pasos.map((paso) => ({
      ...paso,
      detalle:
        paso.icono === "lapiz" && n !== regla.base
          ? `Propuso ${enCajas(regla.base)}. Tú pediste ${n}.`
          : llena(paso.detalle),
    })),
  };
}

export type Revision = { cantidad: number; aviso?: string } | { error: string };

/** Lo escrito a mano: o una cantidad que sirve, o por qué no sirve. */
export function revisarCantidad(regla: ReglaCantidad, escrito: string): Revision {
  const texto = escrito.trim();
  if (!texto) return { error: "Escribe cuántas cajas quieres." };
  if (!/^\d+$/.test(texto)) return { error: "Usa solo números enteros." };
  const n = Number(texto);
  if (n < 1) return { error: "Pide al menos 1 caja." };
  if (n > regla.maximo) return { error: `Lo máximo por pedido son ${regla.maximo} cajas.` };
  const quedarian = regla.hay + n;
  return quedarian < regla.minimo
    ? { cantidad: n, aviso: `Con ${enCajas(n)} llegas a ${quedarian}. El mínimo es ${regla.minimo}.` }
    : { cantidad: n };
}
