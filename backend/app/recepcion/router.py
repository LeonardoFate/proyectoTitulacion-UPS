from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.deps import usuario_actual
from app.db import get_db
from app.inferencia.base import TAMANO_MAXIMO_IMAGEN, ServicioInferencia
from app.inferencia.proveedor import get_servicio_inferencia
from app.models import Inspeccion, Usuario
from app.recepcion import almacen, service
from app.recepcion.schemas import (
    DecisionCrear,
    ItemCrear,
    ItemDetalleOut,
    ItemOut,
    RecepcionCrear,
    RecepcionOut,
    ResultadoInspeccionOut,
)

# Todos los endpoints exigen sesión. Ambos roles (dueño y asistente) pueden
# operar la recepción: el anteproyecto los prevé a los dos como operadores.
router = APIRouter(prefix="/recepciones", tags=["recepcion"], dependencies=[Depends(usuario_actual)])
router_imagenes = APIRouter(prefix="/inspecciones", tags=["recepcion"], dependencies=[Depends(usuario_actual)])


@router.post("", response_model=RecepcionOut, status_code=201)
def crear_recepcion(
    datos: RecepcionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    recepcion = service.crear_recepcion(db, usuario, datos.proveedor_id, datos.compra_id)
    return service.recepcion_out(db, recepcion)


@router.get("", response_model=list[RecepcionOut])
def listar_recepciones(
    limite: int = Query(20, ge=1, le=100),
    desplazamiento: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return [service.recepcion_out(db, r) for r in service.listar_recepciones(db, limite, desplazamiento)]


@router.get("/{recepcion_id}", response_model=RecepcionOut)
def obtener_recepcion(recepcion_id: int, db: Session = Depends(get_db)):
    return service.recepcion_out(db, service._recepcion(db, recepcion_id))


@router.post("/{recepcion_id}/items", response_model=ItemOut, status_code=201)
def agregar_item(
    recepcion_id: int,
    datos: ItemCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    item = service.agregar_item(
        db, usuario, recepcion_id, datos.producto_id, datos.lote_codigo, datos.cantidad
    )
    return service.item_out(item)


@router.get("/{recepcion_id}/items/{item_id}", response_model=ItemDetalleOut)
def detalle_item(recepcion_id: int, item_id: int, db: Session = Depends(get_db)):
    """Vista de auditoría: todas las inspecciones, detecciones y decisiones del ítem."""
    return service.detalle_item(db, recepcion_id, item_id)


@router.post("/{recepcion_id}/items/{item_id}/inspeccion", response_model=ResultadoInspeccionOut)
def inspeccionar_item(
    recepcion_id: int,
    item_id: int,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
    servicio: ServicioInferencia = Depends(get_servicio_inferencia),
):
    # Se lee como máximo el tamaño permitido + 1 byte: una subida gigante no llena
    # la memoria. Si excede el máximo, la regla de decisión la trata como imagen inválida.
    imagen = archivo.file.read(TAMANO_MAXIMO_IMAGEN + 1)
    return service.inspeccionar_item(db, usuario, recepcion_id, item_id, imagen, servicio)


@router.post("/{recepcion_id}/items/{item_id}/decision", response_model=ItemOut)
def decidir_item(
    recepcion_id: int,
    item_id: int,
    datos: DecisionCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(usuario_actual),
):
    item = service.decidir_item(db, usuario, recepcion_id, item_id, datos.decision, datos.motivo)
    return service.item_out(item)


@router.post("/{recepcion_id}/cerrar", response_model=RecepcionOut)
def cerrar_recepcion(recepcion_id: int, db: Session = Depends(get_db)):
    return service.recepcion_out(db, service.cerrar_recepcion(db, recepcion_id))


@router_imagenes.get("/{inspeccion_id}/imagen")
def imagen_de_inspeccion(inspeccion_id: int, db: Session = Depends(get_db)):
    insp = db.get(Inspeccion, inspeccion_id)
    if insp is None or not insp.imagen_ruta:
        raise HTTPException(404, "La inspección no tiene imagen.")
    try:
        ruta = almacen.resolver(insp.imagen_ruta)
    except ValueError:
        raise HTTPException(404, "Imagen no disponible.") from None
    if not ruta.is_file():
        raise HTTPException(404, "Imagen no disponible.")
    return FileResponse(ruta)
