from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.enums import TipoMovimiento, Ubicacion

# Dinero: no negativo y con máximo 2 decimales (los montos salen como texto, "12.50").
Dinero = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Tipo = Literal["jardin", "lavamanos", "paso", "otro"]
SKU = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")]


class _Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Categorías ---------------------------------------------------------------


class CategoriaCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=2, max_length=80)


class CategoriaOut(_Salida):
    id: int
    nombre: str


# --- Productos ----------------------------------------------------------------


class ProductoCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: SKU
    nombre: str = Field(min_length=2, max_length=150)
    categoria_id: int | None = None
    tipo: Tipo | None = None
    precio_venta: Dinero = Decimal("0")
    costo: Dinero = Decimal("0")
    # True para lo que cubre el modelo YOLO (grifería y cajas de clavos por su cartón).
    requiere_inspeccion: bool = False
    stock_minimo: int = Field(default=0, ge=0, le=100_000)


class ProductoActualizar(BaseModel):
    """Todos los campos son opcionales: solo se cambia lo que se envía.

    No incluye el stock: el stock solo cambia por movimientos del kardex
    (recepción, venta o ajuste), nunca editándolo a mano.
    """

    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    categoria_id: int | None = None
    tipo: Tipo | None = None
    precio_venta: Dinero | None = None
    costo: Dinero | None = None
    requiere_inspeccion: bool | None = None
    stock_minimo: int | None = Field(default=None, ge=0, le=100_000)
    activo: bool | None = None


class ProductoOut(_Salida):
    id: int
    sku: str
    nombre: str
    categoria_id: int | None
    tipo: str | None
    precio_venta: Decimal
    costo: Decimal
    requiere_inspeccion: bool
    stock_disponible: int
    stock_cuarentena: int = 0
    stock_minimo: int
    activo: bool


class AjusteStock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Con signo: positivo suma (carga inicial, hallazgo), negativo resta (merma, pérdida).
    cantidad: int = Field(ge=-100_000, le=100_000)
    motivo: str = Field(min_length=3, max_length=300)


class MovimientoOut(_Salida):
    id: int
    producto_id: int
    usuario_id: int | None
    tipo: TipoMovimiento
    ubicacion: Ubicacion
    cantidad: int
    ref_tipo: str | None
    ref_id: int | None
    motivo: str | None
    fecha: datetime | None


# --- Proveedores y clientes ---------------------------------------------------


class ProveedorCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=2, max_length=150)
    contacto: str | None = Field(default=None, max_length=150)


class ProveedorActualizar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    contacto: str | None = Field(default=None, max_length=150)


class ProveedorOut(_Salida):
    id: int
    nombre: str
    contacto: str | None


Identificacion = Annotated[str, Field(pattern=r"^[0-9A-Za-z-]{5,20}$")]


class ClienteCrear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=2, max_length=150)
    identificacion: Identificacion | None = None  # cédula o RUC
    telefono: str | None = Field(default=None, max_length=30)


class ClienteActualizar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    identificacion: Identificacion | None = None
    telefono: str | None = Field(default=None, max_length=30)


class ClienteOut(_Salida):
    id: int
    nombre: str
    identificacion: str | None
    telefono: str | None
