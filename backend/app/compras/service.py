"""Compras: pedidos a proveedores.

Una compra NO modifica el stock. El stock entra cuando llega la mercadería y
pasa por la recepción (inspección y kardex), que se puede enlazar con la compra
mediante `compra_id`. Así lo que se pidió y lo que realmente entró al
inventario quedan separados.
"""

from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compras.schemas import CompraOut, DetalleCompraOut, LineaCompra
from app.errores import ErrorNegocio
from app.models import Compra, DetalleCompra, Producto, Proveedor, Usuario


def _salida(db: Session, compra: Compra) -> CompraOut:
    filas = db.scalars(
        select(DetalleCompra).where(DetalleCompra.compra_id == compra.id).order_by(DetalleCompra.id)
    ).all()
    return CompraOut(
        id=compra.id,
        proveedor_id=compra.proveedor_id,
        usuario_id=compra.usuario_id,
        fecha=compra.fecha,
        total=compra.total,
        estado=compra.estado,
        items=[
            DetalleCompraOut(
                producto_id=d.producto_id,
                cantidad=d.cantidad,
                costo_unitario=d.costo_unitario,
                subtotal=d.costo_unitario * d.cantidad,
            )
            for d in filas
        ],
    )


def crear_compra(
    db: Session, usuario: Usuario, proveedor_id: int, lineas: list[LineaCompra]
) -> CompraOut:
    if db.get(Proveedor, proveedor_id) is None:
        raise ErrorNegocio(404, "Proveedor no encontrado.")

    # Un mismo producto repetido se rechaza: con costos distintos no hay forma
    # segura de fusionar las líneas, y es casi seguro un error de digitación.
    vistos: OrderedDict[int, LineaCompra] = OrderedDict()
    for linea in lineas:
        if linea.producto_id in vistos:
            raise ErrorNegocio(422, f"El producto {linea.producto_id} está repetido en la compra.")
        vistos[linea.producto_id] = linea

    productos = {
        p.id: p for p in db.scalars(select(Producto).where(Producto.id.in_(list(vistos))))
    }
    for pid in vistos:
        p = productos.get(pid)
        if p is None:
            raise ErrorNegocio(404, f"Producto {pid} no encontrado.")
        if not p.activo:
            raise ErrorNegocio(409, f"El producto {p.sku} está inactivo.")

    compra = Compra(proveedor_id=proveedor_id, usuario_id=usuario.id, total=Decimal("0"), estado="abierta")
    db.add(compra)
    db.flush()
    total = Decimal("0")
    for pid, linea in vistos.items():
        db.add(
            DetalleCompra(
                compra_id=compra.id,
                producto_id=pid,
                cantidad=linea.cantidad,
                costo_unitario=linea.costo_unitario,
            )
        )
        total += linea.costo_unitario * linea.cantidad
    compra.total = total
    db.commit()
    return _salida(db, compra)


def obtener_compra(db: Session, compra_id: int) -> CompraOut:
    compra = db.get(Compra, compra_id)
    if compra is None:
        raise ErrorNegocio(404, "Compra no encontrada.")
    return _salida(db, compra)


def listar_compras(
    db: Session, proveedor_id: int | None, limite: int, desplazamiento: int
) -> list[CompraOut]:
    consulta = select(Compra)
    if proveedor_id is not None:
        consulta = consulta.where(Compra.proveedor_id == proveedor_id)
    consulta = consulta.order_by(Compra.id.desc()).limit(limite).offset(desplazamiento)
    return [_salida(db, c) for c in db.scalars(consulta)]
