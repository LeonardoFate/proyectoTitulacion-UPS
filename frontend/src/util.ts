export const dinero = (v: string | number) => `$${Number(v).toFixed(2)}`;
export const fecha = (s: string | null) => (s ? new Date(s).toLocaleString("es-EC") : "");
// Convierte "12,5" o "12.5" en "12.50" para enviar a la API (texto, no float).
export const aDecimal = (s: string) => {
  const n = Number(s.replace(",", "."));
  return Number.isFinite(n) ? n.toFixed(2) : s;
};
