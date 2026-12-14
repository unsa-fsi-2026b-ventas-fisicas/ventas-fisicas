export type Session = {
  usuario: string;
  empresa: string;
  caja: string;
  caja_id: number;
};
export type Article = {
  codigo: string;
  barras: string;
  descripcion: string;
  familia: string;
  precio: string;
  disponible: number;
};
export type Shift = {
  id: number;
  operador: string;
  apertura: string;
  cierre: string | null;
  fondo: string;
  contado: string | null;
  efectivo: string;
  tarjeta: string;
  esperado: string;
  operaciones: number;
  anuladas: number;
  diferencia: string | null;
};
export type Shifts = { actual: Shift | null; anteriores: Shift[] };
export type Item = {
  articulo_codigo: string;
  descripcion: string;
  cantidad: number;
  importe: string;
  precio_unitario: string;
};
export type Sale = {
  id: number;
  ticket: string;
  turno: number | null;
  fecha: string;
  operador: string;
  cliente: string;
  cliente_ref: string;
  items: Item[];
  medio: string;
  subtotal: string;
  igv: string;
  total: string;
  recibido: string | null;
  vuelto: string | null;
  motivo_anulacion: string;
  referencia: string;
  estado: string;
  despacho: string;
  direccion: string;
  solicitar_despacho: boolean;
};

export const sol = (valor: number | string) =>
  "S/ " +
  Number(valor).toLocaleString("es-PE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
export const fechaHora = (valor: string) =>
  new Intl.DateTimeFormat("es-PE", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "America/Lima",
  }).format(new Date(valor));
export const hoy = () =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
export const mensaje = (e: unknown) =>
  e instanceof Error ? e.message : "No fue posible completar la operación.";

function detalle(data: unknown): string {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.map(detalle).join(" ");
  if (data && typeof data === "object") {
    const obj = data as Record<string, unknown>;
    return detalle(
      obj.detalle || obj.detail || obj.error || Object.values(obj),
    );
  }
  return "";
}

export class ErrorAPI extends Error {
  constructor(
    public status: number,
    texto: string,
  ) {
    super(texto);
  }
}
export async function api<T>(ruta: string, datos?: unknown): Promise<T> {
  const token =
    document.cookie
      .split("; ")
      .find((k) => k.startsWith("csrftoken="))
      ?.slice(10) || "";
  const r = await fetch("/api/" + ruta, {
    method: datos === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers:
      datos === undefined
        ? {}
        : { "Content-Type": "application/json", "X-CSRFToken": token },
    body: datos === undefined ? undefined : JSON.stringify(datos),
  });
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok)
    throw new ErrorAPI(
      r.status,
      detalle(body) || "No se pudo completar la solicitud (" + r.status + ").",
    );
  if (body === null)
    throw new Error("El servidor devolvió una respuesta inesperada.");
  return body as T;
}
