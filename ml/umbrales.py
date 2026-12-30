"""Umbrales de aceptación del modelo (Proyecto/09 Plan de pruebas y métricas del vault).

TODOS SON PROVISIONALES: el anteproyecto dice que se ratifican con la línea base y una prueba
piloto. Si cambian, se cambian aquí y en la nota 09 del vault.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Margen para el error de coma flotante (1 − 0.85 = 0.15000000000000002 no debe fallar el umbral 0.15).
EPS = 1e-9

# nombre: (operador, umbral, descripción)
UMBRALES: dict[str, tuple[str, float, str]] = {
    "precision": (">=", 0.80, "Precisión"),
    "recall": (">=", 0.85, "Recall"),
    "f1": (">=", 0.82, "F1"),
    "map50": (">=", 0.80, "mAP@0.5"),
    "map50_95": (">=", 0.50, "mAP@0.5:0.95"),
    "tasa_falsos_negativos": ("<=", 0.15, "Tasa de falsos negativos"),
    "latencia_s": ("<=", 2.0, "Latencia por imagen (s)"),
}
# Nota: "tiempo total de recepción (reducción ≥ 30 % vs. línea base)" no es una métrica del modelo:
# se mide en la validación comparativa con personas, no aquí.


@dataclass
class Resultado:
    clave: str
    descripcion: str
    valor: float | None
    operador: str
    umbral: float
    cumple: bool | None  # None = no se midió

    def texto(self) -> str:
        estado = {True: "CUMPLE", False: "NO CUMPLE", None: "SIN MEDIR"}[self.cumple]
        valor = "—" if self.valor is None else f"{self.valor:.3f}"
        return f"| {self.descripcion} | {valor} | {self.operador} {self.umbral:g} | {estado} |"


def f1(precision: float, recall: float) -> float:
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def evaluar(metricas: dict[str, float]) -> list[Resultado]:
    """Compara las métricas medidas con los umbrales. Completa F1 y la tasa de falsos negativos
    si faltan (FN = 1 − recall). Un valor ausente o no numérico NO cuenta como cumplido."""
    m = dict(metricas)
    if "f1" not in m and "precision" in m and "recall" in m:
        m["f1"] = f1(m["precision"], m["recall"])
    if "tasa_falsos_negativos" not in m and "recall" in m:
        m["tasa_falsos_negativos"] = 1 - m["recall"]

    resultados = []
    for clave, (op, umbral, desc) in UMBRALES.items():
        v = m.get(clave)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            resultados.append(Resultado(clave, desc, None, op, umbral, None))
            continue
        cumple = v >= umbral - EPS if op == ">=" else v <= umbral + EPS
        resultados.append(Resultado(clave, desc, float(v), op, umbral, cumple))
    return resultados


def aprobado(resultados: list[Resultado]) -> bool:
    """Aprobado solo si TODAS se midieron y cumplen."""
    return all(r.cumple is True for r in resultados)


def tabla_markdown(resultados: list[Resultado]) -> str:
    filas = ["| Métrica | Valor | Umbral | Estado |", "|---|---|---|---|"] + [r.texto() for r in resultados]
    return "\n".join(filas)
