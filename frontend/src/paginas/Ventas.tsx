import { useEffect, useState } from "react";
import { api, type Venta } from "../api";
import { dinero, fecha } from "../util";

export default function Ventas() {
  const [ventas, setVentas] = useState<Venta[]>([]);
  const [error, setError] = useState("");
  const [abierta, setAbierta] = useState<number | null>(null);

  useEffect(() => {
    api.get<Venta[]>("/ventas?limite=50").then(setVentas).catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <h2>Ventas recientes</h2>
      {error && <p className="error" role="alert">{error}</p>}
      <table>
        <thead>
          <tr><th>#</th><th>Fecha</th><th>Total</th><th></th></tr>
        </thead>
        <tbody>
          {ventas.map((v) => (
            <>
              <tr key={v.id}>
                <td>{v.id}</td>
                <td>{fecha(v.fecha)}</td>
                <td>{dinero(v.total)}</td>
                <td><button onClick={() => setAbierta(abierta === v.id ? null : v.id)}>Detalle</button></td>
              </tr>
              {abierta === v.id && (
                <tr key={`d${v.id}`}>
                  <td colSpan={4}>
                    {v.items.map((i) => (
                      <div key={i.producto_id}>
                        Producto {i.producto_id}: {i.cantidad} × {dinero(i.precio_unitario)} = {dinero(i.subtotal)}
                      </div>
                    ))}
                  </td>
                </tr>
              )}
            </>
          ))}
        </tbody>
      </table>
      {ventas.length === 0 && !error && <p className="vacio">Aún no hay ventas.</p>}
    </>
  );
}
