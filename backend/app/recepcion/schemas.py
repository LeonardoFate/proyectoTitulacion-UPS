from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.enums import (
    ClaseDefecto,
    DecisionHumana,
    EstadoItem,
    EstadoServicio,
    Resultado,
)


class RecepcionCrear(BaseModel):
    proveedor_id: int
    compra_id: int | None = None


class ItemCrear(BaseModel):
    producto_id: int
    # Se usa como nombre/ID del artículo físico: solo caracteres seguros.
    lote_codigo: str = Field(pattern=r"^[A-Za-z0-9._-]{1,60}$")
    cantidad: int = Field(default=1, gt=0, le=10_000)


class DecisionCrear(BaseModel):
    decision: Literal["aceptar", "rechazar"]
    # Obligatorio: aceptar un artículo con alerta o rechazarlo debe poder justificarse.
    motivo: str = Field(min_length=3, max_length=300)


class _Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DeteccionOut(_Salida):
    clase: ClaseDefecto
    confianza: float
    x: float
    y: float
    ancho: float
    alto: float


class InspeccionOut(_Salida):
    id: int
    imagen_ruta: str | None
    modelo_version: str
    umbral_confianza: float
    estado_servicio: EstadoServicio
    resultado: Resultado
    latencia_ms: int | None
    creada_en: datetime | None
    detecciones: list[DeteccionOut] = []


class DecisionOut(_Salida):
    id: int
    inspeccion_id: int
    usuario_id: int | None
    decision: DecisionHumana
    motivo: str | None
    fecha: datetime | None


class ItemOut(_Salida):
    id: int
    recepcion_id: int
    producto_id: int
    lote_codigo: str
    cantidad: int
    estado: EstadoItem
    requiere_aprobacion_humana: bool


class ItemDetalleOut(ItemOut):
    inspecciones: list[InspeccionOut] = []
    decisiones: list[DecisionOut] = []


class RecepcionOut(_Salida):
    id: int
    compra_id: int | None
    proveedor_id: int
    usuario_id: int
    fecha: datetime | None
    estado: str
    items: list[ItemOut] = []


class ResultadoInspeccionOut(BaseModel):
    item: ItemOut
    inspeccion: InspeccionOut
    motivo: str
    requiere_aprobacion_humana: bool
