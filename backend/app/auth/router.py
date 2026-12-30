from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import usuario_actual
from app.auth.security import crear_token, verify_password
from app.db import get_db
from app.models import Rol, Usuario

router = APIRouter(prefix="/auth", tags=["auth"])


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioOut(BaseModel):
    id: int
    nombre: str
    usuario: str
    rol: str


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == form.username))
    # Un solo mensaje para usuario inexistente, contraseña errónea o cuenta inactiva.
    password_ok = verify_password(form.password, usuario.password_hash if usuario else None)
    if usuario is None or not password_ok or not usuario.activo:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Usuario o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    rol = db.scalar(select(Rol.nombre).where(Rol.id == usuario.rol_id))
    return TokenOut(access_token=crear_token(usuario.id, rol.value))


@router.get("/me", response_model=UsuarioOut)
def me(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    rol = db.scalar(select(Rol.nombre).where(Rol.id == usuario.rol_id))
    return UsuarioOut(id=usuario.id, nombre=usuario.nombre, usuario=usuario.usuario, rol=rol.value)
