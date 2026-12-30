"""Ventas del POS.

Garantías:
- Solo se vende stock `disponible`. Lo que está en cuarentena (pendiente de
  inspección, en alerta o rechazado) no cuenta, porque `stock_disponible` solo
  suma lo vendible.
- El precio lo pone el servidor, con el precio vigente en el momento de la venta,
  y queda guardado en el detalle (cambiar el precio después no altera ventas
  pasadas).
- Los productos se bloquean (`FOR UPDATE`) en orden de id: dos cajas que cobren a
  la vez no pueden vender la misma unidad dos veces, y el orden fijo evita
  bloqueos cruzados (deadlocks) cuando las ventas mezclan los mismos productos.
- Todo ocurre en una transacción: o se guarda la venta completa o nada.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import TipoMovimiento, Ubicacion
from app.errores import ErrorNegocio
from app.models import Cliente, DetalleVenta, MovimientoStock, Producto, Usuario, Venta
from app.ventas.schemas import DetalleVentaOut, LineaVenta, VentaOut

MAX_UNIDADES_POR_PRODUCTO = 10_000


def crear_venta(
    db: Session, usuario: Usuario, cliente_id: int | None, lineas: list[LineaVenta]
) -> VentaOut:
    # Un mismo producto repetido en varias líneas se suma en una sola.
    cantidades: dict[int, int] = defaultdict(int)
    for linea in lineas:
        cantidades[linea.producto_id] += linea.cantidad
    for pid, cant in cantidades.items():
        if cant > MAX_UNIDADES_POR_PRODUCTO:
            raise ErrorNegocio(422, f"Demasiadas unidades del producto {pid} en una sola venta.")

    if cliente_id is not None and db.get(Cliente, cliente_id) is None:
        raise ErrorNegocio(404, "Cliente no encontrado.")

    ids = sorted(cantidades)
    productos = {
        p.id: p
        for p in db.scalars(
            select(Producto)
            .where(Producto.id.in_(ids))
            .order_by(Producto.id)
            .with_for_update()
            .execution_options(populate_existing=True)  # releer stock y precio del registro bloqueado
        )
    }

    for pid in ids:
        p = productos.get(pid)
        if p is None:
            raise ErrorNegocio(404, f"Producto {pid} no encontrado.")
        if not p.activo:
            raise ErrorNegocio(409, f"El producto {p.sku} está inactivo.")
        if p.precio_venta <= 0:
            raise ErrorNegocio(409, f"El producto {p.sku} no tiene precio de venta definido.")
        if p.stock_disponible < cantidades[pid]:
            raise ErrorNegocio(
                409,
                f"Stock insuficiente de {p.sku}: disponible {p.stock_disponible}, pedido {cantidades[pid]}.",
            )

    venta = Venta(cliente_id=cliente_id, usuario_id=usuario.id, total=Decimal("0"))
    db.add(venta)
    db.flush()

    total = Decimal("0")
    detalles: list[DetalleVentaOut] = []
    for pid in ids:
        p, cant = productos[pid], cantidades[pid]
        precio = p.precio_venta
        db.add(DetalleVenta(venta_id=venta.id, producto_id=pid, cantidad=cant, precio_unitario=precio))
        db.add(
            MovimientoStock(
                producto_id=pid,
                usuario_id=usuario.id,
                tipo=TipoMovimiento.VENTA,
                ubicacion=Ubicacion.DISPONIBLE,
                cantidad=-cant,
                ref_tipo="venta",
                ref_id=venta.id,
            )
        )
        p.stock_disponible = Producto.stock_disponible - cant
        subtotal = precio * cant
        total += subtotal
        detalles.append(
            DetalleVentaOut(producto_id=pid, cantidad=cant, precio_unitario=precio, subtotal=subtotal)
        )
    venta.total = total
    db.commit()
    return VentaOut(
        id=venta.id,
        cliente_id=venta.cliente_id,
        usuario_id=venta.usuario_id,
        fecha=venta.fecha,
        total=total,
        items=detalles,
    )


def _salida(db: Session, venta: Venta) -> VentaOut:
    filas = db.scalars(
        select(DetalleVenta).where(DetalleVenta.venta_id == venta.id).order_by(DetalleVenta.producto_id)
    ).all()
    return VentaOut(
        id=venta.id,
        cliente_id=venta.cliente_id,
        usuario_id=venta.usuario_id,
        fecha=venta.fecha,
        total=venta.total,
        items=[
            DetalleVentaOut(
                producto_id=d.producto_id,
                cantidad=d.cantidad,
                precio_unitario=d.precio_unitario,
                subtotal=d.precio_unitario * d.cantidad,
            )
            for d in filas
        ],
    )


def obtener_venta(db: Session, venta_id: int) -> VentaOut:
    venta = db.get(Venta, venta_id)
    if venta is None:
        raise ErrorNegocio(404, "Venta no encontrada.")
    return _salida(db, venta)


def listar_ventas(
    db: Session, desde: date | None, hasta: date | None, limite: int, desplazamiento: int
) -> list[VentaOut]:
    consulta = select(Venta)
    if desde:
        consulta = consulta.where(Venta.fecha >= datetime.combine(desde, time.min))
    if hasta:
        # `hasta` incluye todo ese día.
        consulta = consulta.where(Venta.fecha < datetime.combine(hasta + timedelta(days=1), time.min))
    consulta = consulta.order_by(Venta.id.desc()).limit(limite).offset(desplazamiento)
    return [_salida(db, v) for v in db.scalars(consulta)]
