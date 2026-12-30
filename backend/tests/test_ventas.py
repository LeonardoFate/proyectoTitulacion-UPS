from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.inferencia.mock import MockInferencia
from app.inferencia.proveedor import get_servicio_inferencia
from app.inspeccion.decision import Deteccion
from app.main import app
from app.models import MovimientoStock, Venta
from tests.ayudas import (  # noqa: F401
    assert_stock_cuadra,
    ha,
    hd,
    nuevo_producto,
    nuevo_proveedor,
    vender,
)


def test_venta_calcula_precios_y_total_y_descuenta_stock(client, db, hd):
    a = nuevo_producto(client, hd, sku="A", precio="19.99", stock=10)
    b = nuevo_producto(client, hd, sku="B", precio="0.10", stock=10)

    r = vender(client, hd, [{"producto_id": a["id"], "cantidad": 3}, {"producto_id": b["id"], "cantidad": 3}])
    assert r.status_code == 201, r.text
    v = r.json()
    por = {i["producto_id"]: i for i in v["items"]}
    assert por[a["id"]]["subtotal"] == "59.97"  # 19.99 x 3, exacto (sin errores de coma flotante)
    assert por[b["id"]]["subtotal"] == "0.30"
    assert Decimal(v["total"]) == Decimal("60.27")

    assert client.get(f"/productos/{a['id']}", headers=hd).json()["stock_disponible"] == 7
    assert client.get(f"/productos/{b['id']}", headers=hd).json()["stock_disponible"] == 7
    assert_stock_cuadra(db, a["id"])
    mov = db.scalars(select(MovimientoStock).where(MovimientoStock.ref_tipo == "venta")).all()
    assert sorted(m.cantidad for m in mov) == [-3, -3]


def test_el_precio_lo_pone_el_servidor_y_no_se_acepta_uno_enviado(client, hd):
    p = nuevo_producto(client, hd, precio="10.00", stock=5)
    r = vender(client, hd, [{"producto_id": p["id"], "cantidad": 1, "precio_unitario": "0.01"}])
    assert r.status_code == 422  # el campo "precio_unitario" no existe en la petición
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 5


def test_cambiar_el_precio_despues_no_altera_ventas_pasadas(client, hd):
    p = nuevo_producto(client, hd, precio="10.00", stock=5)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}]).json()
    client.patch(f"/productos/{p['id']}", json={"precio_venta": "99.00"}, headers=hd)
    antigua = client.get(f"/ventas/{v['id']}", headers=hd).json()
    assert antigua["items"][0]["precio_unitario"] == "10.00" and Decimal(antigua["total"]) == Decimal("20.00")
    nueva = vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).json()
    assert nueva["items"][0]["precio_unitario"] == "99.00"


def test_stock_insuficiente_da_409_y_no_cambia_nada(client, db, hd):
    p = nuevo_producto(client, hd, stock=2)
    r = vender(client, hd, [{"producto_id": p["id"], "cantidad": 3}])
    assert r.status_code == 409 and "Stock insuficiente" in r.json()["detail"]
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 2
    assert db.scalars(select(Venta)).all() == []
    assert_stock_cuadra(db, p["id"])


def test_venta_con_varias_lineas_es_todo_o_nada(client, db, hd):
    ok = nuevo_producto(client, hd, sku="OK", stock=10)
    poco = nuevo_producto(client, hd, sku="POCO", stock=1)
    r = vender(client, hd, [{"producto_id": ok["id"], "cantidad": 5}, {"producto_id": poco["id"], "cantidad": 2}])
    assert r.status_code == 409
    # la línea válida tampoco se vendió
    assert client.get(f"/productos/{ok['id']}", headers=hd).json()["stock_disponible"] == 10
    assert db.scalars(select(Venta)).all() == []
    assert db.scalars(select(MovimientoStock).where(MovimientoStock.ref_tipo == "venta")).all() == []


def test_lineas_repetidas_se_suman_antes_de_validar_el_stock(client, hd):
    p = nuevo_producto(client, hd, stock=5)
    r = vender(client, hd, [{"producto_id": p["id"], "cantidad": 3}, {"producto_id": p["id"], "cantidad": 3}])
    assert r.status_code == 409  # 3 + 3 = 6 > 5: no se puede esquivar el control partiendo la línea
    r = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}, {"producto_id": p["id"], "cantidad": 3}])
    assert r.status_code == 201 and r.json()["items"][0]["cantidad"] == 5
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 0


def test_se_puede_vender_todo_el_stock_pero_no_mas(client, db, hd):
    p = nuevo_producto(client, hd, stock=4)
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 4}]).status_code == 201
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).status_code == 409
    assert_stock_cuadra(db, p["id"])


def test_producto_sin_precio_o_inactivo_o_inexistente_no_se_vende(client, hd):
    sin_precio = nuevo_producto(client, hd, sku="SP", precio="0", stock=5)
    inactivo = nuevo_producto(client, hd, sku="IN", precio="5.00", stock=5)
    client.patch(f"/productos/{inactivo['id']}", json={"activo": False}, headers=hd)
    r = vender(client, hd, [{"producto_id": sin_precio["id"], "cantidad": 1}])
    assert r.status_code == 409 and "precio" in r.json()["detail"]
    assert vender(client, hd, [{"producto_id": inactivo["id"], "cantidad": 1}]).status_code == 409
    assert vender(client, hd, [{"producto_id": 9999, "cantidad": 1}]).status_code == 404


def test_lo_que_esta_en_cuarentena_no_se_puede_vender(client, hd):
    app.dependency_overrides[get_servicio_inferencia] = lambda: MockInferencia([Deteccion("corrosion", 0.9)])
    prov = nuevo_proveedor(client, hd)
    p = nuevo_producto(client, hd, sku="GRF-V", precio="8.00", requiere_inspeccion=True)
    rid = client.post("/recepciones", json={"proveedor_id": prov["id"]}, headers=hd).json()["id"]
    item = client.post(
        f"/recepciones/{rid}/items", json={"producto_id": p["id"], "lote_codigo": "V-1", "cantidad": 5}, headers=hd
    ).json()
    client.post(
        f"/recepciones/{rid}/items/{item['id']}/inspeccion",
        files={"archivo": ("f.jpg", b"\xff\xd8\xff\xe0" + b"\0" * 64, "image/jpeg")},
        headers=hd,
    )
    # 5 unidades en cuarentena (en alerta): no hay nada vendible
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).status_code == 409
    # una persona acepta el lote: ahora sí
    client.post(
        f"/recepciones/{rid}/items/{item['id']}/decision",
        json={"decision": "aceptar", "motivo": "óxido superficial"},
        headers=hd,
    )
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 5}]).status_code == 201


def test_venta_a_un_cliente_y_cliente_inexistente(client, hd):
    p = nuevo_producto(client, hd, stock=5)
    c = client.post("/clientes", json={"nombre": "Ana Pérez"}, headers=hd).json()
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}], cliente_id=c["id"]).json()["cliente_id"] == c["id"]
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}], cliente_id=9999).status_code == 404
    # sin cliente = consumidor final
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).json()["cliente_id"] is None


def test_el_asistente_puede_vender_y_queda_registrado_quien(client, hd, ha):
    p = nuevo_producto(client, hd, stock=5)
    v = vender(client, ha, [{"producto_id": p["id"], "cantidad": 1}]).json()
    yo = client.get("/auth/me", headers=ha).json()["id"]
    assert v["usuario_id"] == yo
    mov = client.get(f"/productos/{p['id']}/kardex", headers=hd).json()
    assert mov[0]["tipo"] == "venta" and mov[0]["usuario_id"] == yo


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"producto_id": 1, "cantidad": 0}],
        [{"producto_id": 1, "cantidad": -2}],
        [{"producto_id": 1, "cantidad": 10_001}],
        [{"producto_id": 1}],
        [{"producto_id": 1, "cantidad": 1}] * 101,
    ],
)
def test_ventas_con_items_invalidos_dan_422(client, hd, items):
    assert client.post("/ventas", json={"items": items}, headers=hd).status_code == 422


def test_demasiadas_unidades_en_lineas_repetidas_se_rechazan(client, hd):
    p = nuevo_producto(client, hd, stock=0)
    items = [{"producto_id": p["id"], "cantidad": 10_000}, {"producto_id": p["id"], "cantidad": 1}]
    assert client.post("/ventas", json={"items": items}, headers=hd).status_code == 422


def test_listado_de_ventas_con_filtro_de_fechas(client, db, hd):
    p = nuevo_producto(client, hd, stock=10)
    ids = [vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).json()["id"] for _ in range(3)]
    # una venta "antigua": se retrocede su fecha en la BD
    antigua = db.get(Venta, ids[0])
    antigua.fecha = datetime.now(timezone.utc) - timedelta(days=10)
    db.commit()

    hoy = datetime.now(timezone.utc).date()
    todas = client.get("/ventas", headers=hd).json()
    assert len(todas) == 3 and todas[0]["id"] == ids[-1]  # más recientes primero
    recientes = client.get(f"/ventas?desde={hoy - timedelta(days=1)}", headers=hd).json()
    assert sorted(v["id"] for v in recientes) == ids[1:]
    viejas = client.get(f"/ventas?hasta={hoy - timedelta(days=5)}", headers=hd).json()
    assert [v["id"] for v in viejas] == [ids[0]]
    assert len(client.get("/ventas?limite=2", headers=hd).json()) == 2
    assert client.get("/ventas?desde=no-es-fecha", headers=hd).status_code == 422
    assert client.get("/ventas/9999", headers=hd).status_code == 404


def test_las_ventas_exigen_sesion(client):
    assert client.post("/ventas", json={"items": [{"producto_id": 1, "cantidad": 1}]}).status_code == 401
    assert client.get("/ventas").status_code == 401
    assert client.get("/ventas/1").status_code == 401


# --- Anulación ---------------------------------------------------------------


def anular(client, h, venta_id, motivo="error de digitación"):
    return client.post(f"/ventas/{venta_id}/anular", json={"motivo": motivo}, headers=h)


def test_anular_devuelve_el_stock_y_deja_rastro(client, db, hd):
    a = nuevo_producto(client, hd, sku="A", precio="5.00", stock=10)
    b = nuevo_producto(client, hd, sku="B", precio="2.00", stock=4)
    v = vender(client, hd, [{"producto_id": a["id"], "cantidad": 3}, {"producto_id": b["id"], "cantidad": 4}]).json()
    assert client.get(f"/productos/{b['id']}", headers=hd).json()["stock_disponible"] == 0

    r = anular(client, hd, v["id"])
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["estado"] == "anulada" and out["motivo_anulacion"] == "error de digitación"
    assert out["anulada_en"] and out["anulada_por_id"] == client.get("/auth/me", headers=hd).json()["id"]
    assert Decimal(out["total"]) == Decimal("23.00")  # la venta original no cambia

    assert client.get(f"/productos/{a['id']}", headers=hd).json()["stock_disponible"] == 10
    assert client.get(f"/productos/{b['id']}", headers=hd).json()["stock_disponible"] == 4
    assert_stock_cuadra(db, a["id"])
    assert_stock_cuadra(db, b["id"])

    kardex = client.get(f"/productos/{a['id']}/kardex", headers=hd).json()
    assert [m["tipo"] for m in kardex[:2]] == ["anulacion", "venta"]  # la venta original sigue ahí
    assert kardex[0]["cantidad"] == 3 and kardex[0]["motivo"] == "error de digitación"
    assert kardex[0]["ref_tipo"] == "venta" and kardex[0]["ref_id"] == v["id"]


def test_una_venta_no_se_anula_dos_veces(client, db, hd):
    p = nuevo_producto(client, hd, stock=5)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}]).json()
    assert anular(client, hd, v["id"]).status_code == 200
    r = anular(client, hd, v["id"])
    assert r.status_code == 409 and "ya está anulada" in r.json()["detail"]
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 5  # no se devolvió dos veces
    assert_stock_cuadra(db, p["id"])


def test_solo_el_dueno_anula_y_hay_que_estar_en_sesion(client, hd, ha):
    p = nuevo_producto(client, hd, stock=5)
    v = vender(client, ha, [{"producto_id": p["id"], "cantidad": 1}]).json()  # el asistente sí vende
    assert anular(client, ha, v["id"]).status_code == 403
    assert client.post(f"/ventas/{v['id']}/anular", json={"motivo": "xxx"}).status_code == 401
    assert client.get(f"/ventas/{v['id']}", headers=hd).json()["estado"] == "completada"
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 4


@pytest.mark.parametrize("cuerpo", [{}, {"motivo": ""}, {"motivo": "ok"}, {"motivo": "x" * 301}, {"motivo": "bien", "extra": 1}])
def test_anular_exige_motivo_valido(client, hd, cuerpo):
    p = nuevo_producto(client, hd, stock=5)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).json()
    assert client.post(f"/ventas/{v['id']}/anular", json=cuerpo, headers=hd).status_code == 422
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 4


def test_anular_una_venta_inexistente_da_404(client, hd):
    assert anular(client, hd, 9999).status_code == 404


def test_lo_devuelto_se_puede_volver_a_vender(client, hd):
    p = nuevo_producto(client, hd, stock=2)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}]).json()
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).status_code == 409
    anular(client, hd, v["id"])
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}]).status_code == 201


def test_se_puede_anular_aunque_el_producto_cambiara_o_se_desactivara(client, hd):
    p = nuevo_producto(client, hd, precio="10.00", stock=5)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}]).json()
    client.patch(f"/productos/{p['id']}", json={"precio_venta": "99.00", "activo": False}, headers=hd)
    assert anular(client, hd, v["id"]).status_code == 200
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 5
    antigua = client.get(f"/ventas/{v['id']}", headers=hd).json()
    assert antigua["items"][0]["precio_unitario"] == "10.00"  # el precio de entonces


def test_anular_suma_sobre_el_stock_actual_no_lo_pisa(client, db, hd):
    p = nuevo_producto(client, hd, stock=5)
    v = vender(client, hd, [{"producto_id": p["id"], "cantidad": 3}]).json()  # quedan 2
    client.post(f"/productos/{p['id']}/ajuste", json={"cantidad": 10, "motivo": "llegó mercadería"}, headers=hd)
    anular(client, hd, v["id"])
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 15
    assert_stock_cuadra(db, p["id"])


def test_el_listado_filtra_por_estado_y_muestra_las_anuladas(client, hd):
    p = nuevo_producto(client, hd, stock=10)
    ids = [vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}]).json()["id"] for _ in range(3)]
    anular(client, hd, ids[1])
    todas = client.get("/ventas", headers=hd).json()
    assert {v["id"]: v["estado"] for v in todas} == {ids[0]: "completada", ids[1]: "anulada", ids[2]: "completada"}
    assert [v["id"] for v in client.get("/ventas?estado=anulada", headers=hd).json()] == [ids[1]]
    assert len(client.get("/ventas?estado=completada", headers=hd).json()) == 2
    assert client.get("/ventas?estado=otra", headers=hd).status_code == 422


# --- Idempotencia ------------------------------------------------------------

CLAVE = "cobro-0001-abcdef"


def test_reenviar_la_misma_clave_devuelve_la_venta_original_sin_duplicar(client, db, hd):
    p = nuevo_producto(client, hd, precio="4.00", stock=10)
    linea = [{"producto_id": p["id"], "cantidad": 3}]
    r1 = vender(client, hd, linea, clave=CLAVE)
    r2 = vender(client, hd, linea, clave=CLAVE)  # doble clic / reintento por red
    assert r1.status_code == 201 and "idempotent-replayed" not in r1.headers
    assert r2.status_code == 200 and r2.headers["idempotent-replayed"] == "true"
    assert r2.json() == r1.json()  # la misma venta, con el mismo id y total

    assert len(db.scalars(select(Venta)).all()) == 1
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 7  # descontado una vez
    assert len(db.scalars(select(MovimientoStock).where(MovimientoStock.ref_tipo == "venta")).all()) == 1
    assert_stock_cuadra(db, p["id"])


def test_el_reintento_funciona_aunque_la_venta_agotara_el_stock(client, hd):
    # Caso clave: sin idempotencia, el reintento daría 409 y el cajero creería que falló el cobro.
    p = nuevo_producto(client, hd, stock=2)
    linea = [{"producto_id": p["id"], "cantidad": 2}]
    assert vender(client, hd, linea, clave=CLAVE).status_code == 201
    assert vender(client, hd, linea, clave=CLAVE).status_code == 200
    assert vender(client, hd, linea, clave="otra-clave-123").status_code == 409  # otra venta de verdad


def test_misma_clave_con_otro_contenido_se_rechaza(client, db, hd):
    p = nuevo_producto(client, hd, stock=10)
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}], clave=CLAVE).status_code == 201
    r = vender(client, hd, [{"producto_id": p["id"], "cantidad": 2}], clave=CLAVE)
    assert r.status_code == 422 and "idempotencia" in r.json()["detail"]
    assert len(db.scalars(select(Venta)).all()) == 1
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 9


def test_la_huella_no_depende_del_orden_ni_de_como_se_partan_las_lineas(client, hd):
    a = nuevo_producto(client, hd, sku="A", stock=10)
    b = nuevo_producto(client, hd, sku="B", stock=10)
    r1 = vender(client, hd, [{"producto_id": a["id"], "cantidad": 2}, {"producto_id": b["id"], "cantidad": 1}], clave=CLAVE)
    r2 = vender(
        client, hd,
        [{"producto_id": b["id"], "cantidad": 1}, {"producto_id": a["id"], "cantidad": 1}, {"producto_id": a["id"], "cantidad": 1}],
        clave=CLAVE,
    )
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["id"] == r1.json()["id"]


def test_el_cliente_forma_parte_de_la_huella(client, hd):
    p = nuevo_producto(client, hd, stock=10)
    c = client.post("/clientes", json={"nombre": "Ana Pérez"}, headers=hd).json()
    linea = [{"producto_id": p["id"], "cantidad": 1}]
    assert vender(client, hd, linea, clave=CLAVE).status_code == 201
    assert vender(client, hd, linea, cliente_id=c["id"], clave=CLAVE).status_code == 422


def test_sin_clave_cada_envio_es_una_venta_nueva(client, db, hd):
    p = nuevo_producto(client, hd, stock=10)
    linea = [{"producto_id": p["id"], "cantidad": 1}]
    assert vender(client, hd, linea).status_code == 201
    assert vender(client, hd, linea).status_code == 201
    assert len(db.scalars(select(Venta)).all()) == 2


def test_la_clave_es_por_usuario(client, hd, ha):
    p = nuevo_producto(client, hd, stock=10)
    linea = [{"producto_id": p["id"], "cantidad": 1}]
    v1 = vender(client, hd, linea, clave=CLAVE)
    v2 = vender(client, ha, linea, clave=CLAVE)  # otro usuario, misma clave: no se pisan
    assert v1.status_code == 201 and v2.status_code == 201 and v1.json()["id"] != v2.json()["id"]


@pytest.mark.parametrize("clave", ["corta", "x" * 65, "con espacios aqui", "raro;;;;;;;;"])
def test_clave_con_formato_invalido_da_422(client, hd, clave):
    p = nuevo_producto(client, hd, stock=5)
    assert vender(client, hd, [{"producto_id": p["id"], "cantidad": 1}], clave=clave).status_code == 422
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 5


def test_reintento_de_una_venta_ya_anulada_no_la_revive_ni_vuelve_a_descontar(client, hd):
    p = nuevo_producto(client, hd, stock=5)
    linea = [{"producto_id": p["id"], "cantidad": 2}]
    v = vender(client, hd, linea, clave=CLAVE).json()
    anular(client, hd, v["id"])
    r = vender(client, hd, linea, clave=CLAVE)
    assert r.status_code == 200 and r.json()["estado"] == "anulada"
    assert client.get(f"/productos/{p['id']}", headers=hd).json()["stock_disponible"] == 5


def test_un_error_de_negocio_no_gasta_la_clave(client, hd):
    p = nuevo_producto(client, hd, stock=1)
    linea = [{"producto_id": p["id"], "cantidad": 3}]
    assert vender(client, hd, linea, clave=CLAVE).status_code == 409  # stock insuficiente
    client.post(f"/productos/{p['id']}/ajuste", json={"cantidad": 5, "motivo": "llegó mercadería"}, headers=hd)
    assert vender(client, hd, linea, clave=CLAVE).status_code == 201  # el mismo intento ahora sí pasa


# --- Zona horaria de los filtros por fecha -------------------------------------

from zoneinfo import ZoneInfo  # noqa: E402

from app.config import Settings, settings  # noqa: E402

GYE = ZoneInfo("America/Guayaquil")  # UTC-5, sin horario de verano


def _venta_en(client, db, hd, producto_id, *, local: datetime) -> int:
    """Crea una venta y le fija la fecha a una hora local de Guayaquil (se guarda en UTC)."""
    vid = vender(client, hd, [{"producto_id": producto_id, "cantidad": 1}]).json()["id"]
    db.get(Venta, vid).fecha = local.replace(tzinfo=GYE).astimezone(timezone.utc)
    db.commit()
    return vid


def _ids(client, hd, consulta: str) -> set[int]:
    return {v["id"] for v in client.get(f"/ventas?{consulta}", headers=hd).json()}


def test_el_dia_del_filtro_es_el_de_guayaquil_no_el_de_utc(client, db, hd):
    p = nuevo_producto(client, hd, stock=20)
    anoche = _venta_en(client, db, hd, p["id"], local=datetime(2026, 12, 30, 20, 30))  # 01:30 UTC del 31
    medianoche = _venta_en(client, db, hd, p["id"], local=datetime(2026, 12, 30, 0, 0))  # justo 00:00 local
    antes = _venta_en(client, db, hd, p["id"], local=datetime(2026, 12, 29, 23, 59))  # 04:59 UTC del 30
    despues = _venta_en(client, db, hd, p["id"], local=datetime(2026, 12, 31, 0, 30))  # 05:30 UTC del 31

    # Un solo día: la venta de las 20:30 es del 30, aunque en UTC ya sea el 31.
    assert _ids(client, hd, "desde=2026-12-30&hasta=2026-12-30") == {anoche, medianoche}
    # Los extremos: 00:00 entra en su día (inclusive) y 23:59 del día anterior no.
    assert _ids(client, hd, "desde=2026-12-30") == {anoche, medianoche, despues}
    assert _ids(client, hd, "hasta=2026-12-29") == {antes}
    assert _ids(client, hd, "desde=2026-12-31&hasta=2026-12-31") == {despues}


def test_un_rango_de_varios_dias_no_pierde_ni_repite_ventas(client, db, hd):
    p = nuevo_producto(client, hd, stock=20)
    horas = [datetime(2026, 12, d, h, 15) for d in (28, 29, 30) for h in (0, 12, 23)]
    ids = [_venta_en(client, db, hd, p["id"], local=x) for x in horas]
    por_dia = [_ids(client, hd, f"desde=2026-12-{d}&hasta=2026-12-{d}") for d in (28, 29, 30)]
    assert por_dia[0] | por_dia[1] | por_dia[2] == set(ids)  # ninguna se pierde
    assert sum(len(x) for x in por_dia) == len(ids)  # ninguna aparece en dos días
    assert all(len(x) == 3 for x in por_dia)


def test_la_zona_horaria_sale_de_la_configuracion(client, db, hd, monkeypatch):
    p = nuevo_producto(client, hd, stock=5)
    vid = _venta_en(client, db, hd, p["id"], local=datetime(2026, 12, 30, 20, 30))  # 01:30 UTC del 31
    assert _ids(client, hd, "desde=2026-12-30&hasta=2026-12-30") == {vid}
    monkeypatch.setattr(settings, "zona_horaria", "UTC")  # en UTC esa venta ya es del 31
    assert _ids(client, hd, "desde=2026-12-30&hasta=2026-12-30") == set()
    assert _ids(client, hd, "desde=2026-12-31&hasta=2026-12-31") == {vid}


def test_una_zona_horaria_invalida_impide_arrancar():
    with pytest.raises(ValueError, match="ZONA_HORARIA"):
        Settings(secret_key="x" * 40, zona_horaria="Marte/Base")
    assert Settings(secret_key="x" * 40).zona_horaria == "America/Guayaquil"
