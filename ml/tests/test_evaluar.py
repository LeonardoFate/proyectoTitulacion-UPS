import math
from types import SimpleNamespace

import pytest

from ml import evaluar, umbrales


def test_percentil_por_rango_mas_cercano():
    v = [0.1, 0.2, 0.3, 0.4, 5.0]
    assert evaluar.percentil(v, 50) == 0.3
    assert evaluar.percentil(v, 95) == 5.0  # el valor lento no queda escondido por el promedio
    assert evaluar.percentil([0.7], 95) == 0.7
    assert math.isnan(evaluar.percentil([], 95))


def test_extrae_las_metricas_del_resultado_de_ultralytics():
    val = SimpleNamespace(box=SimpleNamespace(mp=0.91, mr=0.88, map50=0.86, map=0.55))
    m = evaluar.extraer_metricas(val, [0.2, 0.3, 0.4])
    assert m == {"precision": 0.91, "recall": 0.88, "map50": 0.86, "map50_95": 0.55, "latencia_s": 0.4}
    assert umbrales.aprobado(umbrales.evaluar(m))


def test_sin_latencias_la_latencia_no_se_da_por_cumplida():
    val = SimpleNamespace(box=SimpleNamespace(mp=0.91, mr=0.88, map50=0.86, map=0.55))
    m = evaluar.extraer_metricas(val, [])
    assert not umbrales.aprobado(umbrales.evaluar(m))  # NaN = sin medir


def test_sin_ultralytics_instalado_avisa_en_vez_de_fallar(capsys, tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "ultralytics", None)  # simula que no está instalado
    assert evaluar.main(["--pesos", str(tmp_path / "x.pt"), "--datos", str(tmp_path / "d.yaml")]) == 1
    assert "requirements-ml" in capsys.readouterr().out
    from ml import entrenar

    (tmp_path / "d.yaml").write_text("x")
    assert entrenar.main(["--datos", str(tmp_path / "d.yaml"), "--nombre", "t"]) == 1
    assert "requirements-ml" in capsys.readouterr().out


def test_entrenar_exige_que_exista_el_dataset(capsys, tmp_path):
    from ml import entrenar

    assert entrenar.main(["--datos", str(tmp_path / "no.yaml"), "--nombre", "t"]) == 1
    assert "ml.dataset dividir" in capsys.readouterr().out


def test_la_configuracion_queda_registrada_completa():
    from pathlib import Path

    from ml import entrenar

    a = SimpleNamespace(modelo="yolov8n.pt", datos=Path("d.yaml"), epocas=50, imgsz=640, lote=8, lr0=0.01, semilla=3, paciencia=10)
    cfg = entrenar.configuracion(a)
    assert cfg["epocas"] == 50 and cfg["semilla"] == 3 and cfg["modelo"] == "yolov8n.pt"
    assert pytest.approx(cfg["lr0"]) == 0.01
