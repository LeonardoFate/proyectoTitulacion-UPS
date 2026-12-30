import { Fragment, useEffect, useMemo, useState } from "react";
import { api, type Compra, type Producto, type Proveedor } from "../api";
import { useSesion } from "../sesion";
import { aDecimal, dinero, fecha } from "../util";

type Linea = { producto_id: number; cantidad: number; costo: string };

export default function Compras() {
  const { usuario } = useSesion();
  const esDueno = usuario?.rol === "dueno";
  const [compras, setCompras] = useState<Compra[]>([]);
  const [proveedores, setProveedores] = useState<Proveedor[]>([]);
  const [productos, setProductos] = useState<Producto[]>([]);
  const [abierta, setAbierta] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  // formulario de la compra nueva
  const [proveedorId, setProveedorId] = useState("");
  const [lineas, setLineas] = useState<Linea[]>([]);
  const [productoId, setProductoId] = useState("");
  const [cantidad, setCantidad] = useState("1");
  const [costo, setCosto] = useState("");
  const [enviando, setEnviando] = useState(false);

  const cargar = () => api.get<Compra[]>("/compras?limite=50").then(setCompras).catch((e) => setError(e.message));

  useEffect(() => {
    cargar();
    api.get<Proveedor[]>("/proveedores?limite=200").then(setProveedores).catch(() => {});
    api.get<Producto[]>("/productos?activo=true&limite=500").then(setProductos).catch(() => {});
  }, []);

  const nombreProv = (id: number) => proveedores.find((p) => p.id === id)?.nombre ?? `#${id}`;
  const nombreProd = (id: number) => productos.find((p) => p.id === id)?.nombre ?? `Producto ${id}`;
  const total = useMemo(
    () => lineas.reduce((s, l) => s + l.cantidad * Number(aDecimal(l.costo)), 0),
    [lineas],
  );

  function agregarLinea() {
    setError("");
    const id = Number(productoId);
    const cant = Number(cantidad);
    const c = Number(aDecimal(costo));
    if (!id || !Number.isInteger(cant) || cant <= 0 || !(c > 0)) {
      setError("Elige un producto, una cantidad entera mayor que 0 y un costo mayor que 0.");
      return;
    }
    if (lineas.some((l) => l.producto_id === id)) {
      setError("Ese producto ya está en la compra: quítalo y vuelve a agregarlo con el valor correcto.");
      return;
    }
    setLineas([...lineas, { producto_id: id, cantidad: cant, costo: aDecimal(costo) }]);
    setProductoId("");
    setCantidad("1");
    setCosto("");
  }

  async function registrar() {
    setError("");
    setMsg("");
    setEnviando(true);
    try {
      const c = await api.post<Compra>("/compras", {
        proveedor_id: Number(proveedorId),
        items: lineas.map((l) => ({ producto_id: l.producto_id, cantidad: l.cantidad, costo_unitario: l.costo })),
      });
      setMsg(`Compra #${c.id} registrada por ${dinero(c.total)}. El stock entra al recibir la mercadería.`);
      setLineas([]);
      setProveedorId("");
      cargar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <h2>Compras a proveedores</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="ok" role="status">{msg}</p>}

      <table>
        <thead>
          <tr><th>#</th><th>Fecha</th><th>Proveedor</th><th>Total</th><th>Estado</th><th></th></tr>
        </thead>
        <tbody>
          {compras.map((c) => (
            <Fragment key={c.id}>
              <tr>
                <td>{c.id}</td>
                <td>{fecha(c.fecha)}</td>
                <td>{nombreProv(c.proveedor_id)}</td>
                <td>{dinero(c.total)}</td>
                <td>{c.estado}</td>
                <td><button onClick={() => setAbierta(abierta === c.id ? null : c.id)}>Detalle</button></td>
              </tr>
              {abierta === c.id && (
                <tr>
                  <td colSpan={6}>
                    {c.items.map((i) => (
                      <div key={i.producto_id}>
                        {nombreProd(i.producto_id)}: {i.cantidad} × {dinero(i.costo_unitario)} = {dinero(i.subtotal)}
                      </div>
                    ))}
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      {compras.length === 0 && <p className="vacio">Aún no hay compras.</p>}

      {esDueno ? (
        <section className="formulario">
          <h3>Nueva compra</h3>
          <select value={proveedorId} onChange={(e) => setProveedorId(e.target.value)}>
            <option value="">Proveedor…</option>
            {proveedores.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
          </select>

          <div className="fila" style={{ width: "100%", margin: 0 }}>
            <select value={productoId} onChange={(e) => setProductoId(e.target.value)}>
              <option value="">Producto…</option>
              {productos.map((p) => <option key={p.id} value={p.id}>{p.sku} · {p.nombre}</option>)}
            </select>
            <input className="cantidad" type="number" min={1} value={cantidad} onChange={(e) => setCantidad(e.target.value)} aria-label="Cantidad" />
            <input placeholder="Costo unitario" inputMode="decimal" value={costo} onChange={(e) => setCosto(e.target.value)} />
            <button type="button" onClick={agregarLinea}>Agregar línea</button>
          </div>

          {lineas.length > 0 && (
            <table>
              <tbody>
                {lineas.map((l) => (
                  <tr key={l.producto_id}>
                    <td>{nombreProd(l.producto_id)}</td>
                    <td>{l.cantidad} × {dinero(l.costo)}</td>
                    <td>{dinero(l.cantidad * Number(l.costo))}</td>
                    <td><button type="button" onClick={() => setLineas(lineas.filter((x) => x !== l))}>Quitar</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="total" style={{ width: "100%" }}>Total: {dinero(total)}</p>
          <button className="primario" disabled={!proveedorId || lineas.length === 0 || enviando} onClick={registrar}>
            {enviando ? "Registrando…" : "Registrar compra"}
          </button>
        </section>
      ) : (
        <p className="vacio">Solo el dueño registra compras.</p>
      )}
    </>
  );
}
