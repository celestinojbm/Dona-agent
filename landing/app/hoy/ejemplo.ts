// landing/app/hoy/ejemplo.ts — El resto de los datos inventados de Hoy.

import type { Paso, Tono } from "./acciones";
import type { NombreIcono } from "./formas";

type Modelo = "ojo" | "lapiz" | "cuenta";
export const MODELO: Record<Modelo, string> = { ojo: "Gemini", lapiz: "Claude", cuenta: "GPT" };

export interface Pendiente {
  /** Posición en ACCIONES. */
  accion: number;
  tono: Tono;
  titulo: string;
  detalle: string;
  modelos: [Modelo, Modelo];
}

export const SEGUNDA: Pendiente = {
  accion: 1,
  tono: "urgente",
  titulo: "Línea de empaque parada",
  detalle: "Centro de distribución Sur. Desde las 10:15 AM, frena 3 entregas.",
  modelos: ["ojo", "lapiz"],
};
export const SEGUNDA_EN_ORDEN: Pendiente = {
  ...SEGUNDA,
  tono: "enOrden",
  titulo: "Línea de empaque en marcha",
  detalle: "Centro de distribución Sur. Arrancó a las 11:58 AM y salieron las 3 entregas.",
};

export const PUEDE_ESPERAR: Pendiente[] = [
  {
    accion: 2,
    tono: "atencion",
    titulo: "Quedan 6 cajas de leche entera",
    detalle: "Sede Norte. El mínimo es 20 y se acaban mañana.",
    modelos: ["cuenta", "lapiz"],
  },
  {
    accion: 3,
    tono: "atencion",
    titulo: "Cámara de entrada sin señal",
    detalle: "Sede Norte. Desde las 9:40 AM.",
    modelos: ["ojo", "lapiz"],
  },
  {
    accion: 4,
    tono: "atencion",
    titulo: "Factura vencida hace 8 días",
    detalle: "Sede Este. Cliente Ejemplo debe $1,850.",
    modelos: ["cuenta", "lapiz"],
  },
  {
    accion: 5,
    tono: "informativo",
    titulo: "Agua de 1 L para el fin de semana",
    detalle: "Sede Norte. Conviene pedir antes del jueves.",
    modelos: ["cuenta", "lapiz"],
  },
];

/** El recorrido de la cámara fría cuando ya se arregló. */
export const RECORRIDO_EN_ORDEN: Paso[] = [
  { icono: "sede", titulo: "Sede Centro", detalle: "10:45 AM. El sensor pasó de 5 °C." },
  { icono: "ojo", titulo: "Gemini lo vio", detalle: "La subida no se detenía sola." },
  { icono: "lapiz", titulo: "Claude redactó", detalle: "El aviso para mantenimiento." },
  { icono: "cuenta", titulo: "GPT revisó", detalle: "Había $2,140 en producto." },
  { icono: "visto", titulo: "Ana aprobó", detalle: "11:21 AM. Queda en Registro." },
  { icono: "flecha", titulo: "Mantenimiento", detalle: "11:55 AM. Avisó que la reparó." },
  { icono: "visto", titulo: "En orden", detalle: "En su rango desde las 12:10 PM." },
];

export interface Sede {
  nombre: string;
  /** null en Distribución, que no vende. */
  ventas: number | null;
  avance: number | null;
  tono?: Tono;
}
export interface Region {
  nombre: string;
  sedes: Sede[];
}

const sede = (nombre: string, ventas: number | null, avance: number | null, tono?: Tono): Sede => ({
  nombre,
  ventas,
  avance,
  tono,
});

export const REGIONES: Region[] = [
  {
    nombre: "Norte",
    sedes: [
      sede("Norte", 4120, 36, "atencion"),
      sede("Noreste", 3210, 43),
      sede("Noroeste", 2840, 45),
      sede("Valle", 2150, 46),
    ],
  },
  {
    nombre: "Centro",
    sedes: [
      sede("Centro", 6240, 48, "urgente"),
      sede("Este", 3960, 43, "atencion"),
      sede("Oeste", 4870, 46),
      sede("Plaza", 3100, 44),
    ],
  },
  {
    nombre: "Sur",
    sedes: [
      sede("Sur", 5380, 44),
      sede("Sureste", 6380, 45),
      sede("Costa", 6050, 47),
      sede("Distribución", null, null, "urgente"),
    ],
  },
];

/** Lo mismo a las 12:40 PM, con las dos urgencias resueltas. */
export const REGIONES_EN_ORDEN: Region[] = REGIONES.map((region) => ({
  ...region,
  sedes: region.sedes.map((s) => ({
    ...s,
    ventas: s.ventas && Math.round((s.ventas * 1.19) / 10) * 10,
    avance: s.avance && Math.round(s.avance * 1.19),
    tono: s.tono === "urgente" ? ("enOrden" as const) : s.tono,
  })),
}));

/** Porcentaje de la meta del día que tocaría llevar a esta hora. */
export const ESPERADO = 42;
export const ESPERADO_EN_ORDEN = 50;

export const TRABAJO_MODELOS: { cuantos: number; modelo: Modelo; hizo: string }[] = [
  { cuantos: 212, modelo: "ojo", hizo: "lecturas miradas, 3 problemas encontrados" },
  { cuantos: 9, modelo: "lapiz", hizo: "avisos y pedidos redactados" },
  { cuantos: 14, modelo: "cuenta", hizo: "precios revisados, 1 corregido" },
];

export const SECCIONES = [
  "Hoy",
  "Acciones",
  "Conexiones",
  "Estudio",
  "Resultados",
  "Registro",
  "Ajustes",
];
export const SECCIONES_CELULAR: [string, NombreIcono][] = [
  ["Hoy", "sede"],
  ["Acciones", "visto"],
  ["Estudio", "estrella"],
  ["Conexiones", "enlace"],
  ["Más", "mas"],
];
