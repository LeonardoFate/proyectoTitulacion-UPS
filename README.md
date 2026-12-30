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

## Pendiente

- POS: ventas, compras, clientes.
- Frontend.
- Servicio de inferencia real con YOLO (sustituye a `MockInferencia`).
