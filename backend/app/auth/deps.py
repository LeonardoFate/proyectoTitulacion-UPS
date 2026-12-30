from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import decodificar_token
from app.db import get_db
from app.enums import NombreRol
from app.models import Rol, Usuario

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")

_NO_AUTENTICADO = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenciales inválidas o sesión expirada.",
    headers={"WWW-Authenticate": "Bearer"},
)


def usuario_actual(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> Usuario:
    try:
        claims = decodificar_token(token)
        usuario_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise _NO_AUTENTICADO from None

    # Se consulta la BD en cada petición: un usuario desactivado o con otro rol
    # pierde acceso de inmediato, sin esperar a que el token expire.
    usuario = db.get(Usuario, usuario_id)
    if usuario is None or not usuario.activo:
        raise _NO_AUTENTICADO
    return usuario


def requiere_roles(*roles: NombreRol):
    """Dependencia que exige que el usuario tenga uno de los roles dados."""

    def _verificar(
        usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)
    ) -> Usuario:
        rol = db.scalar(select(Rol.nombre).where(Rol.id == usuario.rol_id))
        if rol not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes permiso para esta acción.")
        return usuario

    return _verificar
