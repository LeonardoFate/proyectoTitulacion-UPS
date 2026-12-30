from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.auth.router import router as auth_router
from app.recepcion.router import router as recepcion_router
from app.recepcion.router import router_imagenes
from app.recepcion.service import ErrorNegocio

app = FastAPI(title="Ferrejeff POS + inspección con YOLO", version="0.2.0")
app.include_router(auth_router)
app.include_router(recepcion_router)
app.include_router(router_imagenes)


@app.exception_handler(ErrorNegocio)
async def _error_negocio(_: Request, exc: ErrorNegocio) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detalle})


@app.get("/health")
def health() -> dict[str, str]:
    return {"estado": "ok"}
