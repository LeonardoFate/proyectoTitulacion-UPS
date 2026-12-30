import os

# Antes de importar la app: Settings exige SECRET_KEY y no tiene valor por defecto.
os.environ.setdefault("SECRET_KEY", "clave-solo-para-tests-" + "x" * 32)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.db import Base, get_db
from app.main import app
from app.seed import sembrar


@pytest.fixture(autouse=True)
def _almacen_de_imagenes_temporal(tmp_path, monkeypatch):
    """Ningún test escribe imágenes en el directorio de trabajo: van a una carpeta temporal."""
    from app.config import settings

    monkeypatch.setattr(settings, "almacen_imagenes", str(tmp_path / "almacen"))


@pytest.fixture()
def db():
    """BD SQLite en memoria, nueva en cada test."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as sesion:
        yield sesion
    engine.dispose()


@pytest.fixture()
def passwords(monkeypatch):
    p = {"dueno": "pass-dueno-123", "asistente": "pass-asistente-456"}
    monkeypatch.setenv("SEED_PASSWORD_DUENO", p["dueno"])
    monkeypatch.setenv("SEED_PASSWORD_ASISTENTE", p["asistente"])
    return p


@pytest.fixture()
def client(db, passwords):
    sembrar(db, mostrar=lambda *_: None)
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, usuario, password):
    return client.post("/auth/login", data={"username": usuario, "password": password})


@pytest.fixture()
def token_dueno(client, passwords):
    return login(client, "dueno", passwords["dueno"]).json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def token_asistente(client, passwords):
    return login(client, "asistente", passwords["asistente"]).json()["access_token"]
