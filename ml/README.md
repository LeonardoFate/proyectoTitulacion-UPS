# ml: dataset y entrenamiento de YOLO

Herramientas para preparar el dataset de inspección (`corrosion`, `empaque_danado`), entrenar
YOLOv8n y comprobar si el modelo cumple los umbrales de la tesis.

| Archivo | Para qué | Dependencias |
|---|---|---|
| [GUIA_CAPTURA_Y_ETIQUETADO.md](GUIA_CAPTURA_Y_ETIQUETADO.md) | Cómo fotografiar, nombrar y etiquetar | — |
| `dataset.py` | `verificar` y `dividir` (70/20/10 **por artículo**, sin fuga) | solo biblioteca estándar |
| `umbrales.py` | Umbrales de aceptación y veredicto | solo biblioteca estándar |
| `entrenar.py` | Entrena YOLOv8n y guarda la configuración | `requirements-ml.txt` |
| `evaluar.py` | Mide en el conjunto de prueba y compara con los umbrales | `requirements-ml.txt` |
| `tests/` | Tests de `dataset`, `umbrales` y del envoltorio de evaluación | pytest |

## Estado
- **Probado con tests:** verificación, división (sin fuga entre conjuntos, proporciones, reproducible)
  y umbrales.
- **NO probado:** `entrenar.py` y `evaluar.py` con Ultralytics real (no está instalado aquí y todavía
  no hay dataset). Se probarán con el primer entrenamiento.
- **Falta:** el dataset (fotos de Ferrejeff) y el adaptador `yolo.py` del backend.

## Uso rápido
```bash
python -m pytest ml/tests -q                                    # desde la raíz del repo
python -m ml.dataset verificar --raiz ml/data/crudo
python -m ml.dataset dividir   --raiz ml/data/crudo --salida ml/data/dataset --semilla 42
```
`ml/data/`, `ml/runs/` y los pesos (`*.pt`) no se suben a git: son fotos privadas y archivos pesados.
