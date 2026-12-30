"""Datos iniciales. Uso:  python -m app.seed

Es idempotente: se puede correr varias veces sin duplicar nada.

Contraseñas: se leen de SEED_PASSWORD_DUENO y SEED_PASSWORD_ASISTENTE. Si no
están definidas se generan al azar y se muestran UNA vez al crearse el usuario.
Nunca hay contraseñas escritas en el código.
"""

from __future__ import annotations

import os
import secrets
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.enums import NombreRol
from app.models import Categoria, Configuracion, Producto, Rol, Usuario

USUARIOS = [
    ("Dueño de Ferrejeff", "dueno", NombreRol.DUENO, "SEED_PASSWORD_DUENO"),
    ("Asistente de local", "asistente", NombreRol.ASISTENTE, "SEED_PASSWORD_ASISTENTE"),
]

# requiere_inspeccion=True: lo que cubre el modelo (grifería y cajas de clavos por su cartón).
# Los SKU, nombres y precios son de ejemplo: reemplazar con el catálogo real de Ferrejeff.
PRODUCTOS = [
    ("GRF-JAR-001", "Llave de jardín (ejemplo)", "Grifería", "jardin", True),
    ("GRF-LAV-001", "Llave de lavamanos (ejemplo)", "Grifería", "lavamanos", True),
    ("GRF-PAS-001", "Llave de paso (ejemplo)", "Grifería", "paso", True),
    ("CLV-CAJ-001", "Caja de clavos (ejemplo)", "Fijaciones", "otro", True),
    ("VAR-001", "Artículo sin inspección (ejemplo)", "Varios", "otro", False),
]


def sembrar(db: Session, *, mostrar=print) -> None:
    for nombre in NombreRol:
        if not db.scalar(select(Rol).where(Rol.nombre == nombre)):
            db.add(Rol(nombre=nombre))
    db.flush()

    if not db.get(Configuracion, "umbral_confianza"):
        db.add(Configuracion(clave="umbral_confianza", valor="0.5"))

    for nombre, usuario, rol, var in USUARIOS:
        if db.scalar(select(Usuario).where(Usuario.usuario == usuario)):
            continue
        password = os.environ.get(var)
        generada = password is None
        if generada:
            password = secrets.token_urlsafe(12)
        rol_id = db.scalar(select(Rol.id).where(Rol.nombre == rol))
        db.add(
            Usuario(
                nombre=nombre,
                usuario=usuario,
                password_hash=hash_password(password),
                rol_id=rol_id,
            )
        )
        if generada:
            mostrar(f"Usuario '{usuario}' creado. Contraseña (se muestra una sola vez): {password}")
        else:
            mostrar(f"Usuario '{usuario}' creado con la contraseña de {var}.")

    categorias: dict[str, int] = {}
    for _, _, cat, _, _ in PRODUCTOS:
        existente = db.scalar(select(Categoria).where(Categoria.nombre == cat))
        if not existente:
            existente = Categoria(nombre=cat)
            db.add(existente)
            db.flush()
        categorias[cat] = existente.id

    for sku, nombre, cat, tipo, inspeccion in PRODUCTOS:
        if not db.scalar(select(Producto).where(Producto.sku == sku)):
            db.add(
                Producto(
                    sku=sku,
                    nombre=nombre,
                    categoria_id=categorias[cat],
                    tipo=tipo,
                    requiere_inspeccion=inspeccion,
                    precio_venta=Decimal("0"),
                    costo=Decimal("0"),
                )
            )
    db.commit()


if __name__ == "__main__":
    from app.db import SessionLocal

    with SessionLocal() as sesion:
        sembrar(sesion)
