"""Orquesta imagen -> inferencia -> regla de decisión.

Traduce los fallos del servicio en un EstadoServicio, de modo que la regla de
decisión siempre reciba un estado y nunca una excepción.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.enums import EstadoServicio
from app.inferencia.base import (
    ImagenInvalidaError,
    InferenciaError,
    ServicioInferencia,
    validar_imagen,
)
from app.inspeccion.decision import Decision, Deteccion, decidir


@dataclass(frozen=True)
class ResultadoInspeccion:
    decision: Decision
    estado_servicio: EstadoServicio
    detecciones: tuple[Deteccion, ...]  # todas, para auditoría


def inspeccionar(
    *,
    imagen: bytes,
    servicio: ServicioInferencia,
    requiere_inspeccion: bool,
    umbral: float,
) -> ResultadoInspeccion:
    if not requiere_inspeccion:
        d = decidir(
            requiere_inspeccion=False,
            estado_servicio=EstadoServicio.OK,
            detecciones=[],
            umbral=umbral,
        )
        return ResultadoInspeccion(d, EstadoServicio.OK, ())

    estado = EstadoServicio.OK
    detecciones: list[Deteccion] | None = None
    try:
        validar_imagen(imagen)
        detecciones = servicio.predecir(imagen)
    except ImagenInvalidaError:
        estado = EstadoServicio.IMAGEN_INVALIDA
    except InferenciaError:
        estado = EstadoServicio.CAIDO
    except Exception:
        # Cualquier fallo inesperado del modelo se trata como servicio caído:
        # nunca debe terminar en un ingreso automático.
        estado = EstadoServicio.CAIDO

    d = decidir(
        requiere_inspeccion=True,
        estado_servicio=estado,
        detecciones=detecciones,
        umbral=umbral,
    )
    return ResultadoInspeccion(d, estado, tuple(detecciones or ()))
