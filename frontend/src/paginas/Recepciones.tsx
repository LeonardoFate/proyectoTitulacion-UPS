import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Proveedor, type Recepcion } from "../api";
import { useSesion } from "../sesion";
import { fecha } from "../util";

export default function Recepciones() {
  const { usuario } = useSesion();
  const nav = useNavigate();
  const [lista, setLista] = useState<Recepcion[]>([]);
  const [proveedores, setProveedores] = useState<Proveedor[]>([]);
  const [proveedorId, setProveedorId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Recepcion[]>("/recepciones?limite=50").then(setLista).catch((e) => setError(e.message));
    api.get<Proveedor[]>("/proveedores?limite=200").then(setProveedores).catch(() => {});
  }, []);

  async function crear(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const r = await api.post<Recepcion>("/recepciones", { proveedor_id: Number(proveedorId) });
      nav(`/recepciones/${r.id}`);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const nombreProv = (id: number) => proveedores.find((p) => p.id === id)?.nombre ?? `#${id}`;

  return (
    <>
      <h2>Recepciones de mercadería</h2>
      <form className="fila" onSubmit={crear}>
        <select value={proveedorId} onChange={(e) => setProveedorId(e.target.value)} required>
          <option value="">Proveedor…</option>
          {proveedores.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
        </select>
        <button className="primario">Nueva recepción</button>
      </form>
      {proveedores.length === 0 && (
        <p className="vacio">
          No hay proveedores.{usuario?.rol === "dueno" ? " Créalos en la API (/proveedores); falta pantalla." : " Pide al dueño que los cree."}
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <table>
        <thead>
          <tr><th>#</th><th>Fecha</th><th>Proveedor</th><th>Estado</th><th>Ítems</th><th></th></tr>
        </thead>
        <tbody>
          {lista.map((r) => (
            <tr key={r.id}>
              <td>{r.id}</td>
              <td>{fecha(r.fecha)}</td>
              <td>{nombreProv(r.proveedor_id)}</td>
              <td>{r.estado}</td>
              <td>{r.items.length}</td>
              <td><Link to={`/recepciones/${r.id}`}>Abrir</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
