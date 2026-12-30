import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useSesion } from "./sesion";
import Login from "./paginas/Login";
import Pos from "./paginas/Pos";
import Productos from "./paginas/Productos";
import Recepciones from "./paginas/Recepciones";
import RecepcionDetalle from "./paginas/RecepcionDetalle";
import Ventas from "./paginas/Ventas";

export default function App() {
  const { usuario, cargando, salir } = useSesion();
  if (cargando) return <p className="centro">Cargando…</p>;
  if (!usuario) return <Login />;
  return (
    <>
      <header className="barra">
        <strong>Ferrejeff</strong>
        <nav>
          <NavLink to="/pos">Vender</NavLink>
          <NavLink to="/ventas">Ventas</NavLink>
          <NavLink to="/productos">Productos</NavLink>
          <NavLink to="/recepciones">Recepciones</NavLink>
        </nav>
        <span className="usuario">
          {usuario.nombre} ({usuario.rol === "dueno" ? "dueño" : "asistente"})
          <button onClick={salir}>Salir</button>
        </span>
      </header>
      <main>
        <Routes>
          <Route path="/pos" element={<Pos />} />
          <Route path="/ventas" element={<Ventas />} />
          <Route path="/productos" element={<Productos />} />
          <Route path="/recepciones" element={<Recepciones />} />
          <Route path="/recepciones/:id" element={<RecepcionDetalle />} />
          <Route path="*" element={<Navigate to="/pos" replace />} />
        </Routes>
      </main>
    </>
  );
}
