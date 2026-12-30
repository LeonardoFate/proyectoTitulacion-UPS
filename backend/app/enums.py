"""Enumeraciones compartidas entre la regla de decisión y los modelos de BD.

No importa nada de SQLAlchemy ni de FastAPI: la regla de decisión debe poder
probarse sin base de datos.
"""

from enum import Enum


class ClaseDefecto(str, Enum):
    """Clases del modelo YOLO (anteproyecto, sección 7.4)."""

    CORROSION = "corrosion"
    EMPAQUE_DANADO = "empaque_danado"


class EstadoServicio(str, Enum):
    OK = "ok"
    CAIDO = "caido"
    IMAGEN_INVALIDA = "imagen_invalida"


class Resultado(str, Enum):
    """Salida de la regla de decisión (anteproyecto, sección 7.2)."""

    APTO = "apto"
    ALERTA = "alerta"
    PENDIENTE = "pendiente"


class EstadoItem(str, Enum):
    PENDIENTE = "pendiente"
    APTO = "apto"
    EN_ALERTA = "en_alerta"
    PENDIENTE_MANUAL = "pendiente_manual"
    ACEPTADO = "aceptado"
    RECHAZADO = "rechazado"


class DecisionHumana(str, Enum):
    APTO_AUTO = "apto_auto"
    ACEPTAR = "aceptar"
    RECHAZAR = "rechazar"
    INSPECCION_MANUAL = "inspeccion_manual"


class Ubicacion(str, Enum):
    DISPONIBLE = "disponible"
    CUARENTENA = "cuarentena"


class TipoMovimiento(str, Enum):
    RECEPCION = "recepcion"
    VENTA = "venta"
    AJUSTE = "ajuste"
    ANULACION = "anulacion"  # devuelve al stock lo vendido en una venta anulada


class EstadoVenta(str, Enum):
    COMPLETADA = "completada"
    ANULADA = "anulada"


class NombreRol(str, Enum):
    DUENO = "dueno"
    ASISTENTE = "asistente"
