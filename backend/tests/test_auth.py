from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.deps import requiere_roles
from app.auth.security import ALGORITMO, crear_token, hash_password, verify_password
from app.config import settings
from app.db import get_db
from app.enums import NombreRol
from app.models import Producto, Rol, Usuario
from app.seed import sembrar
from tests.conftest import auth, login


# --- Hash de contraseñas -----------------------------------------------------


def test_hash_no_guarda_la_contrasena_en_claro_y_verifica():
    h = hash_password("secreta-123")
    assert "secreta-123" not in h
    assert verify_password("secreta-123", h)
    assert not verify_password("otra", h)


def test_verificar_contra_usuario_inexistente_es_falso():
    assert verify_password("lo-que-sea", None) is False


# --- Login -------------------------------------------------------------------


def test_login_correcto_devuelve_token(client, passwords):
    r = login(client, "dueno", passwords["dueno"])
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    claims = jwt.decode(r.json()["access_token"], settings.secret_key, algorithms=[ALGORITMO])
    assert claims["rol"] == "dueno"


def test_login_con_contrasena_incorrecta_da_401(client):
    assert login(client, "dueno", "incorrecta").status_code == 401


def test_usuario_inexistente_y_contrasena_incorrecta_dan_el_mismo_mensaje(client, passwords):
    a = login(client, "fantasma", "x")
    b = login(client, "dueno", "x")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()  # no revela qué usuarios existen


def test_cuenta_inactiva_no_puede_entrar(client, db, passwords):
    db.scalar(select(Usuario).where(Usuario.usuario == "asistente")).activo = False
    db.commit()
    assert login(client, "asistente", passwords["asistente"]).status_code == 401


# --- /auth/me y tokens -------------------------------------------------------


def test_me_devuelve_el_usuario_y_su_rol(client, token_dueno):
    r = client.get("/auth/me", headers=auth(token_dueno))
    assert r.status_code == 200
    assert r.json()["usuario"] == "dueno"
    assert r.json()["rol"] == "dueno"
    assert "password" not in r.text


def test_sin_token_da_401(client):
    assert client.get("/auth/me").status_code == 401


def test_token_basura_da_401(client):
    assert client.get("/auth/me", headers=auth("no.es.un.token")).status_code == 401


def test_token_firmado_con_otra_clave_da_401(client):
    falso = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "otra-clave-" + "y" * 32,
        algorithm=ALGORITMO,
    )
    assert client.get("/auth/me", headers=auth(falso)).status_code == 401


def test_token_expirado_da_401(client):
    vencido = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(seconds=5)},
        settings.secret_key,
        algorithm=ALGORITMO,
    )
    assert client.get("/auth/me", headers=auth(vencido)).status_code == 401


def test_token_sin_firma_alg_none_da_401(client):
    sin_firma = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        key=None,
        algorithm="none",
    )
    assert client.get("/auth/me", headers=auth(sin_firma)).status_code == 401


def test_usuario_desactivado_pierde_acceso_aunque_su_token_siga_vigente(client, db, token_dueno):
    db.scalar(select(Usuario).where(Usuario.usuario == "dueno")).activo = False
    db.commit()
    assert client.get("/auth/me", headers=auth(token_dueno)).status_code == 401


def test_token_de_usuario_borrado_da_401(client, db):
    assert client.get("/auth/me", headers=auth(crear_token(9999, "dueno"))).status_code == 401


# --- Control por rol ---------------------------------------------------------


def test_requiere_roles_permite_y_deniega(client, db, passwords):
    app = FastAPI()

    @app.get("/solo-dueno")
    def solo_dueno(_=Depends(requiere_roles(NombreRol.DUENO))):
        return {"ok": True}

    app.dependency_overrides[get_db] = lambda: db
    c = TestClient(app)
    t_dueno = login(client, "dueno", passwords["dueno"]).json()["access_token"]
    t_asist = login(client, "asistente", passwords["asistente"]).json()["access_token"]

    assert c.get("/solo-dueno", headers=auth(t_dueno)).status_code == 200
    assert c.get("/solo-dueno", headers=auth(t_asist)).status_code == 403
    assert c.get("/solo-dueno").status_code == 401


# --- Datos semilla -----------------------------------------------------------


def test_semilla_es_idempotente(db, passwords):
    sembrar(db, mostrar=lambda *_: None)
    sembrar(db, mostrar=lambda *_: None)
    assert len(db.scalars(select(Rol)).all()) == 2
    assert len(db.scalars(select(Usuario)).all()) == 2


def test_semilla_marca_que_productos_requieren_inspeccion(db, passwords):
    sembrar(db, mostrar=lambda *_: None)
    por_sku = {p.sku: p for p in db.scalars(select(Producto))}
    assert por_sku["GRF-JAR-001"].requiere_inspeccion
    assert por_sku["CLV-CAJ-001"].requiere_inspeccion
    assert not por_sku["VAR-001"].requiere_inspeccion


def test_semilla_sin_variables_genera_contrasenas_aleatorias_y_las_muestra(db, monkeypatch):
    monkeypatch.delenv("SEED_PASSWORD_DUENO", raising=False)
    monkeypatch.delenv("SEED_PASSWORD_ASISTENTE", raising=False)
    salida = []
    sembrar(db, mostrar=salida.append)
    assert len(salida) == 2 and all("Contraseña" in s for s in salida)
    # La contraseña mostrada realmente funciona.
    pwd = salida[0].rsplit(": ", 1)[1]
    u = db.scalar(select(Usuario).where(Usuario.usuario == "dueno"))
    assert verify_password(pwd, u.password_hash)
