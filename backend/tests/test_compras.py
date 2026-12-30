from decimal import Decimal

import pytest

from tests.ayudas import ha, hd, nuevo_producto, nuevo_proveedor  # noqa: F401


def comprar(client, h, proveedor_id, items):
    return client.post("/compras", json={"proveedor_id": proveedor_id, "items": items}, headers=h)


def test_compra_calcula_el_total_y_no_toca_el_stock(client, hd):
    prov = nuevo_proveedor(client, hd)
    a = nuevo_producto(client, hd, sku="A", stock=3)
    b = nuevo_producto(client, hd, sku="B")
    r = comprar(
        client,
        hd,
        prov["id"],
        [
            {"producto_id": a["id"], "cantidad": 10, "costo_unitario": "4.25"},
            {"producto_id": b["id"], "cantidad": 3, "costo_unitario": "0.10"},
        ],
    )
    assert r.status_code == 201, r.text
    c = r.json()
    assert Decimal(c["total"]) == Decimal("42.80") and c["estado"] == "abierta"
    assert {i["subtotal"] for i in c["items"]} == {"42.50", "0.30"}
    # El stock solo entra al recibir la mercadería, no al comprar.
    assert client.get(f"/productos/{a['id']}", headers=hd).json()["stock_disponible"] == 3
    assert client.get(f"/productos/{b['id']}", headers=hd).json()["stock_disponible"] == 0


def test_solo_el_dueno_registra_compras_pero_el_asistente_las_consulta(client, hd, ha):
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd)
    item = [{"producto_id": p["id"], "cantidad": 1, "costo_unitario": "1.00"}]
    assert comprar(client, ha, prov["id"], item).status_code == 403
    cid = comprar(client, hd, prov["id"], item).json()["id"]
    assert client.get(f"/compras/{cid}", headers=ha).status_code == 200
    assert len(client.get("/compras", headers=ha).json()) == 1


def test_compras_con_datos_inexistentes_o_inactivos(client, hd):
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd)
    inactivo = nuevo_producto(client, hd, sku="IN")
    client.patch(f"/productos/{inactivo['id']}", json={"activo": False}, headers=hd)
    ok = {"producto_id": p["id"], "cantidad": 1, "costo_unitario": "1.00"}
    assert comprar(client, hd, 9999, [ok]).status_code == 404
    assert comprar(client, hd, prov["id"], [{**ok, "producto_id": 9999}]).status_code == 404
    assert comprar(client, hd, prov["id"], [{**ok, "producto_id": inactivo["id"]}]).status_code == 409


def test_producto_repetido_en_la_compra_se_rechaza(client, hd):
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd)
    linea = {"producto_id": p["id"], "cantidad": 1, "costo_unitario": "1.00"}
    assert comprar(client, hd, prov["id"], [linea, linea]).status_code == 422


@pytest.mark.parametrize(
    "linea",
    [
        {"cantidad": 0, "costo_unitario": "1.00"},
        {"cantidad": -1, "costo_unitario": "1.00"},
        {"cantidad": 1, "costo_unitario": "0"},
        {"cantidad": 1, "costo_unitario": "-5"},
        {"cantidad": 1, "costo_unitario": "1.005"},
        {"cantidad": 100_001, "costo_unitario": "1.00"},
        {"cantidad": 1},
    ],
)
def test_compras_con_lineas_invalidas_dan_422(client, hd, linea):
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd)
    assert comprar(client, hd, prov["id"], [{"producto_id": p["id"], **linea}]).status_code == 422
    assert comprar(client, hd, prov["id"], []).status_code == 422


def test_listado_filtra_por_proveedor(client, hd):
    p1, p2 = nuevo_proveedor(client, hd, "Uno"), nuevo_proveedor(client, hd, "Dos")
    prod = nuevo_producto(client, hd)
    linea = [{"producto_id": prod["id"], "cantidad": 1, "costo_unitario": "1.00"}]
    comprar(client, hd, p1["id"], linea)
    comprar(client, hd, p1["id"], linea)
    comprar(client, hd, p2["id"], linea)
    assert len(client.get("/compras", headers=hd).json()) == 3
    assert len(client.get(f"/compras?proveedor_id={p1['id']}", headers=hd).json()) == 2
    assert client.get("/compras/9999", headers=hd).status_code == 404


def test_una_recepcion_se_puede_enlazar_con_la_compra(client, hd):
    prov = nuevo_proveedor(client, hd)
    prod = nuevo_producto(client, hd)
    cid = comprar(
        client, hd, prov["id"], [{"producto_id": prod["id"], "cantidad": 5, "costo_unitario": "2.00"}]
    ).json()["id"]
    r = client.post("/recepciones", json={"proveedor_id": prov["id"], "compra_id": cid}, headers=hd)
    assert r.status_code == 201 and r.json()["compra_id"] == cid
    assert client.post(
        "/recepciones", json={"proveedor_id": prov["id"], "compra_id": 9999}, headers=hd
    ).status_code == 404


def test_las_compras_exigen_sesion(client):
    assert client.post("/compras", json={}).status_code == 401
    assert client.get("/compras").status_code == 401
    assert client.get("/compras/1").status_code == 401
