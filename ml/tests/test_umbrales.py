import math

import pytest

from ml import umbrales as u

BUENAS = {"precision": 0.90, "recall": 0.90, "map50": 0.85, "map50_95": 0.55, "latencia_s": 0.4}


def por_clave(res):
    return {r.clave: r for r in res}


def test_un_modelo_que_cumple_todo_se_aprueba_y_completa_f1_y_falsos_negativos():
    res = u.evaluar(BUENAS)
    assert u.aprobado(res)
    r = por_clave(res)
    assert r["f1"].valor == pytest.approx(0.90)
    assert r["tasa_falsos_negativos"].valor == pytest.approx(0.10)


@pytest.mark.parametrize(
    "cambio,clave",
    [
        ({"precision": 0.79}, "precision"),
        ({"recall": 0.84}, "recall"),
        ({"map50": 0.79}, "map50"),
        ({"map50_95": 0.49}, "map50_95"),
        ({"latencia_s": 2.1}, "latencia_s"),
    ],
)
def test_justo_por_debajo_del_umbral_no_cumple(cambio, clave):
    res = u.evaluar({**BUENAS, **cambio})
    assert por_clave(res)[clave].cumple is False and not u.aprobado(res)


def test_justo_en_el_umbral_si_cumple():
    res = u.evaluar({"precision": 0.80, "recall": 0.85, "map50": 0.80, "map50_95": 0.50, "latencia_s": 2.0, "f1": 0.82})
    r = por_clave(res)
    assert all(r[k].cumple for k in ("precision", "recall", "map50", "map50_95", "latencia_s", "f1"))
    assert r["tasa_falsos_negativos"].valor == pytest.approx(0.15) and r["tasa_falsos_negativos"].cumple


def test_f1_puede_fallar_aunque_precision_y_recall_pasen():
    # precisión 0.80 y recall 0.85 dan F1 0.824; con un recall justo en 0.85 y precisión 0.80 pasa,
    # pero si F1 se informa menor (otro umbral de confianza) debe fallar por sí solo
    res = u.evaluar({**BUENAS, "precision": 0.80, "recall": 0.85, "f1": 0.81})
    assert por_clave(res)["f1"].cumple is False


def test_lo_que_no_se_midio_no_cuenta_como_cumplido():
    res = u.evaluar({"precision": 0.95, "recall": 0.95})  # sin mAP ni latencia
    r = por_clave(res)
    assert r["map50"].cumple is None and r["latencia_s"].cumple is None
    assert not u.aprobado(res)  # "sin medir" no aprueba


def test_nan_no_cumple_ni_se_confunde_con_medido():
    res = u.evaluar({**BUENAS, "map50": math.nan})
    assert por_clave(res)["map50"].cumple is None and not u.aprobado(res)


def test_f1_con_cero_no_divide_por_cero():
    assert u.f1(0, 0) == 0.0


def test_la_tabla_dice_cumple_o_no_cumple():
    t = u.tabla_markdown(u.evaluar({**BUENAS, "recall": 0.5}))
    assert "NO CUMPLE" in t and "CUMPLE" in t and "| Recall |" in t
