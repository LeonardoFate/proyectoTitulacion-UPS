"""Catálogo: categorías, productos, proveedores y clientes, más ajustes de stock."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.enums import TipoMovimiento, Ubicacion
from app.errores import ErrorNegocio
from app.models import (
    Categoria,
    Cliente,
    MovimientoStock,
    Producto,
    Proveedor,
    Usuario,
)

# Importante: la búsqueda usa LIKE con comodines escapados para que un `%` o `_`
# escrito por el usuario se trate como texto y no como patrón.


def _patron(q: str) -> str:
    escapado = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


def _guardar(db: Session, mensaje_duplicado: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ErrorNegocio(409, mensaje_duplicado) from None


# --- Categorías ----------------------------------------------------------------


def crear_categoria(db: Session, nombre: str) -> Categoria:
    c = Categoria(nombre=nombre.strip())
    db.add(c)
    _guardar(db, "Ya existe una categoría con ese nombre.")
    return c


def listar_categorias(db: Session) -> list[Categoria]:
    return list(db.scalars(select(Categoria).order_by(Categoria.nombre)))


# --- Productos -----------------------------------------------------------------


def _validar_categoria(db: Session, categoria_id: int | None) -> None:
    if categoria_id is not None and db.get(Categoria, categoria_id) is None:
        raise ErrorNegocio(404, "Categoría no encontrada.")


def crear_producto(db: Session, datos: dict) -> Producto:
    _validar_categoria(db, datos.get("categoria_id"))
    p = Producto(**datos)
    db.add(p)
    _guardar(db, "Ya existe un producto con ese SKU.")
    return p


def obtener_producto(db: Session, producto_id: int) -> Producto:
    p = db.get(Producto, producto_id)
    if p is None:
        raise ErrorNegocio(404, "Producto no encontrado.")
    return p


def actualizar_producto(db: Session, producto_id: int, cambios: dict) -> Producto:
    p = obtener_producto(db, producto_id)
    if "categoria_id" in cambios:
        _validar_categoria(db, cambios["categoria_id"])
    for campo, valor in cambios.items():
        # Un null explícito solo tiene sentido para quitar la categoría o el tipo;
        # los demás campos no admiten null.
        if valor is None and campo not in ("categoria_id", "tipo"):
            raise ErrorNegocio(422, f"El campo '{campo}' no puede ser null.")
        setattr(p, campo, valor)
    db.commit()
    return p


def stock_cuarentena(db: Session, producto_ids: list[int]) -> dict[int, int]:
    """Stock en cuarentena por producto, calculado desde el kardex."""
    if not producto_ids:
        return {}
    filas = db.execute(
        select(MovimientoStock.producto_id, func.coalesce(func.sum(MovimientoStock.cantidad), 0))
        .where(
            MovimientoStock.producto_id.in_(producto_ids),
            MovimientoStock.ubicacion == Ubicacion.CUARENTENA,
        )
        .group_by(MovimientoStock.producto_id)
    ).all()
    return {pid: int(total) for pid, total in filas}


def listar_productos(
    db: Session,
    *,
    q: str | None,
    activo: bool | None,
    stock_bajo: bool,
    limite: int,
    desplazamiento: int,
) -> list[Producto]:
    consulta = select(Producto)
    if q:
        consulta = consulta.where(
            or_(Producto.sku.ilike(_patron(q), escape="\\"), Producto.nombre.ilike(_patron(q), escape="\\"))
        )
    if activo is not None:
        consulta = consulta.where(Producto.activo == activo)
    if stock_bajo:
        consulta = consulta.where(
            Producto.activo.is_(True), Producto.stock_disponible <= Producto.stock_minimo
        )
    consulta = consulta.order_by(Producto.nombre).limit(limite).offset(desplazamiento)
    return list(db.scalars(consulta))


def ajustar_stock(
    db: Session, usuario: Usuario, producto_id: int, cantidad: int, motivo: str
) -> Producto:
    """Ajuste manual del stock disponible (carga inicial, merma, corrección).

    Queda en el kardex con su motivo y el usuario; el stock nunca queda negativo.
    """
    if cantidad == 0:
        raise ErrorNegocio(422, "La cantidad del ajuste no puede ser 0.")
    p = db.scalar(
        select(Producto)
        .where(Producto.id == producto_id)
        .with_for_update()
        .execution_options(populate_existing=True)  # releer el stock del registro bloqueado
    )
    if p is None:
        raise ErrorNegocio(404, "Producto no encontrado.")
    if p.stock_disponible + cantidad < 0:
        raise ErrorNegocio(
            409, f"El ajuste dejaría el stock en negativo (disponible: {p.stock_disponible})."
        )
    db.add(
        MovimientoStock(
            producto_id=p.id,
            usuario_id=usuario.id,
            tipo=TipoMovimiento.AJUSTE,
            ubicacion=Ubicacion.DISPONIBLE,
            cantidad=cantidad,
            ref_tipo="ajuste",
            motivo=motivo,
        )
    )
    p.stock_disponible = Producto.stock_disponible + cantidad
    db.commit()
    db.refresh(p)
    return p


def kardex(db: Session, producto_id: int, limite: int, desplazamiento: int) -> list[MovimientoStock]:
    obtener_producto(db, producto_id)
    return list(
        db.scalars(
            select(MovimientoStock)
            .where(MovimientoStock.producto_id == producto_id)
            .order_by(MovimientoStock.id.desc())
            .limit(limite)
            .offset(desplazamiento)
        )
    )


# --- Proveedores ---------------------------------------------------------------


def crear_proveedor(db: Session, datos: dict) -> Proveedor:
    p = Proveedor(**datos)
    db.add(p)
    db.commit()
    return p


def listar_proveedores(db: Session, q: str | None, limite: int, desplazamiento: int) -> list[Proveedor]:
    consulta = select(Proveedor)
    if q:
        consulta = consulta.where(Proveedor.nombre.ilike(_patron(q), escape="\\"))
    return list(db.scalars(consulta.order_by(Proveedor.nombre).limit(limite).offset(desplazamiento)))


def actualizar_proveedor(db: Session, proveedor_id: int, cambios: dict) -> Proveedor:
    p = db.get(Proveedor, proveedor_id)
    if p is None:
        raise ErrorNegocio(404, "Proveedor no encontrado.")
    for campo, valor in cambios.items():
        if valor is None and campo == "nombre":
            raise ErrorNegocio(422, "El nombre no puede ser null.")
        setattr(p, campo, valor)
    db.commit()
    return p


# --- Clientes ------------------------------------------------------------------


def crear_cliente(db: Session, datos: dict) -> Cliente:
    c = Cliente(**datos)
    db.add(c)
    _guardar(db, "Ya existe un cliente con esa identificación.")
    return c


def obtener_cliente(db: Session, cliente_id: int) -> Cliente:
    c = db.get(Cliente, cliente_id)
    if c is None:
        raise ErrorNegocio(404, "Cliente no encontrado.")
    return c


def listar_clientes(db: Session, q: str | None, limite: int, desplazamiento: int) -> list[Cliente]:
    consulta = select(Cliente)
    if q:
        consulta = consulta.where(
            or_(
                Cliente.nombre.ilike(_patron(q), escape="\\"),
                Cliente.identificacion.ilike(_patron(q), escape="\\"),
            )
        )
    return list(db.scalars(consulta.order_by(Cliente.nombre).limit(limite).offset(desplazamiento)))


def actualizar_cliente(db: Session, cliente_id: int, cambios: dict) -> Cliente:
    c = obtener_cliente(db, cliente_id)
    for campo, valor in cambios.items():
        if valor is None and campo == "nombre":
            raise ErrorNegocio(422, "El nombre no puede ser null.")
        setattr(c, campo, valor)
    _guardar(db, "Ya existe un cliente con esa identificación.")
    return c
