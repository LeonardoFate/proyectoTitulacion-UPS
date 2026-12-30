import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type Item, type ItemDetalle, type Producto, type Recepcion, type ResultadoInspeccion } from "../api";

const ETIQUETA: Record<string, string> = {
  pendiente: "Sin inspeccionar",
  apto: "Apto",
  en_alerta: "En alerta (requiere decisión)",
  pendiente_manual: "Inspección manual pendiente",
  aceptado: "Aceptado",
  rechazado: "Rechazado",
};

function Foto({ inspeccionId }: { inspeccionId: number }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let u = "";
    api.imagen(inspeccionId).then((x) => { u = x; setUrl(x); }).catch(() => {});
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [inspeccionId]);
  return url ? <img className="foto" src={url} alt="Foto de la inspección" /> : null;
}

function FilaItem({ it, recId, producto, alCambiar }: {
  it: Item; recId: number; producto?: Producto; alCambiar: () => void;
}) {
  const [detalle, setDetalle] = useState<ItemDetalle | null>(null);
  const [resultado, setResultado] = useState<ResultadoInspeccion | null>(null);
  const [motivo, setMotivo] = useState("");
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    api.get<ItemDetalle>(`/recepciones/${recId}/items/${it.id}`).then(setDetalle).catch(() => {});
  }, [recId, it.id, it.estado]);

  async function foto(archivo: File | undefined) {
    if (!archivo) return;
    setError("");
    setOcupado(true);
    try {
      setResultado(await api.subir<ResultadoInspeccion>(`/recepciones/${recId}/items/${it.id}/inspeccion`, archivo));
      alCambiar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  async function decidir(decision: "aceptar" | "rechazar") {
    setError("");
    setOcupado(true);
    try {
      await api.post(`/recepciones/${recId}/items/${it.id}/decision`, { decision, motivo: motivo.trim() });
      setMotivo("");
      alCambiar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setOcupado(false);
    }
  }

  const ultima = detalle?.inspecciones.at(-1);
  const enAlerta = it.estado === "en_alerta" || it.estado === "pendiente_manual";
  const puedeFoto = it.estado === "pendiente" || it.estado === "pendiente_manual";

  return (
    <li className="tarjeta">
      <div>
        <strong>{producto?.nombre ?? `Producto ${it.producto_id}`}</strong>
        <small>Lote {it.lote_codigo} · {it.cantidad} u.</small>
      </div>
      <span className={`estado ${it.estado}`}>{ETIQUETA[it.estado] ?? it.estado}</span>

      {ultima && <Foto inspeccionId={ultima.id} />}
      {ultima && ultima.detecciones.length > 0 && (
        <ul>
          {ultima.detecciones.map((d, i) => (
            <li key={i}>{d.clase} ({Math.round(d.confianza * 100)} %)</li>
          ))}
        </ul>
      )}
      {resultado && <p className="nota">{resultado.motivo}</p>}
      {ultima?.estado_servicio !== undefined && ultima.estado_servicio !== "ok" && (
        <p className="error">El servicio de inspección falló ({ultima.estado_servicio}): queda pendiente de revisión manual.</p>
      )}

      {puedeFoto && (
        <label className="subir">
          {ocupado ? "Analizando…" : "Tomar o subir foto"}
          <input type="file" accept="image/jpeg,image/png" capture="environment" disabled={ocupado}
            onChange={(e) => foto(e.target.files?.[0])} />
        </label>
      )}

      {enAlerta && (
        <div className="decision">
          <input placeholder="Motivo (obligatorio)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          <button disabled={ocupado || motivo.trim().length < 3} onClick={() => decidir("aceptar")}>Aceptar</button>
          <button className="peligro" disabled={ocupado || motivo.trim().length < 3} onClick={() => decidir("rechazar")}>Rechazar</button>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </li>
  );
}

export default function RecepcionDetalle() {
  const { id } = useParams();
  const recId = Number(id);
  const [rec, setRec] = useState<Recepcion | null>(null);
  const [productos, setProductos] = useState<Producto[]>([]);
  const [error, setError] = useState("");

  const cargar = useCallback(() => {
    api.get<Recepcion>(`/recepciones/${recId}`).then(setRec).catch((e) => setError(e.message));
  }, [recId]);

  useEffect(() => {
    cargar();
    api.get<Producto[]>("/productos?activo=true&limite=500").then(setProductos).catch(() => {});
  }, [cargar]);

  async function agregar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setError("");
    try {
      await api.post(`/recepciones/${recId}/items`, {
        producto_id: Number(f.get("producto")),
        lote_codigo: String(f.get("lote")).trim(),
        cantidad: Number(f.get("cantidad") || 1),
      });
      form.reset();
      cargar();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function cerrar() {
    setError("");
    try {
      setRec(await api.post<Recepcion>(`/recepciones/${recId}/cerrar`, {}));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  if (!rec) return <p>{error || "Cargando…"}</p>;
  const abierta = rec.estado === "abierta";

  return (
    <>
      <p><Link to="/recepciones">← Recepciones</Link></p>
      <h2>Recepción #{rec.id} <small>({rec.estado})</small></h2>
      {error && <p className="error" role="alert">{error}</p>}

      <ul className="tarjetas">
        {rec.items.map((it) => (
          <FilaItem key={it.id} it={it} recId={rec.id} producto={productos.find((p) => p.id === it.producto_id)} alCambiar={cargar} />
        ))}
        {rec.items.length === 0 && <li className="vacio">Aún no hay ítems.</li>}
      </ul>

      {abierta && (
        <>
          <form className="formulario" onSubmit={agregar}>
            <h3>Agregar ítem</h3>
            <select name="producto" required>
              <option value="">Producto…</option>
              {productos.map((p) => <option key={p.id} value={p.id}>{p.sku} · {p.nombre}</option>)}
            </select>
            <input name="lote" placeholder="Código de lote" pattern="[A-Za-z0-9._\-]{1,60}" required />
            <input name="cantidad" type="number" min={1} defaultValue={1} />
            <button className="primario">Agregar</button>
          </form>
          <button onClick={cerrar}>Cerrar recepción</button>
          <small> Solo se puede cerrar cuando ningún ítem queda sin resolver.</small>
        </>
      )}
    </>
  );
}
