import { Fragment, useCallback, useEffect, useState } from "react";
import { api, type Venta } from "../api";
import { useSesion } from "../sesion";
import { dinero, fecha } from "../util";

export default function Ventas() {
  const { usuario } = useSesion();
  const esDueno = usuario?.rol === "dueno";
  const [ventas, setVentas] = useState<Venta[]>([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [abierta, setAbierta] = useState<number | null>(null);
  // Días en la zona horaria del negocio (el servidor interpreta "desde" y "hasta" así).
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");

  const cargar = useCallback(() => {
    const filtros = new URLSearchParams({ limite: "50" });
    if (desde) filtros.set("desde", desde);
    if (hasta) filtros.set("hasta", hasta);
    api.get<Venta[]>(`/ventas?${filtros}`).then(setVentas).catch((e) => setError(e.message));
  }, [desde, hasta]);

  useEffect(cargar, [cargar]);

  async function anular(v: Venta) {
    const motivo = prompt(`Anular la venta #${v.id} por ${dinero(v.total)}.
Motivo (obligatorio):`);
    if (!motivo || motivo.trim().length < 3) return;
    setError("");
    setMsg("");
    try {
      await api.post(`/ventas/${v.id}/anular`, { motivo: motivo.trim() });
      setMsg(`Venta #${v.id} anulada: el stock volvió al inventario.`);
      cargar();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <h2>Ventas</h2>
      <div className="fila">
        <label className="en-linea">Desde <input type="date" value={desde} max={hasta || undefined} onChange={(e) => setDesde(e.target.value)} /></label>
        <label className="en-linea">Hasta <input type="date" value={hasta} min={desde || undefined} onChange={(e) => setHasta(e.target.value)} /></label>
        {(desde || hasta) && <button onClick={() => { setDesde(""); setHasta(""); }}>Quitar filtro</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="ok" role="status">{msg}</p>}
      <table>
        <thead>
          <tr><th>#</th><th>Fecha</th><th>Total</th><th>Estado</th><th></th></tr>
        </thead>
        <tbody>
          {ventas.map((v) => (
            <Fragment key={v.id}>
              <tr className={v.estado === "anulada" ? "inactivo" : ""}>
                <td>{v.id}</td>
                <td>{fecha(v.fecha)}</td>
                <td>{dinero(v.total)}</td>
                <td>{v.estado === "anulada" ? "Anulada" : "Completada"}</td>
                <td>
                  <button onClick={() => setAbierta(abierta === v.id ? null : v.id)}>Detalle</button>{" "}
                  {esDueno && v.estado === "completada" && (
                    <button className="peligro" onClick={() => anular(v)}>Anular</button>
                  )}
                </td>
              </tr>
              {abierta === v.id && (
                <tr>
                  <td colSpan={5}>
                    {v.items.map((i) => (
                      <div key={i.producto_id}>
                        Producto {i.producto_id}: {i.cantidad} × {dinero(i.precio_unitario)} = {dinero(i.subtotal)}
                      </div>
                    ))}
                    {v.estado === "anulada" && (
                      <p className="nota">
                        Anulada el {fecha(v.anulada_en)}. Motivo: {v.motivo_anulacion}
                      </p>
                    )}
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      {ventas.length === 0 && !error && <p className="vacio">{desde || hasta ? "No hay ventas en ese rango." : "Aún no hay ventas."}</p>}
    </>
  );
}
