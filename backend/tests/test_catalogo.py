import pytest

from app.inferencia.mock import MockInferencia
from app.inferencia.proveedor import get_servicio_inferencia
from app.inspeccion.decision import Deteccion
from app.main import app
from tests.ayudas import assert_stock_cuadra, ha, hd, nuevo_producto, nuevo_proveedor  # noqa: F401

# --- Categorías ----------------------------------------------------------------


def test_categorias_crear_listar_y_duplicada(client, hd, ha):
    assert client.post("/categorias", json={"nombre": "Pinturas"}, headers=hd).status_code == 201
    assert client.post("/categorias", json={"nombre": "Pinturas"}, headers=hd).status_code == 409
    nombres = [c["nombre"] for c in client.get("/categorias", headers=ha).json()]
    assert "Pinturas" in nombres


def test_asistente_no_puede_crear_categorias(client, ha):
    assert client.post("/categorias", json={"nombre": "X1"}, headers=ha).status_code == 403


# --- Productos -----------------------------------------------------------------


def test_crear_producto_y_leerlo(client, hd, ha):
    p = nuevo_producto(client, hd, sku="GRF-9", precio="12.50", requiere_inspeccion=True, tipo="paso")
    assert p["precio_venta"] == "12.50" and p["stock_disponible"] == 0 and p["activo"] is True
    assert p["requiere_inspeccion"] is True
    # el asistente puede consultar
    assert client.get(f"/productos/{p['id']}", headers=ha).json()["sku"] == "GRF-9"


def test_sku_duplicado_da_409(client, hd):
    nuevo_producto(client, hd, sku="DUP-1")
    r = client.post("/productos", json={"sku": "DUP-1", "nombre": "Otro"}, headers=hd)
    assert r.status_code == 409


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"sku": "con espacio", "nombre": "Prod"},
        {"sku": "../x", "nombre": "Prod"},
        {"sku": "OK-1", "nombre": "P"},  # nombre muy corto
        {"sku": "OK-1", "nombre": "Prod", "precio_venta": "-1"},
        {"sku": "OK-1", "nombre": "Prod", "precio_venta": "1.234"},  # 3 decimales
        {"sku": "OK-1", "nombre": "Prod", "tipo": "otro-tipo"},
        {"sku": "OK-1", "nombre": "Prod", "stock_minimo": -1},
        {"sku": "OK-1", "nombre": "Prod", "stock_disponible": 50},  # el stock no se envía
    ],
)
def test_producto_con_datos_invalidos_da_422(client, hd, cuerpo):
    assert client.post("/productos", json=cuerpo, headers=hd).status_code == 422


def test_producto_con_categoria_inexistente_da_404(client, hd):
    r = client.post("/productos", json={"sku": "C-1", "nombre": "Prod", "categoria_id": 9999}, headers=hd)
    assert r.status_code == 404


def test_asistente_no_puede_crear_editar_ni_ajustar(client, hd, ha):
    p = nuevo_producto(client, hd)
    assert client.post("/productos", json={"sku": "A-1", "nombre": "Prod"}, headers=ha).status_code == 403
    assert client.patch(f"/productos/{p['id']}", json={"precio_venta": "1"}, headers=ha).status_code == 403
    r = client.post(f"/productos/{p['id']}/ajuste", json={"cantidad": 5, "motivo": "prueba"}, headers=ha)
    assert r.status_code == 403


def test_actualizar_producto_cambia_solo_lo_enviado(client, hd):
    p = nuevo_producto(client, hd, precio="10.00", requiere_inspeccion=True)
    r = client.patch(f"/productos/{p['id']}", json={"precio_venta": "15.75"}, headers=hd)
    assert r.status_code == 200
    assert r.json()["precio_venta"] == "15.75"
    assert r.json()["nombre"] == p["nombre"] and r.json()["requiere_inspeccion"] is True


def test_no_se_puede_editar_el_stock_a_mano(client, hd):
    p = nuevo_producto(client, hd)
    assert client.patch(f"/productos/{p['id']}", json={"stock_disponible": 99}, headers=hd).status_code == 422


@pytest.mark.parametrize("campo", ["nombre", "precio_venta", "costo", "activo", "requiere_inspeccion"])
def test_campos_obligatorios_no_admiten_null(client, hd, campo):
    p = nuevo_producto(client, hd)
    assert client.patch(f"/productos/{p['id']}", json={campo: None}, headers=hd).status_code == 422


def test_producto_inexistente_da_404(client, hd):
    assert client.get("/productos/9999", headers=hd).status_code == 404
    assert client.patch("/productos/9999", json={"activo": False}, headers=hd).status_code == 404
    assert client.get("/productos/9999/kardex", headers=hd).status_code == 404


# --- Ajuste de stock y kardex --------------------------------------------------


def test_ajuste_carga_stock_y_queda_en_el_kardex_con_motivo_y_usuario(client, db, hd):
    p = nuevo_producto(client, hd)
    r = client.post(
        f"/productos/{p['id']}/ajuste", json={"cantidad": 40, "motivo": "inventario inicial"}, headers=hd
    )
    assert r.json()["stock_disponible"] == 40
    mov = client.get(f"/productos/{p['id']}/kardex", headers=hd).json()
    assert len(mov) == 1
    assert mov[0]["tipo"] == "ajuste" and mov[0]["cantidad"] == 40
    assert mov[0]["motivo"] == "inventario inicial" and mov[0]["usuario_id"] is not None
    assert_stock_cuadra(db, p["id"])


def test_ajuste_negativo_resta_y_no_deja_stock_negativo(client, db, hd):
    p = nuevo_producto(client, hd, stock=10)
    assert client.post(
        f"/productos/{p['id']}/ajuste", json={"cantidad": -4, "motivo": "merma"}, headers=hd
    ).json()["stock_disponible"] == 6
    r = client.post(f"/productos/{p['id']}/ajuste", json={"cantidad": -7, "motivo": "error"}, headers=hd)
    assert r.status_code == 409
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 6
    assert_stock_cuadra(db, p["id"])


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"cantidad": 0, "motivo": "cero"},
        {"cantidad": 5},  # sin motivo
        {"cantidad": 5, "motivo": ""},
        {"cantidad": 5, "motivo": "ab"},
        {"cantidad": 100_001, "motivo": "demasiado"},
    ],
)
def test_ajuste_invalido_da_422(client, hd, cuerpo):
    p = nuevo_producto(client, hd)
    assert client.post(f"/productos/{p['id']}/ajuste", json=cuerpo, headers=hd).status_code == 422


# --- Listado, búsqueda y stock bajo -------------------------------------------


def test_listado_busqueda_y_paginacion(client, hd, ha):
    for i in range(5):
        nuevo_producto(client, hd, sku=f"LL-{i}")
    nuevo_producto(client, hd, sku="OTRO-1")
    assert len(client.get("/productos?q=LL-", headers=ha).json()) == 5
    assert len(client.get("/productos?q=ll-&limite=2", headers=ha).json()) == 2  # sin distinguir mayúsculas
    assert client.get("/productos?limite=0", headers=ha).status_code == 422


def test_los_comodines_de_busqueda_se_tratan_como_texto(client, hd):
    nuevo_producto(client, hd, sku="AB-1")
    assert client.get("/productos?q=%25", headers=hd).json() == []  # "%" literal: no coincide con todo
    assert client.get("/productos?q=_", headers=hd).json() == []


def test_filtro_de_stock_bajo_y_de_activos(client, hd):
    bajo = nuevo_producto(client, hd, sku="BAJO", stock_minimo=5, stock=3)
    nuevo_producto(client, hd, sku="OK", stock_minimo=5, stock=50)
    inactivo = nuevo_producto(client, hd, sku="INACT", stock_minimo=5, stock=0)
    client.patch(f"/productos/{inactivo['id']}", json={"activo": False}, headers=hd)

    skus = [p["sku"] for p in client.get("/productos?stock_bajo=true", headers=hd).json()]
    assert "BAJO" in skus and "OK" not in skus and "INACT" not in skus  # inactivos no cuentan
    assert [p["sku"] for p in client.get("/productos?activo=false", headers=hd).json()] == ["INACT"]
    assert bajo["id"]


# --- Integración con la recepción ----------------------------------------------


def test_el_stock_en_cuarentena_se_ve_en_el_producto(client, db, hd):
    app.dependency_overrides[get_servicio_inferencia] = lambda: MockInferencia(
        [Deteccion("corrosion", 0.9)]
    )
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd, sku="GRF-Q", requiere_inspeccion=True)
    rid = client.post("/recepciones", json={"proveedor_id": prov["id"]}, headers=hd).json()["id"]
    item = client.post(
        f"/recepciones/{rid}/items",
        json={"producto_id": p["id"], "lote_codigo": "Q-1", "cantidad": 6},
        headers=hd,
    ).json()
    client.post(
        f"/recepciones/{rid}/items/{item['id']}/inspeccion",
        files={"archivo": ("f.jpg", b"\xff\xd8\xff\xe0" + b"\0" * 64, "image/jpeg")},
        headers=hd,
    )
    vista = client.get(f"/productos/{p['id']}", headers=hd).json()
    assert vista["stock_disponible"] == 0 and vista["stock_cuarentena"] == 6


# --- Proveedores ---------------------------------------------------------------


def test_proveedores_dueno_crea_y_edita_asistente_solo_lee(client, hd, ha):
    prov = nuevo_proveedor(client, hd, "Aceros del Sur")
    assert client.post("/proveedores", json={"nombre": "Otro"}, headers=ha).status_code == 403
    assert client.patch(f"/proveedores/{prov['id']}", json={"contacto": "0999"}, headers=hd).json()[
        "contacto"
    ] == "0999"
    assert client.patch(f"/proveedores/{prov['id']}", json={"contacto": "x"}, headers=ha).status_code == 403
    assert client.get("/proveedores?q=aceros", headers=ha).json()[0]["nombre"] == "Aceros del Sur"
    assert client.patch(f"/proveedores/{prov['id']}", json={"nombre": None}, headers=hd).status_code == 422
    assert client.patch("/proveedores/9999", json={"contacto": "x"}, headers=hd).status_code == 404


# --- Clientes ------------------------------------------------------------------


def test_clientes_crear_buscar_y_editar_por_ambos_roles(client, hd, ha):
    r = client.post(
        "/clientes", json={"nombre": "Ana Pérez", "identificacion": "0102030405"}, headers=ha
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.get("/clientes?q=0102", headers=hd).json()[0]["nombre"] == "Ana Pérez"
    assert client.patch(f"/clientes/{cid}", json={"telefono": "0987"}, headers=hd).json()["telefono"] == "0987"
    assert client.get(f"/clientes/{cid}", headers=ha).json()["identificacion"] == "0102030405"


def test_identificacion_de_cliente_unica_e_invalida(client, hd):
    client.post("/clientes", json={"nombre": "Ana", "identificacion": "0102030405"}, headers=hd)
    assert client.post(
        "/clientes", json={"nombre": "Otra", "identificacion": "0102030405"}, headers=hd
    ).status_code == 409
    for malo in ["12", "con espacio", "a" * 21, "../x"]:
        assert client.post(
            "/clientes", json={"nombre": "Zoe", "identificacion": malo}, headers=hd
        ).status_code == 422
    # varios clientes sin identificación sí se permiten
    assert client.post("/clientes", json={"nombre": "Sin Id Uno"}, headers=hd).status_code == 201
    assert client.post("/clientes", json={"nombre": "Sin Id Dos"}, headers=hd).status_code == 201


def test_cambiar_identificacion_a_una_existente_da_409(client, hd):
    client.post("/clientes", json={"nombre": "Ana", "identificacion": "1111111111"}, headers=hd)
    b = client.post("/clientes", json={"nombre": "Beto", "identificacion": "2222222222"}, headers=hd).json()
    assert client.patch(f"/clientes/{b['id']}", json={"identificacion": "1111111111"}, headers=hd).status_code == 409
    assert client.patch(f"/clientes/{b['id']}", json={"nombre": None}, headers=hd).status_code == 422
    assert client.get("/clientes/9999", headers=hd).status_code == 404


# --- Sesión --------------------------------------------------------------------


def test_todo_el_catalogo_exige_sesion(client):
    for metodo, url in [
        ("get", "/categorias"), ("post", "/categorias"),
        ("get", "/productos"), ("post", "/productos"), ("get", "/productos/1"),
        ("patch", "/productos/1"), ("post", "/productos/1/ajuste"), ("get", "/productos/1/kardex"),
        ("get", "/proveedores"), ("post", "/proveedores"), ("patch", "/proveedores/1"),
        ("get", "/clientes"), ("post", "/clientes"), ("get", "/clientes/1"), ("patch", "/clientes/1"),
    ]:
        assert getattr(client, metodo)(url).status_code == 401, (metodo, url)
