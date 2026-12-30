import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, onSesionExpirada, token, type Usuario } from "./api";

type Ctx = {
  usuario: Usuario | null;
  cargando: boolean;
  entrar: (u: string, p: string) => Promise<void>;
  salir: () => void;
};
const Sesion = createContext<Ctx>(null!);
export const useSesion = () => useContext(Sesion);

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [cargando, setCargando] = useState(!!token.get());

  const salir = useCallback(() => {
    token.olvidar();
    setUsuario(null);
  }, []);

  useEffect(() => {
    onSesionExpirada(() => setUsuario(null));
    if (!token.get()) return;
    api
      .get<Usuario>("/auth/me")
      .then(setUsuario)
      .catch(() => token.olvidar())
      .finally(() => setCargando(false));
  }, []);

  const entrar = async (u: string, p: string) => {
    const r = await api.login(u, p);
    token.set(r.access_token);
    setUsuario(await api.get<Usuario>("/auth/me"));
  };

  return <Sesion.Provider value={{ usuario, cargando, entrar, salir }}>{children}</Sesion.Provider>;
}
