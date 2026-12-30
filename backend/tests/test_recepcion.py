import pytest
from sqlalchemy import select

from app.config import settings
from app.enums import DecisionHumana, EstadoItem, Resultado, Ubicacion
from app.inferencia.mock import MockInferencia
from app.inferencia.proveedor import get_servicio_inferencia
from app.inspeccion.decision import Deteccion as Det
from app.main import app
from app.models import (
    Configuracion,
    Decision,
    Deteccion,
    Inspeccion,
    MovimientoStock,
    Producto,
    Proveedor,
    RecepcionItem,
)
from tests.conftest import auth, login

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
GRIFERIA = "GRF-JAR-001"  # requiere inspección
SIN_INSPECCION = "VAR-001"  # no requiere inspección


# --- Fixtures y ayudas ---------------------------------------------------------


@pytest.fixture()
def almacen_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "almacen_imagenes", str(tmp_path))
    return tmp_path


@pytest.fixture()
def proveedor_id(db):
    p = Proveedor(nombre="Proveedor de prueba")
    db.add(p)
    db.commit()
    return p.id


@pytest.fixture()
def h(token_dueno):
    return auth(token_dueno)


def usar_modelo(detecciones=None, *, falla=False):
    app.dependency_overrides[get_servicio_inferencia] = lambda: MockInferencia(detecciones, falla=falla)


def sku(db, codigo):
    return db.scalar(select(Producto).where(Producto.sku == codigo))


def nueva_recepcion(client, h, proveedor_id):
    r = client.post("/recepciones", json={"proveedor_id": proveedor_id}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def nuevo_item(client, h, rid, producto, lote="L-001", cantidad=5):
    r = client.post(
        f"/recepciones/{rid}/items",
        json={"producto_id": producto.id, "lote_codigo": lote, "cantidad": cantidad},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


def foto(client, h, rid, iid, contenido=JPEG, nombre="foto.jpg"):
    return client.post(
        f"/recepciones/{rid}/items/{iid}/inspeccion",
        files={"archivo": (nombre, contenido, "image/jpeg")},
        headers=h,
    )


def decidir(client, h, rid, iid, decision="aceptar", motivo="revisado a mano"):
    return client.post(
        f"/recepciones/{rid}/items/{iid}/decision",
        json={"decision": decision, "motivo": motivo},
        headers=h,
    )


def kardex(db, producto_id):
    movs = db.scalars(select(MovimientoStock).where(MovimientoStock.producto_id == producto_id)).all()
    disponible = sum(m.cantidad for m in movs if m.ubicacion is Ubicacion.DISPONIBLE)
    cuarentena = sum(m.cantidad for m in movs if m.ubicacion is Ubicacion.CUARENTENA)
    return disponible, cuarentena


def assert_stock_coherente(db, producto):
    """El cache del producto siempre coincide con la suma del kardex en 'disponible'."""
    db.refresh(producto)
    disponible, _ = kardex(db, producto.id)
    assert producto.stock_disponible == disponible
    assert producto.stock_disponible >= 0


# --- Flujo apto ----------------------------------------------------------------


def test_foto_sin_defectos_ingresa_al_stock_disponible(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([])
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=5)
    assert item["estado"] == "pendiente"

    r = foto(client, h, rid, item["id"])
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["item"]["estado"] == "apto"
    assert cuerpo["inspeccion"]["resultado"] == "apto"
    assert cuerpo["requiere_aprobacion_humana"] is False
    assert cuerpo["inspeccion"]["modelo_version"] == "mock-1"

    assert kardex(db, p.id) == (5, 0)
    assert_stock_coherente(db, p)
    # Auditoría: queda registrada la decisión automática con quien hizo la inspección.
    d = db.scalar(select(Decision))
    assert d.decision is DecisionHumana.APTO_AUTO and d.usuario_id is not None


def test_la_imagen_se_guarda_con_nombre_del_servidor_y_se_puede_descargar(
    client, db, h, proveedor_id, almacen_tmp
):
    usar_modelo([])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    r = foto(client, h, rid, item["id"], nombre="../../evil.jpg")  # nombre malicioso
    ruta = r.json()["inspeccion"]["imagen_ruta"]

    assert ".." not in ruta and "evil" not in ruta
    archivos = [f for f in almacen_tmp.rglob("*") if f.is_file()]
    assert len(archivos) == 1 and archivos[0].read_bytes() == JPEG
    assert almacen_tmp in archivos[0].parents  # no escapó de la carpeta del almacén

    img = client.get(f"/inspecciones/{r.json()['inspeccion']['id']}/imagen", headers=h)
    assert img.status_code == 200 and img.content == JPEG


# --- Flujo alerta --------------------------------------------------------------


def test_defecto_deja_el_item_en_cuarentena_hasta_que_un_humano_acepte(
    client, db, h, proveedor_id, almacen_tmp
):
    usar_modelo([Det("corrosion", 0.9, 0.1, 0.1, 0.3, 0.3)])
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=4)

    r = foto(client, h, rid, item["id"])
    cuerpo = r.json()
    assert cuerpo["item"]["estado"] == "en_alerta"
    assert cuerpo["requiere_aprobacion_humana"] is True
    assert cuerpo["inspeccion"]["detecciones"][0]["clase"] == "corrosion"
    assert kardex(db, p.id) == (0, 4)  # NO es vendible todavía
    assert_stock_coherente(db, p)

    r = decidir(client, h, rid, item["id"], "aceptar", "el óxido es superficial")
    assert r.status_code == 200 and r.json()["estado"] == "aceptado"
    assert kardex(db, p.id) == (4, 0)  # salió de cuarentena y entró a disponible
    assert_stock_coherente(db, p)


def test_rechazar_deja_el_stock_en_cuarentena_y_sin_vender(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([Det("empaque_danado", 0.8)])
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=3)
    foto(client, h, rid, item["id"])

    r = decidir(client, h, rid, item["id"], "rechazar", "funda rota")
    assert r.json()["estado"] == "rechazado"
    assert kardex(db, p.id) == (0, 3)
    assert_stock_coherente(db, p)


def test_no_se_puede_decidir_dos_veces_el_mismo_item(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([Det("corrosion", 0.9)])
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=2)
    foto(client, h, rid, item["id"])

    assert decidir(client, h, rid, item["id"], "aceptar").status_code == 200
    assert decidir(client, h, rid, item["id"], "rechazar").status_code == 409
    assert kardex(db, p.id) == (2, 0)  # el segundo intento no movió stock
    assert db.query(Decision).filter(Decision.decision != DecisionHumana.APTO_AUTO).count() == 1


def test_item_en_alerta_no_se_puede_refotografiar_para_saltarse_la_aprobacion(
    client, db, h, proveedor_id, almacen_tmp
):
    usar_modelo([Det("corrosion", 0.9)])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    foto(client, h, rid, item["id"])

    usar_modelo([])  # ahora el "modelo" no ve nada
    assert foto(client, h, rid, item["id"]).status_code == 409
    estado = db.get(RecepcionItem, item["id"]).estado
    assert estado is EstadoItem.EN_ALERTA


def test_la_decision_exige_motivo(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([Det("corrosion", 0.9)])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    foto(client, h, rid, item["id"])
    r = client.post(
        f"/recepciones/{rid}/items/{item['id']}/decision", json={"decision": "aceptar"}, headers=h
    )
    assert r.status_code == 422
    assert decidir(client, h, rid, item["id"], "aceptar", "").status_code == 422
    assert decidir(client, h, rid, item["id"], "borrar", "motivo valido").status_code == 422


def test_decision_registra_el_usuario_que_decidio(client, db, h, proveedor_id, almacen_tmp, passwords):
    usar_modelo([Det("corrosion", 0.9)])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    foto(client, h, rid, item["id"])
    t_asistente = login(client, "asistente", passwords["asistente"]).json()["access_token"]

    r = decidir(client, auth(t_asistente), rid, item["id"], "aceptar", "revisado por el asistente")
    assert r.status_code == 200, r.text
    d = db.scalar(select(Decision).where(Decision.decision == DecisionHumana.ACEPTAR))
    yo = client.get("/auth/me", headers=auth(t_asistente)).json()["id"]
    assert d.usuario_id == yo and d.motivo == "revisado por el asistente"


# --- Servicio caído, imagen inválida, salida basura ----------------------------


def test_servicio_caido_deja_pendiente_y_se_puede_reintentar(client, db, h, proveedor_id, almacen_tmp):
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=6)

    usar_modelo(falla=True)
    r = foto(client, h, rid, item["id"])
    assert r.json()["item"]["estado"] == "pendiente_manual"
    assert r.json()["inspeccion"]["estado_servicio"] == "caido"
    assert kardex(db, p.id) == (0, 6)  # nunca ingresa solo

    usar_modelo([])  # el servicio vuelve
    r = foto(client, h, rid, item["id"])
    assert r.status_code == 200 and r.json()["item"]["estado"] == "apto"
    assert kardex(db, p.id) == (6, 0)  # pasó de cuarentena a disponible sin duplicarse
    assert_stock_coherente(db, p)


def test_imagen_invalida_queda_pendiente_y_no_se_archiva(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([])
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p)

    r = foto(client, h, rid, item["id"], contenido=b"esto no es una imagen")
    assert r.status_code == 200
    assert r.json()["item"]["estado"] == "pendiente_manual"
    assert r.json()["inspeccion"]["estado_servicio"] == "imagen_invalida"
    assert r.json()["inspeccion"]["imagen_ruta"] is None
    assert not [f for f in almacen_tmp.rglob("*") if f.is_file()]


def test_salida_basura_del_modelo_queda_pendiente_y_no_se_guarda_la_basura(
    client, db, h, proveedor_id, almacen_tmp
):
    usar_modelo([Det("rayon", 0.9), Det("corrosion", 0.4)])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    r = foto(client, h, rid, item["id"])
    assert r.json()["item"]["estado"] == "pendiente_manual"
    guardadas = db.scalars(select(Deteccion)).all()
    assert [d.clase.value for d in guardadas] == ["corrosion"]  # la clase inventada no entra


def test_pendiente_manual_se_resuelve_con_decision_humana(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo(falla=True)
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, cantidad=2)
    foto(client, h, rid, item["id"])

    assert decidir(client, h, rid, item["id"], "aceptar", "inspección visual del dueño").status_code == 200
    assert kardex(db, p.id) == (2, 0)
    assert_stock_coherente(db, p)


# --- Productos que no requieren inspección --------------------------------------


def test_producto_sin_inspeccion_entra_directo_y_deja_constancia(client, db, h, proveedor_id, almacen_tmp):
    p = sku(db, SIN_INSPECCION)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p, lote="V-1", cantidad=10)

    assert item["estado"] == "apto"
    assert kardex(db, p.id) == (10, 0)
    assert_stock_coherente(db, p)
    insp = db.scalar(select(Inspeccion))
    assert insp.modelo_version == "sin-inspeccion" and insp.imagen_ruta is None
    assert db.scalar(select(Decision)).decision is DecisionHumana.APTO_AUTO
    # y no admite foto
    assert foto(client, h, rid, item["id"]).status_code == 409


# --- Cierre de la recepción ----------------------------------------------------


def test_no_se_cierra_con_items_sin_resolver_y_despues_si(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([Det("corrosion", 0.9)])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))

    assert client.post(f"/recepciones/{rid}/cerrar", headers=h).status_code == 409  # pendiente
    foto(client, h, rid, item["id"])
    assert client.post(f"/recepciones/{rid}/cerrar", headers=h).status_code == 409  # en alerta
    decidir(client, h, rid, item["id"], "rechazar", "dañado")
    r = client.post(f"/recepciones/{rid}/cerrar", headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "cerrada"

    # cerrada: no admite ítems nuevos
    nuevo = client.post(
        f"/recepciones/{rid}/items",
        json={"producto_id": sku(db, GRIFERIA).id, "lote_codigo": "OTRO"},
        headers=h,
    )
    assert nuevo.status_code == 409


def test_no_se_cierra_una_recepcion_vacia(client, h, proveedor_id):
    rid = nueva_recepcion(client, h, proveedor_id)
    assert client.post(f"/recepciones/{rid}/cerrar", headers=h).status_code == 409


# --- Validaciones y aislamiento ------------------------------------------------


def test_lote_duplicado_en_la_misma_recepcion_da_409(client, db, h, proveedor_id):
    rid = nueva_recepcion(client, h, proveedor_id)
    p = sku(db, GRIFERIA)
    nuevo_item(client, h, rid, p, lote="L-001")
    r = client.post(
        f"/recepciones/{rid}/items", json={"producto_id": p.id, "lote_codigo": "L-001"}, headers=h
    )
    assert r.status_code == 409
    # el mismo código en OTRA recepción sí es válido
    rid2 = nueva_recepcion(client, h, proveedor_id)
    nuevo_item(client, h, rid2, p, lote="L-001")


@pytest.mark.parametrize("lote", ["../etc", "con espacio", "", "a" * 61, "ñandú"])
def test_lote_codigo_invalido_da_422(client, db, h, proveedor_id, lote):
    rid = nueva_recepcion(client, h, proveedor_id)
    r = client.post(
        f"/recepciones/{rid}/items",
        json={"producto_id": sku(db, GRIFERIA).id, "lote_codigo": lote},
        headers=h,
    )
    assert r.status_code == 422


@pytest.mark.parametrize("cantidad", [0, -1, 10_001])
def test_cantidad_invalida_da_422(client, db, h, proveedor_id, cantidad):
    rid = nueva_recepcion(client, h, proveedor_id)
    r = client.post(
        f"/recepciones/{rid}/items",
        json={"producto_id": sku(db, GRIFERIA).id, "lote_codigo": "X", "cantidad": cantidad},
        headers=h,
    )
    assert r.status_code == 422


def test_proveedor_o_producto_inexistente_da_404(client, db, h, proveedor_id):
    assert client.post("/recepciones", json={"proveedor_id": 9999}, headers=h).status_code == 404
    rid = nueva_recepcion(client, h, proveedor_id)
    r = client.post(f"/recepciones/{rid}/items", json={"producto_id": 9999, "lote_codigo": "X"}, headers=h)
    assert r.status_code == 404


def test_item_de_otra_recepcion_da_404(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([])
    r1 = nueva_recepcion(client, h, proveedor_id)
    r2 = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, r1, sku(db, GRIFERIA))
    assert foto(client, h, r2, item["id"]).status_code == 404
    assert decidir(client, h, r2, item["id"]).status_code == 404
    assert client.get(f"/recepciones/{r2}/items/{item['id']}", headers=h).status_code == 404


def test_todos_los_endpoints_exigen_sesion(client, proveedor_id):
    for metodo, url in [
        ("post", "/recepciones"),
        ("get", "/recepciones"),
        ("get", "/recepciones/1"),
        ("post", "/recepciones/1/items"),
        ("get", "/recepciones/1/items/1"),
        ("post", "/recepciones/1/items/1/inspeccion"),
        ("post", "/recepciones/1/items/1/decision"),
        ("post", "/recepciones/1/cerrar"),
        ("get", "/inspecciones/1/imagen"),
    ]:
        assert getattr(client, metodo)(url).status_code == 401, (metodo, url)


def test_no_se_sirven_imagenes_fuera_del_almacen(client, db, h, proveedor_id, almacen_tmp):
    usar_modelo([])
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    insp_id = foto(client, h, rid, item["id"]).json()["inspeccion"]["id"]
    # Alguien manipula la BD para apuntar fuera del almacén.
    db.get(Inspeccion, insp_id).imagen_ruta = "../../../Windows/win.ini"
    db.commit()
    assert client.get(f"/inspecciones/{insp_id}/imagen", headers=h).status_code == 404


# --- Umbral y auditoría --------------------------------------------------------


def test_el_umbral_se_lee_de_la_tabla_configuracion(client, db, h, proveedor_id, almacen_tmp):
    db.get(Configuracion, "umbral_confianza").valor = "0.95"
    db.commit()
    usar_modelo([Det("corrosion", 0.9)])  # 0.9 < 0.95: no cuenta como detección
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, sku(db, GRIFERIA))
    r = foto(client, h, rid, item["id"])
    assert r.json()["item"]["estado"] == "apto"
    assert r.json()["inspeccion"]["umbral_confianza"] == 0.95  # queda registrado el umbral usado


def test_detalle_de_auditoria_muestra_todo_el_historial(client, db, h, proveedor_id, almacen_tmp):
    p = sku(db, GRIFERIA)
    rid = nueva_recepcion(client, h, proveedor_id)
    item = nuevo_item(client, h, rid, p)
    usar_modelo(falla=True)
    foto(client, h, rid, item["id"])
    usar_modelo([Det("empaque_danado", 0.7)])
    # pendiente_manual admite nueva foto; ésta detecta defecto
    foto(client, h, rid, item["id"])
    decidir(client, h, rid, item["id"], "rechazar", "funda rota")

    d = client.get(f"/recepciones/{rid}/items/{item['id']}", headers=h).json()
    assert [i["resultado"] for i in d["inspecciones"]] == ["pendiente", "alerta"]
    assert [x["decision"] for x in d["decisiones"]] == ["rechazar"]
    assert d["estado"] == "rechazado"


def test_la_lista_de_recepciones_funciona_con_paginacion(client, h, proveedor_id):
    for _ in range(3):
        nueva_recepcion(client, h, proveedor_id)
    todas = client.get("/recepciones", headers=h).json()
    assert len(todas) == 3 and todas[0]["id"] > todas[-1]["id"]
    assert len(client.get("/recepciones?limite=2", headers=h).json()) == 2
    assert client.get("/recepciones?limite=0", headers=h).status_code == 422
