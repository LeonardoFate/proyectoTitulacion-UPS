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

import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.enums import EstadoVenta, TipoMovimiento, Ubicacion
from app.errores import ErrorNegocio
from app.models import Cliente, DetalleVenta, MovimientoStock, Producto, Usuario, Venta
from app.ventas.schemas import DetalleVentaOut, LineaVenta, VentaOut

MAX_UNIDADES_POR_PRODUCTO = 10_000


def _huella(cliente_id: int | None, cantidades: dict[int, int]) -> str:
    """Resumen estable del contenido: no depende del orden ni de cómo se partieron las líneas."""
    canon = json.dumps([cliente_id, sorted(cantidades.items())], separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def _venta_con_clave(db: Session, usuario: Usuario, clave: str) -> Venta | None:
    return db.scalar(
        select(Venta)
        .where(Venta.usuario_id == usuario.id, Venta.clave_idempotencia == clave)
        .execution_options(populate_existing=True)
    )


def _repeticion(db: Session, existente: Venta, huella: str) -> VentaOut:
    """La clave ya se usó: si el contenido es el mismo es un reintento (se devuelve la venta
    original); si es distinto, es un error del cliente y no se crea nada."""
    if existente.huella_solicitud != huella:
        raise ErrorNegocio(422, "La clave de idempotencia ya se usó con una venta distinta.")
    return _salida(db, existente)


def crear_venta(
    db: Session,
    usuario: Usuario,
    cliente_id: int | None,
    lineas: list[LineaVenta],
    clave: str | None = None,
) -> tuple[VentaOut, bool]:
    """Crea la venta. Devuelve (venta, repetida): `repetida` es True si la clave de idempotencia
    ya correspondía a una venta idéntica y se devolvió esa en lugar de crear otra."""
    # Un mismo producto repetido en varias líneas se suma en una sola.
    cantidades: dict[int, int] = defaultdict(int)
    for linea in lineas:
        cantidades[linea.producto_id] += linea.cantidad
    for pid, cant in cantidades.items():
        if cant > MAX_UNIDADES_POR_PRODUCTO:
            raise ErrorNegocio(422, f"Demasiadas unidades del producto {pid} en una sola venta.")

    if cliente_id is not None and db.get(Cliente, cliente_id) is None:
        raise ErrorNegocio(404, "Cliente no encontrado.")

    huella = _huella(cliente_id, cantidades)
    if clave:
        previa = _venta_con_clave(db, usuario, clave)
        if previa is not None:
            return _repeticion(db, previa, huella), True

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

    if clave:
        # Dos solicitudes iguales a la vez se turnan en el bloqueo de arriba: la segunda llega aquí
        # con la primera ya confirmada, y debe devolver esa venta (no fallar por falta de stock).
        previa = _venta_con_clave(db, usuario, clave)
        if previa is not None:
            return _repeticion(db, previa, huella), True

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

    venta = Venta(
        cliente_id=cliente_id,
        usuario_id=usuario.id,
        total=Decimal("0"),
        clave_idempotencia=clave,
        huella_solicitud=huella if clave else None,
    )
    db.add(venta)
    try:
        db.flush()
    except IntegrityError:
        # Respaldo de la restricción única: otra solicitud con la misma clave ganó la carrera
        # (por ejemplo, con productos distintos, que no se turnan en el bloqueo).
        db.rollback()
        previa = _venta_con_clave(db, usuario, clave) if clave else None
        if previa is None:
            raise
        return _repeticion(db, previa, huella), True

    total = Decimal("0")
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
        total += precio * cant
    venta.total = total
    db.commit()
    return _salida(db, venta), False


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
        estado=venta.estado,
        anulada_en=venta.anulada_en,
        anulada_por_id=venta.anulada_por_id,
        motivo_anulacion=venta.motivo_anulacion,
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


def anular_venta(db: Session, usuario: Usuario, venta_id: int, motivo: str) -> VentaOut:
    """Anula una venta y devuelve lo vendido al stock disponible.

    - La venta no se borra: queda con estado `anulada`, quién, cuándo y por qué.
    - Cada producto vuelve con un movimiento `anulacion` positivo (el kardex original no se toca).
    - Se bloquea primero la venta (dos anulaciones simultáneas se turnan y la segunda recibe 409)
      y luego los productos en orden de id, igual que al vender (sin deadlocks).
    - Lo devuelto vuelve como `disponible` sin re-inspección. Si la mercadería volvió dañada,
      el dueño la descarta con un ajuste de stock con motivo.
    """
    venta = db.scalar(
        select(Venta).where(Venta.id == venta_id).with_for_update().execution_options(populate_existing=True)
    )
    if venta is None:
        raise ErrorNegocio(404, "Venta no encontrada.")
    if venta.estado == EstadoVenta.ANULADA:
        raise ErrorNegocio(409, "La venta ya está anulada.")

    detalles = db.scalars(
        select(DetalleVenta).where(DetalleVenta.venta_id == venta.id).order_by(DetalleVenta.producto_id)
    ).all()
    # Bloqueo de los productos en orden de id (la venta ya está bloqueada arriba).
    list(
        db.scalars(
            select(Producto)
            .where(Producto.id.in_([d.producto_id for d in detalles]))
            .order_by(Producto.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    for d in detalles:
        db.add(
            MovimientoStock(
                producto_id=d.producto_id,
                usuario_id=usuario.id,
                tipo=TipoMovimiento.ANULACION,
                ubicacion=Ubicacion.DISPONIBLE,
                cantidad=d.cantidad,
                ref_tipo="venta",
                ref_id=venta.id,
                motivo=motivo,
            )
        )
        db.get(Producto, d.producto_id).stock_disponible = Producto.stock_disponible + d.cantidad

    venta.estado = EstadoVenta.ANULADA
    venta.anulada_en = func.now()
    venta.anulada_por_id = usuario.id
    venta.motivo_anulacion = motivo
    db.commit()
    db.refresh(venta)
    return _salida(db, venta)


def _inicio_del_dia(dia: date) -> datetime:
    """00:00 de ese día en la zona horaria del negocio, expresado en UTC (como se guardan las fechas).

    Sin esto, el "día" sería el del servidor o el de la base de datos (UTC): una venta de las 20:00
    en Guayaquil caería en el día siguiente.
    """
    local = datetime.combine(dia, time.min, tzinfo=ZoneInfo(settings.zona_horaria))
    return local.astimezone(timezone.utc)


def listar_ventas(
    db: Session,
    desde: date | None,
    hasta: date | None,
    limite: int,
    desplazamiento: int,
    estado: EstadoVenta | None = None,
) -> list[VentaOut]:
    consulta = select(Venta)
    if estado:
        consulta = consulta.where(Venta.estado == estado)
    if desde:
        consulta = consulta.where(Venta.fecha >= _inicio_del_dia(desde))
    if hasta:
        # `hasta` incluye todo ese día (hasta el inicio del siguiente).
        consulta = consulta.where(Venta.fecha < _inicio_del_dia(hasta + timedelta(days=1)))
    consulta = consulta.order_by(Venta.id.desc()).limit(limite).offset(desplazamiento)
    return [_salida(db, v) for v in db.scalars(consulta)]
