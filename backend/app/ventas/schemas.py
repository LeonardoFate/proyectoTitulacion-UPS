from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class LineaVenta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    producto_id: int
    cantidad: int = Field(gt=0, le=10_000)
    # El precio NO se envía: lo fija el servidor con el precio vigente del producto.
    # Un cliente (o un script) no puede cobrar un precio distinto.


class VentaCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cliente_id: int | None = None  # sin cliente = consumidor final
    items: list[LineaVenta] = Field(min_length=1, max_length=100)


class DetalleVentaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    producto_id: int
    cantidad: int
    precio_unitario: Decimal
    subtotal: Decimal


class VentaOut(BaseModel):
    id: int
    cliente_id: int | None
    usuario_id: int
    fecha: datetime | None
    total: Decimal
    items: list[DetalleVentaOut]

