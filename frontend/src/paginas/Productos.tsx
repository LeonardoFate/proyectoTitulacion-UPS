import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Producto } from "../api";
import { useSesion } from "../sesion";
import { aDecimal, dinero } from "../util";

export default function Productos() {
  const { usuario } = useSesion();
  const esDueno = usuario?.rol === "dueno";
  const [q, setQ] = useState("");
  const [bajo, setBajo] = useState(false);
  const [lista, setLista] = useState<Producto[]>([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const cargar = useCallback(() => {
    api
      .get<Producto[]>(`/productos?limite=100&stock_bajo=${bajo}&q=${encodeURIComponent(q)}`)
      .then(setLista)
      .catch((e) => setError(e.message));
  }, [q, bajo]);

  useEffect(() => {
    const t = setTimeout(cargar, 250);
    return () => clearTimeout(t);
  }, [cargar]);

  async function crear(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setError("");
    setMsg("");
    try {
      await api.post("/productos", {
        sku: String(f.get("sku")).trim(),
        nombre: String(f.get("nombre")).trim(),
        precio_venta: aDecimal(String(f.get("precio") || "0")),
        costo: aDecimal(String(f.get("costo") || "0")),
        stock_minimo: Number(f.get("minimo") || 0),
        requiere_inspeccion: f.get("insp") === "on",
      });
      e.currentTarget.reset();
      setMsg("Producto creado.");
      cargar();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function ajustar(p: Producto) {
    const c = prompt(`Ajuste de stock de ${p.nombre} (positivo suma, negativo resta):`);
    if (c === null || c.trim() === "" || !Number.isInteger(Number(c))) return;
    const motivo = prompt("Motivo del ajuste (obligatorio):");
    if (!motivo || motivo.trim().length < 3) return;
    setError("");
    try {
      await api.post(`/productos/${p.id}/ajuste`, { cantidad: Number(c), motivo: motivo.trim() });
      cargar();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <h2>Productos</h2>
      <div className="fila">
        <input type="search" placeholder="Buscar…" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="en-linea">
          <input type="checkbox" checked={bajo} onChange={(e) => setBajo(e.target.checked)} /> Solo stock bajo
        </label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="ok" role="status">{msg}</p>}
      <table>
        <thead>
          <tr>
            <th>SKU</th><th>Nombre</th><th>Precio</th>
            {esDueno && <th>Costo</th>}
            <th>Stock</th><th>Cuarentena</th><th>Inspección</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {lista.map((p) => (
            <tr key={p.id} className={p.activo ? "" : "inactivo"}>
              <td>{p.sku}</td>
              <td>{p.nombre}</td>
              <td>{dinero(p.precio_venta)}</td>
              {esDueno && <td>{dinero(p.costo)}</td>}
              <td className={p.stock_disponible <= p.stock_minimo ? "bajo" : ""}>{p.stock_disponible}</td>
              <td>{p.stock_cuarentena}</td>
              <td>{p.requiere_inspeccion ? "sí" : "no"}</td>
              <td>
                <Link to={`/productos/${p.id}/kardex`}>Kardex</Link>{" "}
                {esDueno && <button onClick={() => ajustar(p)}>Ajustar stock</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {esDueno ? (
        <form className="formulario" onSubmit={crear}>
          <h3>Nuevo producto</h3>
          <input name="sku" placeholder="SKU" required />
          <input name="nombre" placeholder="Nombre" required />
          <input name="precio" placeholder="Precio de venta" inputMode="decimal" />
          <input name="costo" placeholder="Costo" inputMode="decimal" />
          <input name="minimo" placeholder="Stock mínimo" inputMode="numeric" />
          <label className="en-linea"><input type="checkbox" name="insp" /> Requiere inspección</label>
          <button className="primario">Crear</button>
        </form>
      ) : (
        <p className="vacio">Solo el dueño puede crear productos y ajustar stock.</p>
      )}
    </>
  );
}
