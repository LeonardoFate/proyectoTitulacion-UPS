"""Ayudas compartidas por los tests del POS."""

import pytest
from sqlalchemy import select

from app.enums import Ubicacion
from app.models import MovimientoStock, Producto
from tests.conftest import auth


@pytest.fixture()
def hd(token_dueno):
    return auth(token_dueno)


@pytest.fixture()
def ha(token_asistente):
    return auth(token_asistente)


def nuevo_producto(client, h, sku="P-001", precio="10.00", stock=0, **extra):
    """Crea un producto (y le carga stock con un ajuste si se pide). Devuelve su JSON."""
    r = client.post(
        "/productos",
        json={"sku": sku, "nombre": f"Producto {sku}", "precio_venta": precio, **extra},
        headers=h,
    )
    assert r.status_code == 201, r.text
    p = r.json()
    if stock:
        r = client.post(
            f"/productos/{p['id']}/ajuste", json={"cantidad": stock, "motivo": "carga inicial"}, headers=h
        )
        assert r.status_code == 200, r.text
        p = r.json()
    return p


def nuevo_proveedor(client, h, nombre="Proveedor Uno"):
    r = client.post("/proveedores", json={"nombre": nombre}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def vender(client, h, items, cliente_id=None, clave=None):
    cuerpo = {"items": items}
    if cliente_id is not None:
        cuerpo["cliente_id"] = cliente_id
    cabeceras = {**h, **({"Idempotency-Key": clave} if clave else {})}
    return client.post("/ventas", json=cuerpo, headers=cabeceras)


def kardex_disponible(db, producto_id):
    movs = db.scalars(
        select(MovimientoStock).where(
            MovimientoStock.producto_id == producto_id, MovimientoStock.ubicacion == Ubicacion.DISPONIBLE
        )
    ).all()
    return sum(m.cantidad for m in movs)


def assert_stock_cuadra(db, producto_id):
    """El cache de stock coincide con la suma del kardex y nunca es negativo."""
    p = db.get(Producto, producto_id)
    db.refresh(p)
    assert p.stock_disponible == kardex_disponible(db, producto_id)
    assert p.stock_disponible >= 0
