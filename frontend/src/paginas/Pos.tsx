import { useEffect, useMemo, useState } from "react";
import { api, type Cliente, type Producto, type Venta } from "../api";
import { dinero } from "../util";

type Linea = { producto: Producto; cantidad: number };

export default function Pos() {
  const [q, setQ] = useState("");
  const [resultados, setResultados] = useState<Producto[]>([]);
  const [carrito, setCarrito] = useState<Linea[]>([]);
  const [clientes, setClientes] = useState<Cliente[]>([]);
  const [clienteId, setClienteId] = useState("");
  const [error, setError] = useState("");
  const [recibo, setRecibo] = useState<Venta | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    api.get<Cliente[]>("/clientes?limite=200").then(setClientes).catch(() => {});
  }, []);

  // Búsqueda con pequeña espera para no pedir en cada tecla.
  useEffect(() => {
    const t = setTimeout(() => {
      api
        .get<Producto[]>(`/productos?activo=true&limite=30&q=${encodeURIComponent(q)}`)
        .then(setResultados)
        .catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  const total = useMemo(
    () => carrito.reduce((s, l) => s + Number(l.producto.precio_venta) * l.cantidad, 0),
    [carrito],
  );

  function agregar(p: Producto) {
    setError("");
    setRecibo(null);
    setCarrito((c) => {
      const i = c.findIndex((l) => l.producto.id === p.id);
      if (i === -1) return [...c, { producto: p, cantidad: 1 }];
      return c.map((l, j) => (j === i ? { ...l, cantidad: Math.min(l.cantidad + 1, p.stock_disponible) } : l));
    });
  }

  function cambiarCantidad(id: number, cantidad: number) {
    setCarrito((c) =>
      c.flatMap((l) => (l.producto.id !== id ? [l] : cantidad <= 0 ? [] : [{ ...l, cantidad }])),
    );
  }

  async function cobrar() {
    setError("");
    setEnviando(true);
    try {
      const v = await api.post<Venta>("/ventas", {
        cliente_id: clienteId ? Number(clienteId) : null,
        items: carrito.map((l) => ({ producto_id: l.producto.id, cantidad: l.cantidad })),
      });
      setRecibo(v);
      setCarrito([]);
      setClienteId("");
      // refrescar stock mostrado
      setResultados(await api.get<Producto[]>(`/productos?activo=true&limite=30&q=${encodeURIComponent(q)}`));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="dos-columnas">
      <section>
        <h2>Productos</h2>
        <input
          type="search"
          placeholder="Buscar por nombre o SKU…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          autoFocus
        />
        <ul className="lista">
          {resultados.map((p) => {
            const sinPrecio = Number(p.precio_venta) <= 0;
            const agotado = p.stock_disponible <= 0;
            return (
              <li key={p.id}>
                <div>
                  <strong>{p.nombre}</strong>
                  <small>
                    {p.sku} · stock {p.stock_disponible}
                    {p.stock_cuarentena > 0 && ` (+${p.stock_cuarentena} en cuarentena)`}
                  </small>
                </div>
                <span>{sinPrecio ? "sin precio" : dinero(p.precio_venta)}</span>
                <button disabled={agotado || sinPrecio} onClick={() => agregar(p)}>
                  Agregar
                </button>
              </li>
            );
          })}
          {resultados.length === 0 && <li className="vacio">Sin resultados.</li>}
        </ul>
      </section>

      <section>
        <h2>Venta</h2>
        {recibo && (
          <p className="ok" role="status">
            Venta #{recibo.id} registrada por {dinero(recibo.total)}.
          </p>
        )}
        {carrito.length === 0 ? (
          <p className="vacio">Agrega productos para vender.</p>
        ) : (
          <table>
            <thead>
              <tr><th>Producto</th><th>Cant.</th><th>Subtotal</th></tr>
            </thead>
            <tbody>
              {carrito.map((l) => (
                <tr key={l.producto.id}>
                  <td>{l.producto.nombre}</td>
                  <td>
                    <input
                      type="number"
                      className="cantidad"
                      min={0}
                      max={l.producto.stock_disponible}
                      value={l.cantidad}
                      onChange={(e) => cambiarCantidad(l.producto.id, Number(e.target.value))}
                    />
                  </td>
                  <td>{dinero(Number(l.producto.precio_venta) * l.cantidad)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <label>
          Cliente (opcional)
          <select value={clienteId} onChange={(e) => setClienteId(e.target.value)}>
            <option value="">Consumidor final</option>
            {clientes.map((c) => (
              <option key={c.id} value={c.id}>{c.nombre}</option>
            ))}
          </select>
        </label>
        <p className="total">Total estimado: {dinero(total)}</p>
        <small>El precio final lo confirma el servidor al cobrar.</small>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primario" disabled={carrito.length === 0 || enviando} onClick={cobrar}>
          {enviando ? "Cobrando…" : "Cobrar"}
        </button>
      </section>
    </div>
  );
}
