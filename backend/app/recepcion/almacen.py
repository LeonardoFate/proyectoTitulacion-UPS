"""Almacén de imágenes de inspección (auditoría y futuro dataset).

El nombre del archivo lo genera el servidor (UUID): el nombre que envía el
cliente se ignora por completo, así no hay recorrido de rutas (`../`) ni
colisiones ni nombres con datos del cliente.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import settings


def _base() -> Path:
    return Path(settings.almacen_imagenes).resolve()


def _extension(imagen: bytes) -> str:
    if imagen.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if imagen.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if imagen[:4] == b"RIFF" and imagen[8:12] == b"WEBP":
        return ".webp"
    return ".heic"  # validar_imagen ya descartó cualquier otro formato


def guardar(recepcion_id: int, item_id: int, imagen: bytes) -> str:
    """Guarda la imagen y devuelve su ruta relativa al almacén."""
    relativa = Path(f"recepcion_{recepcion_id}") / f"item_{item_id}_{uuid.uuid4().hex}{_extension(imagen)}"
    destino = _base() / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(imagen)
    return relativa.as_posix()


def borrar(ruta_relativa: str | None) -> None:
    if not ruta_relativa:
        return
    try:
        resolver(ruta_relativa).unlink(missing_ok=True)
    except ValueError:
        pass


def resolver(ruta_relativa: str) -> Path:
    """Ruta absoluta de una imagen, garantizando que está dentro del almacén."""
    base = _base()
    ruta = (base / ruta_relativa).resolve()
    if not ruta.is_relative_to(base):
        raise ValueError("Ruta fuera del almacén de imágenes.")
    return ruta
