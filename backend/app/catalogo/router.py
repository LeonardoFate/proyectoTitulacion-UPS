from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import requiere_roles, usuario_actual
from app.catalogo import service
from app.catalogo.schemas import (
    AjusteStock,
    CategoriaCrear,
    CategoriaOut,
    ClienteActualizar,
    ClienteCrear,
    ClienteOut,
    MovimientoOut,
    ProductoActualizar,
    ProductoCrear,
    ProductoOut,
    ProveedorActualizar,
    ProveedorCrear,
    ProveedorOut,
)
from app.db import get_db
from app.enums import NombreRol
from app.models import Producto, Usuario

# Permisos (propuesta, el anteproyecto no los detalla):
#  - Todo requiere sesión.
#  - Cambiar el catálogo, los precios, los proveedores y el stock a mano: solo el dueño.
#  - Clientes: dueño y asistente.
solo_dueno = Depends(requiere_roles(NombreRol.DUENO))
sesion = Depends(usuario_actual)

router_categorias = APIRouter(prefix="/categorias", tags=["catalogo"], dependencies=[sesion])
router_productos = APIRouter(prefix="/productos", tags=["catalogo"], dependencies=[sesion])
router_proveedores = APIRouter(prefix="/proveedores", tags=["catalogo"], dependencies=[sesion])
router_clientes = APIRouter(prefix="/clientes", tags=["clientes"], dependencies=[sesion])


def _producto_out(db: Session, productos: list[Producto]) -> list[ProductoOut]:
    cuarentena = service.stock_cuarentena(db, [p.id for p in productos])
    salida = []
    for p in productos:
        o = ProductoOut.model_validate(p)
        o.stock_cuarentena = cuarentena.get(p.id, 0)
        salida.append(o)
    return salida


# --- Categorías ----------------------------------------------------------------


@router_categorias.post("", response_model=CategoriaOut, status_code=201, dependencies=[solo_dueno])
def crear_categoria(datos: CategoriaCrear, db: Session = Depends(get_db)):
    return service.crear_categoria(db, datos.nombre)


@router_categorias.get("", response_model=list[CategoriaOut])
def listar_categorias(db: Session = Depends(get_db)):
    return service.listar_categorias(db)


# --- Productos -----------------------------------------------------------------


@router_productos.post("", response_model=ProductoOut, status_code=201, dependencies=[solo_dueno])
def crear_producto(datos: ProductoCrear, db: Session = Depends(get_db)):
    return _producto_out(db, [service.crear_producto(db, datos.model_dump())])[0]


@router_productos.get("", response_model=list[ProductoOut])
def listar_productos(
    q: str | None = Query(None, max_length=80, description="Busca en SKU y nombre"),
    activo: bool | None = None,
    stock_bajo: bool = Query(False, description="Solo productos con stock <= mínimo"),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    productos = service.listar_productos(
        db, q=q, activo=activo, stock_bajo=stock_bajo, limite=limite, desplazamiento=desplazamiento
    )
    return _producto_out(db, productos)


@router_productos.get("/{producto_id}", response_model=ProductoOut)
def obtener_producto(producto_id: int, db: Session = Depends(get_db)):
    return _producto_out(db, [service.obtener_producto(db, producto_id)])[0]


@router_productos.patch("/{producto_id}", response_model=ProductoOut, dependencies=[solo_dueno])
def actualizar_producto(producto_id: int, datos: ProductoActualizar, db: Session = Depends(get_db)):
    p = service.actualizar_producto(db, producto_id, datos.model_dump(exclude_unset=True))
    return _producto_out(db, [p])[0]


@router_productos.post("/{producto_id}/ajuste", response_model=ProductoOut, dependencies=[solo_dueno])
def ajustar_stock(
    producto_id: int,
    datos: AjusteStock,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    p = service.ajustar_stock(db, usuario, producto_id, datos.cantidad, datos.motivo)
    return _producto_out(db, [p])[0]


@router_productos.get("/{producto_id}/kardex", response_model=list[MovimientoOut])
def kardex(
    producto_id: int,
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return service.kardex(db, producto_id, limite, desplazamiento)


# --- Proveedores ---------------------------------------------------------------


@router_proveedores.post("", response_model=ProveedorOut, status_code=201, dependencies=[solo_dueno])
def crear_proveedor(datos: ProveedorCrear, db: Session = Depends(get_db)):
    return service.crear_proveedor(db, datos.model_dump())


@router_proveedores.get("", response_model=list[ProveedorOut])
def listar_proveedores(
    q: str | None = Query(None, max_length=80),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return service.listar_proveedores(db, q, limite, desplazamiento)


@router_proveedores.patch("/{proveedor_id}", response_model=ProveedorOut, dependencies=[solo_dueno])
def actualizar_proveedor(proveedor_id: int, datos: ProveedorActualizar, db: Session = Depends(get_db)):
    return service.actualizar_proveedor(db, proveedor_id, datos.model_dump(exclude_unset=True))


# --- Clientes ------------------------------------------------------------------


@router_clientes.post("", response_model=ClienteOut, status_code=201)
def crear_cliente(datos: ClienteCrear, db: Session = Depends(get_db)):
    return service.crear_cliente(db, datos.model_dump())


@router_clientes.get("", response_model=list[ClienteOut])
def listar_clientes(
    q: str | None = Query(None, max_length=80, description="Busca en nombre e identificación"),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return service.listar_clientes(db, q, limite, desplazamiento)


@router_clientes.get("/{cliente_id}", response_model=ClienteOut)
def obtener_cliente(cliente_id: int, db: Session = Depends(get_db)):
    return service.obtener_cliente(db, cliente_id)


@router_clientes.patch("/{cliente_id}", response_model=ClienteOut)
def actualizar_cliente(cliente_id: int, datos: ClienteActualizar, db: Session = Depends(get_db)):
    return service.actualizar_cliente(db, cliente_id, datos.model_dump(exclude_unset=True))
