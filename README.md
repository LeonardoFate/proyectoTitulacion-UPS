# Ferrejeff: POS + inventario con inspección YOLO

Proyecto de titulación (UPS Guayaquil, Computación). Sistema POS e inventario con visión artificial para detectar corrosión en grifería metálica y daños en su empaque durante la recepción de mercadería.

## Estructura

```
backend/            FastAPI + SQLAlchemy + Alembic
  app/inspeccion/   regla de decisión (función pura) y orquestación
  app/inferencia/   contrato del servicio de inferencia + mock
  migrations/       Alembic
  tests/
docker-compose.yml  PostgreSQL 16
```

## Puesta en marcha

```bash
docker compose up -d db

cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Linux/Mac: .venv/bin/python
cp .env.example .env            # y completa SECRET_KEY (ver el comentario del archivo)
.venv/Scripts/alembic upgrade head
.venv/Scripts/python -m app.seed   # roles, usuarios dueno/asistente y productos de ejemplo
.venv/Scripts/python -m pytest
.venv/Scripts/uvicorn app.main:app --reload                    # http://localhost:8000/docs
```

## Regla de decisión

`backend/app/inspeccion/decision.py`. Sin inspección válida, un artículo nunca ingresa automáticamente:

| Situación | Resultado |
|---|---|
| El producto no requiere inspección | `apto` |
| Servicio caído o imagen inválida | `pendiente` (inspección manual) |
| Salida del modelo inválida | `pendiente` |
| Corrosión o empaque dañado con confianza ≥ umbral | `alerta` (aprobación humana) |
| Resto | `apto` |

## Autenticación

`POST /auth/login` (formulario `username` y `password`) devuelve un JWT; `GET /auth/me` devuelve el usuario. El rol se exige con `requiere_roles(NombreRol.DUENO)` en `app/auth/deps.py`. La semilla toma las contraseñas de `SEED_PASSWORD_DUENO` y `SEED_PASSWORD_ASISTENTE`; si no están definidas, genera una al azar y la muestra una sola vez.

## Recepción de mercadería

Todos los endpoints exigen sesión (dueño o asistente).

| Método y ruta | Qué hace |
|---|---|
| `POST /recepciones` | Abre una recepción (proveedor, compra opcional) |
| `POST /recepciones/{id}/items` | Registra un ítem con su `lote_codigo` y cantidad. Si el producto no requiere inspección entra directo como `apto` |
| `POST /recepciones/{id}/items/{item}/inspeccion` | Sube la foto (`archivo`), la inspecciona y aplica la regla de decisión |
| `POST /recepciones/{id}/items/{item}/decision` | Decisión humana (`aceptar` o `rechazar`, con motivo) para ítems en alerta o pendientes |
| `POST /recepciones/{id}/cerrar` | Cierra la recepción si no quedan ítems sin resolver |
| `GET /recepciones`, `/recepciones/{id}`, `/recepciones/{id}/items/{item}` | Consulta; el detalle del ítem es la vista de auditoría |
| `GET /inspecciones/{id}/imagen` | Descarga la imagen guardada |

Estado del ítem y ubicación del stock: `apto` y `aceptado` quedan **disponibles** (vendibles); `en_alerta`, `pendiente_manual` y `rechazado` quedan en **cuarentena**. Un ítem en alerta no se puede volver a fotografiar: solo lo resuelve una persona.

> **Atención:** hoy el servicio de inferencia es un *mock* que no detecta nada, así que todo lo que pase por la inspección sale `apto`. Es solo para desarrollo; hay que sustituirlo por el YOLO real antes de usarlo en Ferrejeff.

## POS: catálogo, ventas y compras

Todos los endpoints exigen sesión. Permisos (propuesta, el anteproyecto no los detalla): el **dueño** administra catálogo, precios, proveedores, compras y ajustes de stock; el **asistente** consulta y vende, y gestiona clientes y recepciones.

| Área | Endpoints |
|---|---|
| Categorías | `POST/GET /categorias` |
| Productos | `POST/GET /productos` (búsqueda `q`, `activo`, `stock_bajo`), `GET/PATCH /productos/{id}`, `POST /productos/{id}/ajuste`, `GET /productos/{id}/kardex` |
| Proveedores | `POST/GET /proveedores`, `PATCH /proveedores/{id}` |
| Clientes | `POST/GET /clientes`, `GET/PATCH /clientes/{id}` |
| Ventas | `POST/GET /ventas` (filtros `desde`, `hasta`, `estado`), `GET /ventas/{id}`, `POST /ventas/{id}/anular` (solo dueño) |
| Compras | `POST/GET /compras`, `GET /compras/{id}` |

Reglas importantes:
- **El stock nunca se edita a mano**: solo cambia por movimientos del kardex (recepción, venta o ajuste con motivo).
- **Solo se vende stock `disponible`.** Lo que está en cuarentena (en alerta, pendiente de inspección o rechazado) no se puede vender.
- **El precio lo pone el servidor** al vender y queda guardado en la venta; cambiarlo después no altera ventas pasadas. Un producto sin precio no se vende.
- **Una venta es todo o nada**, y dos cajas no pueden vender la misma unidad (bloqueo de filas en orden de id).
- **Una compra no mueve stock**: el stock entra cuando la mercadería pasa por la recepción, que se puede enlazar con la compra (`compra_id`).
- Los montos viajan como texto con 2 decimales (`"12.50"`) para evitar errores de coma flotante.

## Pendiente

- POS: devoluciones parciales, conciliar compras con recepciones, reportes.

**Zona horaria:** las fechas se guardan en UTC; los filtros `desde` y `hasta` cuentan el día en `ZONA_HORARIA` (por defecto `America/Guayaquil`).

**Idempotencia:** `POST /ventas` acepta la cabecera opcional `Idempotency-Key` (8 a 64 caracteres `A-Za-z0-9._-`). Si se reenvía la misma clave con la misma venta, devuelve la original (200, `Idempotent-Replayed: true`) y no vuelve a descontar stock; con otro contenido responde 422. El POS la genera solo.

**Anulación de ventas:** solo el dueño, con motivo obligatorio. La venta no se borra: queda `anulada` con quién, cuándo y por qué, y el stock vuelve con un movimiento `anulacion` en el kardex. No se puede anular dos veces.
- Frontend.
- Servicio de inferencia real con YOLO (sustituye a `MockInferencia`).

## Frontend (`frontend/`)

React 18 + Vite 5 + TypeScript. Requiere Node 18 o superior (probado con 20).

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 (con el backend en :8000)
npm run build    # comprueba tipos y genera dist/
```

En desarrollo, Vite reenvía `/api/*` al backend (`http://127.0.0.1:8000`), por eso no hace falta CORS.
Pantallas: login, vender (POS), ventas (el dueño anula), productos (el dueño crea y ajusta stock; kardex para todos),
clientes, proveedores y compras (el dueño crea) y recepciones
(foto, resultado de la inspección y decisión humana con motivo).

## Dataset y entrenamiento de YOLO (`ml/`)

Herramientas para verificar y dividir el dataset por artículo (sin fuga entre conjuntos), entrenar YOLOv8n y
comparar el resultado con los umbrales de la tesis. Empieza por [ml/GUIA_CAPTURA_Y_ETIQUETADO.md](ml/GUIA_CAPTURA_Y_ETIQUETADO.md).
`python -m pytest ml/tests -q` desde la raíz. Entrenar y evaluar no se han probado con Ultralytics real; falta el dataset.
