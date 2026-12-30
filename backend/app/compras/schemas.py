from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Costo: mayor que 0 y con máximo 2 decimales.
Costo = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class LineaCompra(BaseModel):
    model_config = ConfigDict(extra="forbid")

    producto_id: int
    cantidad: int = Field(gt=0, le=100_000)
    costo_unitario: Costo


class CompraCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proveedor_id: int
    items: list[LineaCompra] = Field(min_length=1, max_length=200)


class DetalleCompraOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    producto_id: int
    cantidad: int
    costo_unitario: Decimal
    subtotal: Decimal


class CompraOut(BaseModel):
    id: int
    proveedor_id: int
    usuario_id: int
    fecha: datetime | None
    total: Decimal
    estado: str
    items: list[DetalleCompraOut]
