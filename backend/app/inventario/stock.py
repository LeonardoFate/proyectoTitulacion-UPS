"""Kardex de recepción: dónde está físicamente cada ítem según su estado.

El estado del ítem determina su ubicación:

- pendiente                       -> todavía sin ubicación (no ha entrado)
- apto, aceptado                  -> disponible (se puede vender)
- en_alerta, pendiente_manual,
  rechazado                       -> cuarentena (no se puede vender)

Cada cambio de estado que cambia de ubicación escribe movimientos con signo
(sale de una ubicación, entra en otra). Así la suma de movimientos por ubicación
siempre coincide con el estado de los ítems, y `productos.stock_disponible`
(un cache) coincide con la suma de movimientos en `disponible`.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.enums import EstadoItem, TipoMovimiento, Ubicacion
from app.models import MovimientoStock, Producto, RecepcionItem

UBICACION_POR_ESTADO: dict[EstadoItem, Ubicacion | None] = {
    EstadoItem.PENDIENTE: None,
    EstadoItem.APTO: Ubicacion.DISPONIBLE,
    EstadoItem.ACEPTADO: Ubicacion.DISPONIBLE,
    EstadoItem.EN_ALERTA: Ubicacion.CUARENTENA,
    EstadoItem.PENDIENTE_MANUAL: Ubicacion.CUARENTENA,
    EstadoItem.RECHAZADO: Ubicacion.CUARENTENA,
}


def mover_item(
    db: Session,
    item: RecepcionItem,
    producto: Producto,
    nuevo_estado: EstadoItem,
    usuario_id: int | None,
) -> None:
    """Cambia el estado del ítem y registra los movimientos de stock que implique.

    No hace commit: lo hace quien llama, para que el cambio de estado, los
    movimientos y el resto de lo que se guarde sean una sola transacción.
    """
    anterior = UBICACION_POR_ESTADO[item.estado]
    nueva = UBICACION_POR_ESTADO[nuevo_estado]
    item.estado = nuevo_estado
    if anterior == nueva:
        return

    def _movimiento(ubicacion: Ubicacion, cantidad: int) -> None:
        db.add(
            MovimientoStock(
                producto_id=producto.id,
                usuario_id=usuario_id,
                tipo=TipoMovimiento.RECEPCION,
                ubicacion=ubicacion,
                cantidad=cantidad,
                ref_tipo="recepcion_item",
                ref_id=item.id,
            )
        )

    if anterior is not None:
        _movimiento(anterior, -item.cantidad)
    if nueva is not None:
        _movimiento(nueva, item.cantidad)

    delta = 0
    if anterior is Ubicacion.DISPONIBLE:
        delta -= item.cantidad
    if nueva is Ubicacion.DISPONIBLE:
        delta += item.cantidad
    if delta:
        # Expresión SQL (no lectura y escritura en Python): es atómica si dos
        # operadores mueven stock del mismo producto a la vez.
        producto.stock_disponible = Producto.stock_disponible + delta
