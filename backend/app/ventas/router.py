from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import requiere_roles, usuario_actual
from app.db import get_db
from app.enums import EstadoVenta, NombreRol
from app.models import Usuario
from app.ventas import service
from app.ventas.schemas import VentaAnular, VentaCrear, VentaOut

# Dueño y asistente pueden vender.
router = APIRouter(prefix="/ventas", tags=["ventas"], dependencies=[Depends(usuario_actual)])


@router.post("", response_model=VentaOut, status_code=201)
def crear_venta(
    datos: VentaCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    return service.crear_venta(db, usuario, datos.cliente_id, datos.items)


@router.get("", response_model=list[VentaOut])
def listar_ventas(
    desde: date | None = None,
    hasta: date | None = None,
    estado: EstadoVenta | None = None,
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return service.listar_ventas(db, desde, hasta, limite, desplazamiento, estado)


@router.get("/{venta_id}", response_model=VentaOut)
def obtener_venta(venta_id: int, db: Session = Depends(get_db)):
    return service.obtener_venta(db, venta_id)


@router.post(
    "/{venta_id}/anular",
    response_model=VentaOut,
    dependencies=[Depends(requiere_roles(NombreRol.DUENO))],  # solo el dueño anula
)
def anular_venta(
    venta_id: int,
    datos: VentaAnular,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    return service.anular_venta(db, usuario, venta_id, datos.motivo)
