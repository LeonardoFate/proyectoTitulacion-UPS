import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Cliente } from "../api";

// La cédula o el RUC es un dato personal: solo se muestra a quien tiene sesión y no se guarda en el navegador.
export default function Clientes() {
  const [q, setQ] = useState("");
  const [lista, setLista] = useState<Cliente[]>([]);
  const [editando, setEditando] = useState<Cliente | null>(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const cargar = useCallback(() => {
    api
      .get<Cliente[]>(`/clientes?limite=100&q=${encodeURIComponent(q)}`)
      .then(setLista)
      .catch((e) => setError(e.message));
  }, [q]);

  useEffect(() => {
    const t = setTimeout(cargar, 250);
    return () => clearTimeout(t);
  }, [cargar]);

  async function guardar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const identificacion = String(f.get("identificacion") ?? "").trim();
    const telefono = String(f.get("telefono") ?? "").trim();
    setError("");
    setMsg("");
    try {
      const datos = {
        nombre: String(f.get("nombre")).trim(),
        identificacion: identificacion || null,
        telefono: telefono || null,
      };
      if (editando) {
        await api.patch(`/clientes/${editando.id}`, datos);
        setMsg("Cliente actualizado.");
      } else {
        await api.post("/clientes", datos);
        setMsg("Cliente creado.");
      }
      setEditando(null);
      form.reset();
      cargar();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <h2>Clientes</h2>
      <input type="search" placeholder="Buscar por nombre o identificación…" value={q} onChange={(e) => setQ(e.target.value)} />
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="ok" role="status">{msg}</p>}
      <table>
        <thead>
          <tr><th>Nombre</th><th>Identificación</th><th>Teléfono</th><th></th></tr>
        </thead>
        <tbody>
          {lista.map((c) => (
            <tr key={c.id}>
              <td>{c.nombre}</td>
              <td>{c.identificacion ?? "—"}</td>
              <td>{c.telefono ?? "—"}</td>
              <td><button onClick={() => { setEditando(c); setMsg(""); }}>Editar</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {lista.length === 0 && <p className="vacio">No hay clientes.</p>}

      {/* key: al cambiar de cliente el formulario se reinicia con sus datos */}
      <form className="formulario" onSubmit={guardar} key={editando?.id ?? "nuevo"}>
        <h3>{editando ? `Editar: ${editando.nombre}` : "Nuevo cliente"}</h3>
        <input name="nombre" placeholder="Nombre" defaultValue={editando?.nombre ?? ""} required />
        <input name="identificacion" placeholder="Cédula o RUC (opcional)" defaultValue={editando?.identificacion ?? ""} />
        <input name="telefono" placeholder="Teléfono (opcional)" defaultValue={editando?.telefono ?? ""} />
        <button className="primario">{editando ? "Guardar cambios" : "Crear"}</button>
        {editando && <button type="button" onClick={() => setEditando(null)}>Cancelar</button>}
      </form>
    </>
  );
}
