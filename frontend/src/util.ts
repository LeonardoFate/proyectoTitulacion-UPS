export const dinero = (v: string | number) => `$${Number(v).toFixed(2)}`;
// Zona horaria del negocio (la misma que usa el backend para los filtros por fecha). Se fija aquí para
// que las horas se vean igual aunque el reloj del equipo esté en otra zona.
export const ZONA = "America/Guayaquil";
export const fecha = (s: string | null) =>
  s ? new Date(s).toLocaleString("es-EC", { timeZone: ZONA }) : "";
// Convierte "12,5" o "12.5" en "12.50" para enviar a la API (texto, no float).
export const aDecimal = (s: string) => {
  const n = Number(s.replace(",", "."));
  return Number.isFinite(n) ? n.toFixed(2) : s;
};

// Identificador aleatorio para claves de idempotencia. `randomUUID` solo existe en contextos
// seguros (HTTPS o localhost); `getRandomValues` funciona también por HTTP en la red del local.
export const nuevaClave = (): string =>
  typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
