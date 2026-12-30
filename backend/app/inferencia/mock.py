"""Servicio de inferencia simulado, para desarrollar sin el modelo entrenado."""

from __future__ import annotations

from app.inferencia.base import InferenciaError
from app.inspeccion.decision import Deteccion


class MockInferencia:
    """Devuelve detecciones fijas, o falla si se le indica.

    >>> MockInferencia([Deteccion("corrosion", 0.9)]).predecir(b"x")
    [Deteccion(clase='corrosion', confianza=0.9, x=0.0, y=0.0, ancho=0.0, alto=0.0)]
    """

    version = "mock-1"

    def __init__(
        self,
        detecciones: list[Deteccion] | None = None,
        *,
        falla: bool = False,
    ) -> None:
        self._detecciones = list(detecciones or [])
        self._falla = falla

    def predecir(self, imagen: bytes) -> list[Deteccion]:
        if self._falla:
            raise InferenciaError("Servicio de inferencia simulado caído.")
        return list(self._detecciones)
