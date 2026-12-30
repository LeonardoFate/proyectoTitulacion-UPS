"""Entrena YOLOv8n con el dataset dividido por `ml.dataset dividir`.

NO PROBADO con Ultralytics real (hace falta instalar `ml/requirements-ml.txt` y tener el dataset).
Es un envoltorio fino: lo importante es que queda registrada la configuración exacta de cada
entrenamiento para poder reproducirlo y justificarlo en la tesis.

    python -m ml.entrenar --datos ml/data/dataset/dataset.yaml --nombre base-v1
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def configuracion(a: argparse.Namespace) -> dict:
    """Hiperparámetros a optimizar según el anteproyecto: tamaño de imagen, épocas, tasa de aprendizaje.
    El aumento de datos de Ultralytics se aplica solo al entrenamiento (nunca a val ni test)."""
    return {
        "modelo": a.modelo,
        "datos": str(a.datos),
        "epocas": a.epocas,
        "imgsz": a.imgsz,
        "lote": a.lote,
        "lr0": a.lr0,
        "semilla": a.semilla,
        "paciencia": a.paciencia,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--datos", type=Path, required=True, help="dataset.yaml generado por ml.dataset")
    p.add_argument("--nombre", required=True, help="nombre del experimento, p. ej. base-v1")
    p.add_argument("--modelo", default="yolov8n.pt", help="pesos de partida (ajuste fino)")
    p.add_argument("--epocas", type=int, default=100)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--lote", type=int, default=16)
    p.add_argument("--lr0", type=float, default=0.01)
    p.add_argument("--semilla", type=int, default=42)
    p.add_argument("--paciencia", type=int, default=30, help="épocas sin mejora antes de parar")
    p.add_argument("--salida", type=Path, default=Path("ml/runs"))
    a = p.parse_args(argv)

    if not a.datos.is_file():
        print(f"ERROR: no existe {a.datos}. Genera el dataset con `python -m ml.dataset dividir`.")
        return 1
    try:
        from ultralytics import YOLO  # import tardío: es una dependencia pesada (PyTorch)
    except ImportError:
        print("ERROR: falta Ultralytics. Instálalo con: pip install -r ml/requirements-ml.txt")
        return 1

    cfg = configuracion(a)
    destino = a.salida / a.nombre
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "configuracion.json").write_text(
        json.dumps({**cfg, "fecha": datetime.now(timezone.utc).isoformat()}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    YOLO(a.modelo).train(
        data=str(a.datos),
        epochs=cfg["epocas"],
        imgsz=cfg["imgsz"],
        batch=cfg["lote"],
        lr0=cfg["lr0"],
        seed=cfg["semilla"],
        patience=cfg["paciencia"],
        deterministic=True,
        project=str(a.salida.resolve()),
        name=a.nombre,
        exist_ok=True,
    )
    print(f"Listo. Pesos en {destino / 'weights' / 'best.pt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
