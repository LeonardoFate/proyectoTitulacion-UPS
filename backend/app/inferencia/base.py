"""Contrato del servicio de inferencia.

El YOLO real (Anthony) y el mock (para que Kevin avance sin modelo) cumplen la
misma interfaz, así el resto del sistema no cambia al sustituirlos.
"""

from __future__ import annotations

from typing import Protocol

from app.inspeccion.decision import Deteccion

TAMANO_MAXIMO_IMAGEN = 15 * 1024 * 1024  # 15 MB


class InferenciaError(Exception):
    """El servicio no respondió, expiró o falló. Equivale a estado 'caido'."""


class ImagenInvalidaError(Exception):
    """La imagen está vacía, es demasiado grande o no tiene un formato soportado."""


class ServicioInferencia(Protocol):
    version: str  # se guarda en cada inspección, para saber qué modelo decidió

    def predecir(self, imagen: bytes) -> list[Deteccion]:
        """Devuelve las detecciones. Lanza InferenciaError si el servicio falla."""
        ...


def validar_imagen(imagen: bytes) -> None:
    """Validación mínima por tamaño y firma de archivo (JPEG, PNG, WebP, HEIC)."""
    if not imagen:
        raise ImagenInvalidaError("La imagen está vacía.")
    if len(imagen) > TAMANO_MAXIMO_IMAGEN:
        raise ImagenInvalidaError("La imagen supera el tamaño máximo permitido.")
    es_jpeg = imagen.startswith(b"\xff\xd8\xff")
    es_png = imagen.startswith(b"\x89PNG\r\n\x1a\n")
    es_webp = imagen[:4] == b"RIFF" and imagen[8:12] == b"WEBP"
    es_heic = imagen[4:8] == b"ftyp"
    if not (es_jpeg or es_png or es_webp or es_heic):
        raise ImagenInvalidaError("Formato de imagen no soportado.")
