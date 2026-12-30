from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import requiere_roles, usuario_actual
from app.compras import service
from app.compras.schemas import CompraCrear, CompraOut
from app.db import get_db
from app.enums import NombreRol
from app.models import Usuario

# Registrar compras compromete dinero y costos: solo el dueño (propuesta).
# Consultarlas es posible para cualquier usuario con sesión.
router = APIRouter(prefix="/compras", tags=["compras"], dependencies=[Depends(usuario_actual)])


@router.post(
    "",
    response_model=CompraOut,
    status_code=201,
    dependencies=[Depends(requiere_roles(NombreRol.DUENO))],
)
def crear_compra(
    datos: CompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    return service.crear_compra(db, usuario, datos.proveedor_id, datos.items)


@router.get("", response_model=list[CompraOut])
def listar_compras(
    proveedor_id: int | None = None,
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return service.listar_compras(db, proveedor_id, limite, desplazamiento)


@router.get("/{compra_id}", response_model=CompraOut)
def obtener_compra(compra_id: int, db: Session = Depends(get_db)):
    return service.obtener_compra(db, compra_id)
