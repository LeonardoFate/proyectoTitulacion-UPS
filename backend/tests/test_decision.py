import math

import pytest

from app.enums import EstadoServicio, Resultado
from app.inspeccion.decision import Deteccion, decidir

UMBRAL = 0.5


def decidir_ok(detecciones, **kw):
    args = dict(
        requiere_inspeccion=True,
        estado_servicio=EstadoServicio.OK,
        detecciones=detecciones,
        umbral=UMBRAL,
    )
    args.update(kw)
    return decidir(**args)


# --- Regla 1: producto que no requiere inspección ---------------------------


def test_producto_sin_inspeccion_es_apto_aunque_el_servicio_este_caido():
    d = decidir_ok(None, requiere_inspeccion=False, estado_servicio=EstadoServicio.CAIDO)
    assert d.resultado is Resultado.APTO
    assert not d.requiere_aprobacion_humana


# --- Regla 2: servicio caído o imagen inválida -> nunca ingresa solo --------


@pytest.mark.parametrize("estado", [EstadoServicio.CAIDO, EstadoServicio.IMAGEN_INVALIDA])
def test_servicio_no_ok_queda_pendiente(estado):
    d = decidir_ok([], estado_servicio=estado)
    assert d.resultado is Resultado.PENDIENTE
    assert d.requiere_aprobacion_humana


def test_servicio_caido_con_detecciones_de_alta_confianza_sigue_pendiente():
    # Detecciones ignoradas: el estado del servicio manda.
    d = decidir_ok([Deteccion("corrosion", 0.99)], estado_servicio=EstadoServicio.CAIDO)
    assert d.resultado is Resultado.PENDIENTE


# --- Regla 3: salida del modelo inválida -------------------------------------


def test_detecciones_none_con_servicio_ok_queda_pendiente():
    assert decidir_ok(None).resultado is Resultado.PENDIENTE


def test_clase_desconocida_queda_pendiente():
    assert decidir_ok([Deteccion("rayon", 0.9)]).resultado is Resultado.PENDIENTE


@pytest.mark.parametrize("conf", [-0.1, 1.5, math.nan, math.inf])
def test_confianza_fuera_de_rango_queda_pendiente(conf):
    assert decidir_ok([Deteccion("corrosion", conf)]).resultado is Resultado.PENDIENTE


def test_una_deteccion_invalida_invalida_toda_la_salida():
    dets = [Deteccion("corrosion", 0.1), Deteccion("rayon", 0.9)]
    assert decidir_ok(dets).resultado is Resultado.PENDIENTE


# --- Regla 4: defecto con confianza suficiente -> alerta ---------------------


@pytest.mark.parametrize("clase", ["corrosion", "empaque_danado"])
def test_defecto_sobre_umbral_genera_alerta(clase):
    d = decidir_ok([Deteccion(clase, 0.8)])
    assert d.resultado is Resultado.ALERTA
    assert d.requiere_aprobacion_humana
    assert len(d.detecciones_sobre_umbral) == 1


def test_confianza_igual_al_umbral_cuenta_como_deteccion():
    assert decidir_ok([Deteccion("corrosion", UMBRAL)]).resultado is Resultado.ALERTA


def test_basta_una_deteccion_sobre_umbral_entre_varias():
    dets = [Deteccion("corrosion", 0.2), Deteccion("empaque_danado", 0.7)]
    d = decidir_ok(dets)
    assert d.resultado is Resultado.ALERTA
    assert [x.clase for x in d.detecciones_sobre_umbral] == ["empaque_danado"]


# --- Regla 5: apto -----------------------------------------------------------


def test_sin_detecciones_es_apto():
    d = decidir_ok([])
    assert d.resultado is Resultado.APTO
    assert not d.requiere_aprobacion_humana


def test_detecciones_bajo_umbral_son_apto():
    assert decidir_ok([Deteccion("corrosion", 0.49)]).resultado is Resultado.APTO


# --- Umbral inválido ---------------------------------------------------------


@pytest.mark.parametrize("umbral", [0, -0.2, 1.01, math.nan])
def test_umbral_invalido_lanza_error(umbral):
    with pytest.raises(ValueError):
        decidir_ok([], umbral=umbral)


# --- Invariante principal ----------------------------------------------------


@pytest.mark.parametrize("estado", list(EstadoServicio))
@pytest.mark.parametrize(
    "dets",
    [None, [], [Deteccion("corrosion", 0.9)], [Deteccion("x", 0.9)], [Deteccion("corrosion", 0.1)]],
)
def test_apto_solo_si_servicio_ok_y_salida_valida(estado, dets):
    d = decidir_ok(dets, estado_servicio=estado)
    if d.resultado is Resultado.APTO:
        assert estado is EstadoServicio.OK
        assert dets is not None
        assert all(x.clase in {"corrosion", "empaque_danado"} for x in dets)
