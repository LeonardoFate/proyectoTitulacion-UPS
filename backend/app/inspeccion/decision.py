"""Regla de decisión de la recepción (anteproyecto, sección 7.2).

Función pura: no accede a BD, red ni reloj. Reglas, en orden de prioridad:

1. Si el producto no requiere inspección -> APTO (entra directo al stock).
2. Si el servicio falló o la imagen no es válida -> PENDIENTE de inspección
   manual. Nunca ingresa automáticamente sin una inspección válida.
3. Si la salida del modelo es inválida (None, clase desconocida, confianza fuera
   de [0, 1]) -> PENDIENTE. Un modelo que responde basura equivale a no responder.
4. Si hay corrosión o empaque dañado con confianza >= umbral -> ALERTA, y se
   exige aprobación humana antes de ingresar.
5. En cualquier otro caso -> APTO.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

from app.enums import ClaseDefecto, EstadoServicio, Resultado

_CLASES_VALIDAS = {c.value for c in ClaseDefecto}


@dataclass(frozen=True)
class Deteccion:
    """Una detección del modelo. La caja usa coordenadas normalizadas 0-1."""

    clase: str
    confianza: float
    x: float = 0.0
    y: float = 0.0
    ancho: float = 0.0
    alto: float = 0.0


@dataclass(frozen=True)
class Decision:
    resultado: Resultado
    motivo: str
    requiere_aprobacion_humana: bool
    detecciones_sobre_umbral: tuple[Deteccion, ...] = field(default_factory=tuple)


def _deteccion_valida(d: Deteccion) -> bool:
    if d.clase not in _CLASES_VALIDAS:
        return False
    # math.isnan: NaN no es comparable y pasaría un chequeo 0 <= c <= 1 al revés
    if math.isnan(d.confianza):
        return False
    return 0.0 <= d.confianza <= 1.0


def decidir(
    *,
    requiere_inspeccion: bool,
    estado_servicio: EstadoServicio,
    detecciones: Sequence[Deteccion] | None,
    umbral: float,
) -> Decision:
    """Convierte la salida del modelo en una decisión de negocio.

    Una detección con confianza exactamente igual al umbral cuenta como
    detectada (>=): ante la duda se prefiere alertar.
    """
    if math.isnan(umbral) or not 0.0 < umbral <= 1.0:
        raise ValueError(f"umbral debe estar en (0, 1], recibido {umbral!r}")

    if not requiere_inspeccion:
        return Decision(
            Resultado.APTO,
            "El producto no requiere inspección con IA.",
            requiere_aprobacion_humana=False,
        )

    if estado_servicio is not EstadoServicio.OK:
        return Decision(
            Resultado.PENDIENTE,
            f"Servicio de inferencia no disponible ({estado_servicio.value}): "
            "queda pendiente de inspección manual.",
            requiere_aprobacion_humana=True,
        )

    if detecciones is None or not all(_deteccion_valida(d) for d in detecciones):
        return Decision(
            Resultado.PENDIENTE,
            "La salida del modelo no es válida: queda pendiente de inspección manual.",
            requiere_aprobacion_humana=True,
        )

    sobre_umbral = tuple(d for d in detecciones if d.confianza >= umbral)
    if sobre_umbral:
        clases = sorted({d.clase for d in sobre_umbral})
        return Decision(
            Resultado.ALERTA,
            f"Defecto detectado ({', '.join(clases)}): requiere aprobación humana.",
            requiere_aprobacion_humana=True,
            detecciones_sobre_umbral=sobre_umbral,
        )

    return Decision(
        Resultado.APTO,
        "Sin defectos con la confianza requerida.",
        requiere_aprobacion_humana=False,
    )
