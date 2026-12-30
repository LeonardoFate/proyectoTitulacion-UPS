"""Hash de contraseñas (Argon2) y tokens JWT."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import settings

ALGORITMO = "HS256"

_hasher = PasswordHash.recommended()  # Argon2id
# Hash de relleno: se verifica contra él cuando el usuario no existe, para que
# el tiempo de respuesta no revele qué usuarios están registrados.
_HASH_RELLENO = _hasher.hash("relleno-para-igualar-tiempos")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    return _hasher.verify(password, password_hash or _HASH_RELLENO) and password_hash is not None


def crear_token(usuario_id: int, rol: str) -> str:
    ahora = datetime.now(timezone.utc)
    claims = {
        "sub": str(usuario_id),
        "rol": rol,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=settings.token_minutos),
    }
    return jwt.encode(claims, settings.secret_key, algorithm=ALGORITMO)


def decodificar_token(token: str) -> dict:
    """Lanza jwt.InvalidTokenError si el token es inválido, está alterado o expiró."""
    return jwt.decode(
        token,
        settings.secret_key,
        algorithms=[ALGORITMO],  # fijar el algoritmo evita ataques con alg=none
        options={"require": ["exp", "sub"]},
    )
