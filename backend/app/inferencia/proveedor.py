"""Dependencia de FastAPI que entrega el servicio de inferencia configurado."""

from __future__ import annotations

from app.config import settings
from app.inferencia.base import ServicioInferencia
from app.inferencia.mock import MockInferencia

_mock = MockInferencia()


def get_servicio_inferencia() -> ServicioInferencia:
    if settings.inferencia == "mock":
        # ATENCIÓN: el mock no detecta nada, así que TODO sale "apto". Es solo
        # para desarrollo; en producción debe sustituirse por el YOLO real.
        return _mock
    raise RuntimeError(f"Servicio de inferencia desconocido: {settings.inferencia!r}")
