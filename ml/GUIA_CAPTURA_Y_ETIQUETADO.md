# Guía de captura y etiquetado del dataset

Complementa el protocolo del anteproyecto (nota 06 del vault). Lo que viene del protocolo está
marcado **[protocolo]**; lo demás son **propuestas** para afinar con el tutor y con Ferrejeff.

## 0. Antes de tomar la primera foto
- [ ] **Autorización de Ferrejeff por escrito** para observar y fotografiar su mercadería **[protocolo]**.
- [ ] Definir con Ferrejeff qué cuenta como defecto (sección 3) y mostrarles 5 o 6 fotos de ejemplo.
- [ ] Decidir quién etiqueta y quién revisa **[protocolo: un autor etiqueta, otro revisa]**.
- [ ] Solo fotografiar **productos**: nada de personas, rostros, documentos, facturas ni pantallas.

## 1. Cómo fotografiar
**[protocolo]** Siempre el mismo dispositivo y modo (iPhone 17 Pro), trípode, luz difusa, fondo liso;
variar las condiciones de luz para dar robustez.

Propuesta concreta:
| Aspecto | Recomendación |
|---|---|
| Formato | **JPEG, no HEIC.** iPhone: Ajustes > Cámara > Formatos > **Más compatible**. Ultralytics no lee HEIC y el verificador lo rechaza |
| Ajustes | Desactivar Live Photo, filtros y modo retrato. Sin zoom digital |
| Tomas por artículo | 2 a 4, desde ángulos distintos (frente, lado, la zona sospechosa de cerca) |
| Defecto | Que se vea completo y no ocupe menos de ~5 % de la imagen (si es diminuto, acercarse) |
| Luz | Mezclar: luz del local, luz difusa, y alguna foto con más sombra. Evitar el reflejo directo que parece óxido |
| Fondo | Liso; cambiar entre claro y oscuro en parte de las tomas |
| Sin defecto | ~10 % de las fotos, de los **mismos productos** **[protocolo]** |

### La regla que más importa: un nombre por ARTÍCULO FÍSICO
Cada foto se llama **`ARTICULO__NN.jpg`** (dos guiones bajos; solo letras, números y guiones en
`ARTICULO`). `ARTICULO` identifica **un artículo físico**: todas las fotos de esa llave van al mismo
conjunto (train, val o test). Si dos fotos del mismo artículo cayeran en conjuntos distintos, el
modelo "reconocería" la pieza en vez de aprender el defecto y las métricas saldrían infladas.

Ejemplos: `GRFJ-L03-A012__01.jpg` (grifería de jardín, lote 3, artículo 12), `CLV-L01-C005__02.jpg`
(caja de clavos, lote 1, caja 5). Códigos sugeridos: `GRFJ` jardín, `GRFL` lavamanos, `GRFP` de paso,
`CLV` cajas de clavos. **Si no puedes distinguir las piezas de un mismo lote, usa el lote entero como
`ARTICULO`**: es la opción más estricta y evita la fuga.

### Cuántas fotos, de verdad **[protocolo]**
Mínimo 300 fotos originales por clase (meta 500) + ~10 % sin defectos. Pero ojo: la división es **por
artículo**, así que lo que limita la calidad de val y test es el **número de artículos distintos**, no
de fotos. Con 300 fotos de una clase a 4 tomas por artículo hay ~75 artículos, y el 10 % de test serían
**7 u 8 artículos**: demasiado poco para fiarse de una métrica. **Mejor más artículos con menos tomas
(2 a 3) que pocos artículos fotografiados mil veces.** El verificador avisa si una clase tiene menos
de 30 artículos.

## 2. Orden de las carpetas
```
ml/data/crudo/images/   <- las fotos (ARTICULO__NN.jpg)
ml/data/crudo/labels/   <- una etiqueta .txt por foto, mismo nombre
```
`ml/data/` no se sube a git (son fotos de un negocio privado).

## 3. Qué es un defecto (propuesta: acordarlo con Ferrejeff y escribirlo)
| Clase | Se etiqueta | No se etiqueta |
|---|---|---|
| `corrosion` (0) | Óxido visible sobre una pieza metálica | Reflejos, suciedad, grasa, manchas de agua sin óxido |
| `empaque_danado` (1) | Funda rota o perforada; cartón aplastado, roto o mojado | Etiquetas arrugadas o cinta; **clavos oxidados sueltos (fuera de alcance)** |

Dudas: **no adivines**. Apártala y pregúntale a Ferrejeff; las fotos dudosas dañan más que ayudan.

## 4. Etiquetado con CVAT **[protocolo]**
1. Crea el proyecto con las etiquetas **en este orden**: `corrosion`, luego `empaque_danado`
   (así quedan como clases 0 y 1; el orden manda en el archivo de etiquetas).
2. Dibuja **rectángulos** (no polígonos: el verificador rechaza segmentación). Uno por zona dañada,
   ajustado al defecto. Si una foto tiene corrosión y empaque dañado, dos rectángulos.
3. **Foto sin defectos: no dibujes nada.** Quedará con su `.txt` vacío (= "revisada, sana"). Una foto
   sin `.txt` se interpreta como "sin revisar" y se rechaza.
4. **Calibración (propuesta):** antes de empezar, los dos autores etiquetan las mismas 20 fotos y
   comparan. Si discrepan, ajustan los criterios de la sección 3 y repiten.
5. El segundo autor revisa y una muestra la valida personal de Ferrejeff **[protocolo]**.
6. Exporta en **"YOLO 1.1"** (o "Ultralytics YOLO Detection") **con imágenes**, y copia fotos y `.txt` a
   `ml/data/crudo/images` y `ml/data/crudo/labels`. Revisa que `corrosion` sea la 0 y
   `empaque_danado` la 1 en el archivo de nombres de la exportación.

## 5. Verificar y dividir
```bash
python -m ml.dataset verificar --raiz ml/data/crudo
python -m ml.dataset dividir   --raiz ml/data/crudo --salida ml/data/dataset --semilla 42
```
`verificar` avisa de fotos sin etiqueta, etiquetas mal formadas, fotos idénticas en artículos
distintos, HEIC, nombres incorrectos y volumen insuficiente. `dividir` reparte **artículos** 70/20/10
cuidando que cada conjunto tenga las dos clases y fotos sanas, no pisa carpetas existentes y es
reproducible con la semilla. Guarda `manifiesto.csv` (qué foto fue a qué conjunto): **anota la semilla
en la bitácora**.

**Regla de oro:** val y test se usan para elegir y medir, **nunca para entrenar**. El aumento de datos
(brillo, rotación, recorte) solo se aplica en entrenamiento. No reutilices el conjunto test para ajustar
hiperparámetros: cada vez que lo haces, deja de ser una medida honesta.

## 6. Entrenar y evaluar (cuando el dataset esté listo)
```bash
pip install -r ml/requirements-ml.txt      # instala PyTorch y Ultralytics (pesado)
python -m ml.entrenar --datos ml/data/dataset/dataset.yaml --nombre base-v1
python -m ml.evaluar  --pesos ml/runs/base-v1/weights/best.pt --datos ml/data/dataset/dataset.yaml
```
`evaluar` compara con los umbrales provisionales de la nota 09 (precisión ≥ 0.80, recall ≥ 0.85,
F1 ≥ 0.82, mAP@0.5 ≥ 0.80, mAP@0.5:0.95 ≥ 0.50, falsos negativos ≤ 15 %, latencia ≤ 2 s).

## 7. Después: conectarlo al sistema
El backend ya define el contrato `ServicioInferencia` (`backend/app/inferencia/base.py`). Falta escribir
el adaptador `yolo.py` que cargue `best.pt` y devuelva las detecciones, y activar `INFERENCIA=yolo`. Se
hará cuando exista un modelo entrenado, para probarlo con pesos reales.
