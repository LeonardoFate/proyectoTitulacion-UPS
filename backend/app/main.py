from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.auth.router import router as auth_router
from app.recepcion.router import router as recepcion_router
from app.recepcion.router import router_imagenes
from app.catalogo.router import (
    router_categorias,
    router_clientes,
    router_productos,
    router_proveedores,
)
from app.compras.router import router as compras_router
from app.errores import ErrorNegocio
from app.ventas.router import router as ventas_router

app = FastAPI(title="Ferrejeff POS + inspección con YOLO", version="0.3.0")
app.include_router(auth_router)
app.include_router(recepcion_router)
app.include_router(router_imagenes)
app.include_router(router_categorias)
app.include_router(router_productos)
app.include_router(router_proveedores)
app.include_router(router_clientes)
app.include_router(ventas_router)
app.include_router(compras_router)


@app.exception_handler(ErrorNegocio)
async def _error_negocio(_: Request, exc: ErrorNegocio) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detalle})


@app.get("/health")
def health() -> dict[str, str]:
    return {"estado": "ok"}
