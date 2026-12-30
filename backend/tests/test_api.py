from fastapi.testclient import TestClient

from app.main import app


def test_health():
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok"}


def test_modelos_registran_las_17_tablas_del_er():
    from app import models  # noqa: F401
    from app.db import Base

    assert len(Base.metadata.tables) == 17
