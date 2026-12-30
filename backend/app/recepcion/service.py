"""Lógica de negocio de la recepción de mercadería.

Cada operación es una transacción: el cambio de estado del ítem, la inspección,
las detecciones, la decisión y los movimientos de stock se guardan juntos o no
se guarda nada. Las filas de ítem se bloquean (`FOR UPDATE`) al operar sobre
ellas para que dos operadores no puedan decidir el mismo ítem a la vez y
duplicar movimientos de stock.
"""

from __future__ import annotations

import math
import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.enums import (
    ClaseDefecto,
    DecisionHumana,
    EstadoItem,
    EstadoServicio,
    Resultado,
)
from app.inferencia.base import ServicioInferencia
from app.inspeccion.servicio import inspeccionar
from app.inventario.stock import mover_item
from app.models import (
    Configuracion,
    Decision,
    Deteccion,
    Inspeccion,
    Producto,
    Proveedor,
    Compra,
    Recepcion,
    RecepcionItem,
    Usuario,
)
from app.recepcion import almacen
from app.recepcion.schemas import (
    DecisionOut,
    InspeccionOut,
    ItemDetalleOut,
    ItemOut,
    RecepcionOut,
    ResultadoInspeccionOut,
)

_ESTADOS_QUE_ESPERAN_HUMANO = (EstadoItem.EN_ALERTA, EstadoItem.PENDIENTE_MANUAL)
_ESTADOS_SIN_RESOLVER = (EstadoItem.PENDIENTE, *_ESTADOS_QUE_ESPERAN_HUMANO)
_ESTADO_POR_RESULTADO = {
    Resultado.APTO: EstadoItem.APTO,
    Resultado.ALERTA: EstadoItem.EN_ALERTA,
    Resultado.PENDIENTE: EstadoItem.PENDIENTE_MANUAL,
}
_CLASES = {c.value for c in ClaseDefecto}


class ErrorNegocio(Exception):
    """Error de regla de negocio; el router lo convierte en respuesta HTTP."""

    def __init__(self, status_code: int, detalle: str) -> None:
        super().__init__(detalle)
        self.status_code = status_code
        self.detalle = detalle


# --- Utilidades ----------------------------------------------------------------


def umbral_actual(db: Session) -> float:
    """Umbral de confianza: tabla `configuracion`, y si no está, el valor del entorno."""
    fila = db.get(Configuracion, "umbral_confianza")
    if fila is None:
        return settings.umbral_confianza
    try:
        return float(fila.valor)
    except ValueError:
        raise ErrorNegocio(500, "El umbral de confianza configurado no es un número.") from None


def _recepcion(db: Session, recepcion_id: int) -> Recepcion:
    recepcion = db.get(Recepcion, recepcion_id)
    if recepcion is None:
        raise ErrorNegocio(404, "Recepción no encontrada.")
    return recepcion


def _recepcion_abierta(db: Session, recepcion_id: int) -> Recepcion:
    recepcion = _recepcion(db, recepcion_id)
    if recepcion.estado != "abierta":
        raise ErrorNegocio(409, "La recepción está cerrada.")
    return recepcion


def _item(db: Session, recepcion_id: int, item_id: int, *, bloquear: bool = False) -> RecepcionItem:
    consulta = select(RecepcionItem).where(
        RecepcionItem.id == item_id, RecepcionItem.recepcion_id == recepcion_id
    )
    if bloquear:
        consulta = consulta.with_for_update()
    item = db.scalar(consulta)
    if item is None:
        raise ErrorNegocio(404, "Ítem no encontrado en esta recepción.")
    return item


def _deteccion_guardable(d) -> bool:
    # Se guardan solo las detecciones bien formadas. Si el modelo devolvió basura
    # la inspección queda "pendiente" y la basura no entra a la BD.
    return d.clase in _CLASES and not math.isnan(d.confianza) and 0.0 <= d.confianza <= 1.0


# --- Salidas -------------------------------------------------------------------


def item_out(item: RecepcionItem) -> ItemOut:
    return ItemOut(
        id=item.id,
        recepcion_id=item.recepcion_id,
        producto_id=item.producto_id,
        lote_codigo=item.lote_codigo,
        cantidad=item.cantidad,
        estado=item.estado,
        requiere_aprobacion_humana=item.estado in _ESTADOS_QUE_ESPERAN_HUMANO,
    )


def inspeccion_out(db: Session, insp: Inspeccion) -> InspeccionOut:
    detecciones = db.scalars(select(Deteccion).where(Deteccion.inspeccion_id == insp.id)).all()
    return InspeccionOut.model_validate(
        {
            "id": insp.id,
            "imagen_ruta": insp.imagen_ruta,
            "modelo_version": insp.modelo_version,
            "umbral_confianza": insp.umbral_confianza,
            "estado_servicio": insp.estado_servicio,
            "resultado": insp.resultado,
            "latencia_ms": insp.latencia_ms,
            "creada_en": insp.creada_en,
            "detecciones": detecciones,
        }
    )


def recepcion_out(db: Session, recepcion: Recepcion) -> RecepcionOut:
    items = db.scalars(
        select(RecepcionItem).where(RecepcionItem.recepcion_id == recepcion.id).order_by(RecepcionItem.id)
    ).all()
    return RecepcionOut(
        id=recepcion.id,
        compra_id=recepcion.compra_id,
        proveedor_id=recepcion.proveedor_id,
        usuario_id=recepcion.usuario_id,
        fecha=recepcion.fecha,
        estado=recepcion.estado,
        items=[item_out(i) for i in items],
    )


def detalle_item(db: Session, recepcion_id: int, item_id: int) -> ItemDetalleOut:
    item = _item(db, recepcion_id, item_id)
    inspecciones = db.scalars(
        select(Inspeccion).where(Inspeccion.recepcion_item_id == item.id).order_by(Inspeccion.id)
    ).all()
    ids = [i.id for i in inspecciones]
    decisiones = (
        db.scalars(select(Decision).where(Decision.inspeccion_id.in_(ids)).order_by(Decision.id)).all()
        if ids
        else []
    )
    base = item_out(item)
    return ItemDetalleOut(
        **base.model_dump(),
        inspecciones=[inspeccion_out(db, i) for i in inspecciones],
        decisiones=[DecisionOut.model_validate(d) for d in decisiones],
    )


def listar_recepciones(db: Session, limite: int, desplazamiento: int) -> list[Recepcion]:
    return list(
        db.scalars(select(Recepcion).order_by(Recepcion.id.desc()).limit(limite).offset(desplazamiento))
    )


# --- Operaciones ---------------------------------------------------------------


def crear_recepcion(
    db: Session, usuario: Usuario, proveedor_id: int, compra_id: int | None
) -> Recepcion:
    if db.get(Proveedor, proveedor_id) is None:
        raise ErrorNegocio(404, "Proveedor no encontrado.")
    if compra_id is not None and db.get(Compra, compra_id) is None:
        raise ErrorNegocio(404, "Compra no encontrada.")
    recepcion = Recepcion(proveedor_id=proveedor_id, compra_id=compra_id, usuario_id=usuario.id)
    db.add(recepcion)
    db.commit()
    return recepcion


def agregar_item(
    db: Session,
    usuario: Usuario,
    recepcion_id: int,
    producto_id: int,
    lote_codigo: str,
    cantidad: int,
) -> RecepcionItem:
    _recepcion_abierta(db, recepcion_id)
    producto = db.get(Producto, producto_id)
    if producto is None or not producto.activo:
        raise ErrorNegocio(404, "Producto no encontrado o inactivo.")

    item = RecepcionItem(
        recepcion_id=recepcion_id,
        producto_id=producto.id,
        lote_codigo=lote_codigo,
        cantidad=cantidad,
        estado=EstadoItem.PENDIENTE,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ErrorNegocio(409, "Ese lote_codigo ya existe en esta recepción.") from None

    if not producto.requiere_inspeccion:
        # No pasa por el modelo: entra directo, pero se deja constancia igual
        # (inspección + decisión) para que la auditoría sea uniforme.
        insp = Inspeccion(
            recepcion_item_id=item.id,
            imagen_ruta=None,
            modelo_version="sin-inspeccion",
            umbral_confianza=umbral_actual(db),
            estado_servicio=EstadoServicio.OK,
            resultado=Resultado.APTO,
            latencia_ms=0,
        )
        db.add(insp)
        db.flush()
        db.add(
            Decision(
                inspeccion_id=insp.id,
                usuario_id=usuario.id,
                decision=DecisionHumana.APTO_AUTO,
                motivo="El producto no requiere inspección con IA.",
            )
        )
        mover_item(db, item, producto, EstadoItem.APTO, usuario.id)
    db.commit()
    return item


def inspeccionar_item(
    db: Session,
    usuario: Usuario,
    recepcion_id: int,
    item_id: int,
    imagen: bytes,
    servicio: ServicioInferencia,
) -> ResultadoInspeccionOut:
    _recepcion_abierta(db, recepcion_id)
    item = _item(db, recepcion_id, item_id, bloquear=True)
    # Un ítem en alerta NO se puede volver a fotografiar: así no se puede repetir
    # la foto hasta que salga "apto" y saltarse la aprobación humana de un defecto.
    # Sí se permite repetir si quedó pendiente (servicio caído o foto inválida).
    if item.estado not in (EstadoItem.PENDIENTE, EstadoItem.PENDIENTE_MANUAL):
        raise ErrorNegocio(
            409, f"El ítem está en estado '{item.estado.value}' y no admite una nueva inspección."
        )
    producto = db.get(Producto, item.producto_id)

    try:
        umbral = umbral_actual(db)
        t0 = time.perf_counter()
        resultado = inspeccionar(
            imagen=imagen,
            servicio=servicio,
            requiere_inspeccion=producto.requiere_inspeccion,
            umbral=umbral,
        )
    except ValueError as exc:  # umbral fuera de (0, 1]
        raise ErrorNegocio(500, f"Umbral de confianza inválido: {exc}") from None
    latencia_ms = int((time.perf_counter() - t0) * 1000)

    # Solo se guarda una imagen que pasó la validación: lo inválido no se archiva.
    ruta = None
    if producto.requiere_inspeccion and resultado.estado_servicio is not EstadoServicio.IMAGEN_INVALIDA:
        ruta = almacen.guardar(recepcion_id, item.id, imagen)

    decision = resultado.decision
    try:
        insp = Inspeccion(
            recepcion_item_id=item.id,
            imagen_ruta=ruta,
            modelo_version=servicio.version if producto.requiere_inspeccion else "sin-inspeccion",
            umbral_confianza=umbral,
            estado_servicio=resultado.estado_servicio,
            resultado=decision.resultado,
            latencia_ms=latencia_ms,
        )
        db.add(insp)
        db.flush()
        for d in resultado.detecciones:
            if _deteccion_guardable(d):
                db.add(
                    Deteccion(
                        inspeccion_id=insp.id,
                        clase=ClaseDefecto(d.clase),
                        confianza=d.confianza,
                        x=d.x,
                        y=d.y,
                        ancho=d.ancho,
                        alto=d.alto,
                    )
                )
        if decision.resultado is Resultado.APTO:
            db.add(
                Decision(
                    inspeccion_id=insp.id,
                    usuario_id=usuario.id,
                    decision=DecisionHumana.APTO_AUTO,
                    motivo=decision.motivo,
                )
            )
        mover_item(db, item, producto, _ESTADO_POR_RESULTADO[decision.resultado], usuario.id)
        db.commit()
    except Exception:
        db.rollback()
        almacen.borrar(ruta)  # no dejar imágenes huérfanas si la transacción falló
        raise

    return ResultadoInspeccionOut(
        item=item_out(item),
        inspeccion=inspeccion_out(db, insp),
        motivo=decision.motivo,
        requiere_aprobacion_humana=decision.requiere_aprobacion_humana,
    )


def decidir_item(
    db: Session,
    usuario: Usuario,
    recepcion_id: int,
    item_id: int,
    decision: str,
    motivo: str,
) -> RecepcionItem:
    _recepcion_abierta(db, recepcion_id)
    item = _item(db, recepcion_id, item_id, bloquear=True)
    if item.estado not in _ESTADOS_QUE_ESPERAN_HUMANO:
        raise ErrorNegocio(
            409, f"El ítem está en estado '{item.estado.value}': no espera una decisión humana."
        )
    ultima = db.scalar(
        select(Inspeccion).where(Inspeccion.recepcion_item_id == item.id).order_by(Inspeccion.id.desc())
    )
    if ultima is None:  # no debería ocurrir: el estado viene de una inspección
        raise ErrorNegocio(409, "El ítem no tiene inspección registrada.")

    aceptar = decision == "aceptar"
    db.add(
        Decision(
            inspeccion_id=ultima.id,
            usuario_id=usuario.id,
            decision=DecisionHumana.ACEPTAR if aceptar else DecisionHumana.RECHAZAR,
            motivo=motivo,
        )
    )
    producto = db.get(Producto, item.producto_id)
    mover_item(db, item, producto, EstadoItem.ACEPTADO if aceptar else EstadoItem.RECHAZADO, usuario.id)
    db.commit()
    return item


def cerrar_recepcion(db: Session, recepcion_id: int) -> Recepcion:
    recepcion = _recepcion_abierta(db, recepcion_id)
    estados = db.scalars(
        select(RecepcionItem.estado).where(RecepcionItem.recepcion_id == recepcion_id)
    ).all()
    if not estados:
        raise ErrorNegocio(409, "No se puede cerrar una recepción sin ítems.")
    pendientes = sum(1 for e in estados if e in _ESTADOS_SIN_RESOLVER)
    if pendientes:
        raise ErrorNegocio(409, f"Hay {pendientes} ítem(s) sin resolver (pendientes, en alerta o por inspección manual).")
    recepcion.estado = "cerrada"
    db.commit()
    return recepcion
