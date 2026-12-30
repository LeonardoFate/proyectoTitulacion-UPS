import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Proveedor } from "../api";
import { useSesion } from "../sesion";

export default function Proveedores() {
  const { usuario } = useSesion();
  const esDueno = usuario?.rol === "dueno";
  const [lista, setLista] = useState<Proveedor[]>([]);
  const [editando, setEditando] = useState<Proveedor | null>(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const cargar = useCallback(() => {
    api.get<Proveedor[]>("/proveedores?limite=200").then(setLista).catch((e) => setError(e.message));
  }, []);

  useEffect(cargar, [cargar]);

  async function guardar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const contacto = String(f.get("contacto") ?? "").trim();
    const datos = { nombre: String(f.get("nombre")).trim(), contacto: contacto || null };
    setError("");
    setMsg("");
    try {
      if (editando) {
        await api.patch(`/proveedores/${editando.id}`, datos);
        setMsg("Proveedor actualizado.");
      } else {
        await api.post("/proveedores", datos);
        setMsg("Proveedor creado.");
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
      <h2>Proveedores</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="ok" role="status">{msg}</p>}
      <table>
        <thead>
          <tr><th>Nombre</th><th>Contacto</th>{esDueno && <th></th>}</tr>
        </thead>
        <tbody>
          {lista.map((p) => (
            <tr key={p.id}>
              <td>{p.nombre}</td>
              <td>{p.contacto ?? "—"}</td>
              {esDueno && <td><button onClick={() => { setEditando(p); setMsg(""); }}>Editar</button></td>}
            </tr>
          ))}
        </tbody>
      </table>
      {lista.length === 0 && <p className="vacio">No hay proveedores.</p>}

      {esDueno ? (
        <form className="formulario" onSubmit={guardar} key={editando?.id ?? "nuevo"}>
          <h3>{editando ? `Editar: ${editando.nombre}` : "Nuevo proveedor"}</h3>
          <input name="nombre" placeholder="Nombre" defaultValue={editando?.nombre ?? ""} required />
          <input name="contacto" placeholder="Contacto (opcional)" defaultValue={editando?.contacto ?? ""} />
          <button className="primario">{editando ? "Guardar cambios" : "Crear"}</button>
          {editando && <button type="button" onClick={() => setEditando(null)}>Cancelar</button>}
        </form>
      ) : (
        <p className="vacio">Solo el dueño puede crear o editar proveedores.</p>
      )}
    </>
  );
}
