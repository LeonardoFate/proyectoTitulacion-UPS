"""Evalúa un modelo entrenado sobre el conjunto de PRUEBA y lo compara con los umbrales de la tesis.

NO PROBADO con Ultralytics real. La parte de decisión (`ml.umbrales`) sí tiene tests; aquí solo se
leen las métricas de Ultralytics y se mide la latencia.

    python -m ml.evaluar --pesos ml/runs/base-v1/weights/best.pt --datos ml/data/dataset/dataset.yaml

Ojo con dos cosas al interpretar el resultado:
- Ultralytics calcula precisión y recall en el punto de confianza que maximiza F1, no en el umbral
  que usará el sistema (UMBRAL_CONFIANZA). Ese punto es justamente el candidato para fijar el umbral.
- Esto mide el modelo sobre fotos ya tomadas. La validación en el local (manual vs IA, tiempo de
  recepción) es otra prueba y no se calcula aquí.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

from ml import umbrales


def percentil(valores: list[float], p: float) -> float:
    """Percentil por rango más cercano (p en 0..100)."""
    if not valores:
        return math.nan
    orden = sorted(valores)
    k = max(0, min(len(orden) - 1, math.ceil(p / 100 * len(orden)) - 1))
    return orden[k]


def extraer_metricas(resultado_val, latencias: list[float]) -> dict[str, float]:
    """Convierte el resultado de `model.val()` de Ultralytics en el diccionario que entiende `umbrales`."""
    caja = resultado_val.box
    return {
        "precision": float(caja.mp),
        "recall": float(caja.mr),
        "map50": float(caja.map50),
        "map50_95": float(caja.map),
        # El umbral habla de "tiempo de inferencia por imagen": se usa el percentil 95, no el promedio,
        # para que una recepción lenta de vez en cuando no quede escondida.
        "latencia_s": percentil(latencias, 95),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pesos", type=Path, required=True)
    p.add_argument("--datos", type=Path, required=True)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--salida", type=Path, default=None, help="carpeta para el informe (por defecto junto a los pesos)")
    a = p.parse_args(argv)
    try:
        from ultralytics import YOLO  # import tardío
    except ImportError:
        print("ERROR: falta Ultralytics. Instálalo con: pip install -r ml/requirements-ml.txt")
        return 1

    modelo = YOLO(str(a.pesos))
    val = modelo.val(data=str(a.datos), split="test", imgsz=a.imgsz)

    carpeta = a.datos.parent / "images" / "test"
    latencias = []
    for img in sorted(p_ for p_ in carpeta.iterdir() if p_.suffix.lower() in {".jpg", ".jpeg", ".png"}):
        t0 = time.perf_counter()
        modelo.predict(source=str(img), imgsz=a.imgsz, verbose=False)
        latencias.append(time.perf_counter() - t0)
    if latencias:
        latencias = latencias[1:] or latencias  # la primera llamada incluye el calentamiento del modelo

    metricas = extraer_metricas(val, latencias)
    resultados = umbrales.evaluar(metricas)
    tabla = umbrales.tabla_markdown(resultados)
    veredicto = "APROBADO" if umbrales.aprobado(resultados) else "NO APROBADO (con los umbrales provisionales)"

    destino = a.salida or a.pesos.parent.parent
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "evaluacion.json").write_text(json.dumps(metricas, indent=2), encoding="utf-8")
    (destino / "evaluacion.md").write_text(f"{tabla}\n\nResultado: **{veredicto}**\n", encoding="utf-8")
    print(tabla)
    print(f"\nResultado: {veredicto}\nInforme en {destino}")
    return 0 if umbrales.aprobado(resultados) else 2


if __name__ == "__main__":
    sys.exit(main())
