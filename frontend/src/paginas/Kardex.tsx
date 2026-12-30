import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type Movimiento, type Producto } from "../api";
import { fecha } from "../util";

const TIPO: Record<string, string> = {
  recepcion: "Recepción",
  venta: "Venta",
  ajuste: "Ajuste",
  anulacion: "Anulación de venta",
};

export default function Kardex() {
  const { id } = useParams();
  const [producto, setProducto] = useState<Producto | null>(null);
  const [movs, setMovs] = useState<Movimiento[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Producto>(`/productos/${id}`).then(setProducto).catch((e) => setError(e.message));
    api.get<Movimiento[]>(`/productos/${id}/kardex?limite=200`).then(setMovs).catch((e) => setError(e.message));
  }, [id]);

  return (
    <>
      <p><Link to="/productos">← Productos</Link></p>
      <h2>Kardex{producto ? `: ${producto.nombre}` : ""}</h2>
      {producto && (
        <p>
          Disponible: <strong>{producto.stock_disponible}</strong> · En cuarentena: <strong>{producto.stock_cuarentena}</strong>
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <table>
        <thead>
          <tr><th>Fecha</th><th>Tipo</th><th>Ubicación</th><th>Cantidad</th><th>Referencia</th><th>Motivo</th></tr>
        </thead>
        <tbody>
          {movs.map((m) => (
            <tr key={m.id}>
              <td>{fecha(m.fecha)}</td>
              <td>{TIPO[m.tipo] ?? m.tipo}</td>
              <td>{m.ubicacion}</td>
              <td className={m.cantidad < 0 ? "bajo" : ""}>{m.cantidad > 0 ? `+${m.cantidad}` : m.cantidad}</td>
              <td>{m.ref_tipo ? `${m.ref_tipo} #${m.ref_id}` : ""}</td>
              <td>{m.motivo ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {movs.length === 0 && !error && <p className="vacio">Sin movimientos.</p>}
    </>
  );
}
