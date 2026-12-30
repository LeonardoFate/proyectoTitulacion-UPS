// Cliente de la API. El token vive en sessionStorage (se pierde al cerrar la pestaña).
const BASE = "/api";
const CLAVE = "ferrejeff_token";

export const token = {
  get: () => sessionStorage.getItem(CLAVE),
  set: (t: string) => sessionStorage.setItem(CLAVE, t),
  olvidar: () => sessionStorage.removeItem(CLAVE),
};

export class ErrorApi extends Error {
  constructor(public status: number, mensaje: string) {
    super(mensaje);
  }
}

let alExpirar: () => void = () => {};
export const onSesionExpirada = (f: () => void) => (alExpirar = f);

function mensaje(cuerpo: unknown, status: number): string {
  const d = (cuerpo as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => (e as { msg?: string }).msg ?? "dato inválido").join("; ");
  return `Error ${status}`;
}

async function pedir<T>(ruta: string, init: RequestInit = {}, conSesion = true): Promise<T> {
  const headers = new Headers(init.headers);
  const t = token.get();
  if (conSesion && t) headers.set("Authorization", `Bearer ${t}`);
  let r: Response;
  try {
    r = await fetch(BASE + ruta, { ...init, headers });
  } catch {
    throw new ErrorApi(0, "No se pudo conectar con el servidor.");
  }
  if (r.status === 401 && conSesion) {
    token.olvidar();
    alExpirar();
  }
  if (!r.ok) {
    let cuerpo: unknown = null;
    try {
      cuerpo = await r.json();
    } catch {
      /* sin cuerpo JSON */
    }
    throw new ErrorApi(r.status, mensaje(cuerpo, r.status));
  }
  return (await r.json()) as T;
}

const json = (cuerpo: unknown): RequestInit => ({
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(cuerpo),
});

export const api = {
  get: <T>(ruta: string) => pedir<T>(ruta),
  post: <T>(ruta: string, cuerpo: unknown, cabeceras: Record<string, string> = {}) => {
    const base = json(cuerpo);
    return pedir<T>(ruta, { method: "POST", ...base, headers: { ...(base.headers as object), ...cabeceras } });
  },
  patch: <T>(ruta: string, cuerpo: unknown) => pedir<T>(ruta, { method: "PATCH", ...json(cuerpo) }),
  subir: <T>(ruta: string, archivo: File) => {
    const f = new FormData();
    f.append("archivo", archivo);
    return pedir<T>(ruta, { method: "POST", body: f });
  },
  login: (usuario: string, password: string) =>
    pedir<{ access_token: string }>(
      "/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ username: usuario, password }),
      },
      false,
    ),
  // La imagen requiere sesión: se pide con el token y se muestra como blob.
  async imagen(inspeccionId: number): Promise<string> {
    const r = await fetch(`${BASE}/inspecciones/${inspeccionId}/imagen`, {
      headers: { Authorization: `Bearer ${token.get() ?? ""}` },
    });
    if (!r.ok) throw new ErrorApi(r.status, "No se pudo cargar la imagen.");
    return URL.createObjectURL(await r.blob());
  },
};

export type Rol = "dueno" | "asistente";
export type Usuario = { id: number; nombre: string; usuario: string; rol: Rol };
export type Producto = {
  id: number; sku: string; nombre: string; categoria_id: number | null; tipo: string | null;
  precio_venta: string; costo: string; requiere_inspeccion: boolean;
  stock_disponible: number; stock_cuarentena: number; stock_minimo: number; activo: boolean;
};
export type Cliente = { id: number; nombre: string; identificacion: string | null; telefono: string | null };
export type Proveedor = { id: number; nombre: string; contacto: string | null };
export type DetalleVenta = { producto_id: number; cantidad: number; precio_unitario: string; subtotal: string };
export type Venta = {
  id: number; cliente_id: number | null; usuario_id: number; fecha: string | null; total: string;
  estado: "completada" | "anulada"; anulada_en: string | null; motivo_anulacion: string | null;
  items: DetalleVenta[];
};
export type Item = {
  id: number; recepcion_id: number; producto_id: number; lote_codigo: string; cantidad: number;
  estado: string; requiere_aprobacion_humana: boolean;
};
export type Deteccion = { clase: string; confianza: number };
export type Inspeccion = { id: number; resultado: string; estado_servicio: string; modelo_version: string; detecciones: Deteccion[] };
export type ItemDetalle = Item & { inspecciones: Inspeccion[] };
export type Recepcion = {
  id: number; compra_id: number | null; proveedor_id: number; fecha: string | null; estado: string; items: Item[];
};
export type ResultadoInspeccion = {
  item: Item; inspeccion: Inspeccion; motivo: string; requiere_aprobacion_humana: boolean;
};
export type DetalleCompra = { producto_id: number; cantidad: number; costo_unitario: string; subtotal: string };
export type Compra = {
  id: number; proveedor_id: number; usuario_id: number; fecha: string | null; total: string; estado: string;
  items: DetalleCompra[];
};
export type Movimiento = {
  id: number; producto_id: number; usuario_id: number | null; tipo: string; ubicacion: string;
  cantidad: number; ref_tipo: string | null; ref_id: number | null; motivo: string | null; fecha: string | null;
};
