import pytest

from app.enums import EstadoServicio, Resultado
from app.inferencia.mock import MockInferencia
from app.inspeccion.decision import Deteccion
from app.inspeccion.servicio import inspeccionar

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


class ServicioQueExplota:
    def predecir(self, imagen):
        raise RuntimeError("fallo inesperado")


def run(servicio, imagen=JPEG, requiere=True):
    return inspeccionar(imagen=imagen, servicio=servicio, requiere_inspeccion=requiere, umbral=0.5)


def test_imagen_sana_sin_detecciones_es_apta():
    r = run(MockInferencia([]))
    assert r.decision.resultado is Resultado.APTO
    assert r.estado_servicio is EstadoServicio.OK


def test_defecto_detectado_genera_alerta_y_conserva_detecciones():
    r = run(MockInferencia([Deteccion("corrosion", 0.9), Deteccion("empaque_danado", 0.1)]))
    assert r.decision.resultado is Resultado.ALERTA
    assert len(r.detecciones) == 2  # todas quedan para auditoría


def test_servicio_caido_queda_pendiente():
    r = run(MockInferencia(falla=True))
    assert r.decision.resultado is Resultado.PENDIENTE
    assert r.estado_servicio is EstadoServicio.CAIDO


def test_excepcion_inesperada_se_trata_como_servicio_caido():
    r = run(ServicioQueExplota())
    assert r.decision.resultado is Resultado.PENDIENTE
    assert r.estado_servicio is EstadoServicio.CAIDO


@pytest.mark.parametrize("imagen", [b"", b"no soy una imagen", b"\x00" * 100])
def test_imagen_invalida_queda_pendiente_sin_llamar_al_modelo(imagen):
    class NoDebeLlamarse:
        def predecir(self, imagen):
            raise AssertionError("no debía llamarse al modelo")

    r = run(NoDebeLlamarse(), imagen=imagen)
    assert r.decision.resultado is Resultado.PENDIENTE
    assert r.estado_servicio is EstadoServicio.IMAGEN_INVALIDA


def test_imagen_demasiado_grande_es_invalida():
    r = run(MockInferencia([]), imagen=b"\xff\xd8\xff" + b"\x00" * (16 * 1024 * 1024))
    assert r.estado_servicio is EstadoServicio.IMAGEN_INVALIDA


def test_producto_que_no_requiere_inspeccion_no_llama_al_modelo():
    r = run(ServicioQueExplota(), imagen=b"", requiere=False)
    assert r.decision.resultado is Resultado.APTO
