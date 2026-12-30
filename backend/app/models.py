"""Modelos de BD. Reflejan el ER del vault (Proyecto/18 Modelo de datos (ER)).

`decisiones` y `movimientos_stock` son de solo inserción: nunca se editan ni se
borran, porque son la auditoría y el kardex.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.enums import (
    ClaseDefecto,
    DecisionHumana,
    EstadoItem,
    EstadoServicio,
    EstadoVenta,
    NombreRol,
    Resultado,
    TipoMovimiento,
    Ubicacion,
)


def _enum(cls):
    """Enum guardado como texto (más fácil de migrar que un tipo nativo de PG)."""
    return Enum(cls, native_enum=False, length=30, values_callable=lambda e: [m.value for m in e])


def _ahora():
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Usuarios ----------------------------------------------------------------


class Rol(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[NombreRol] = mapped_column(_enum(NombreRol), unique=True)


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    usuario: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    rol_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


# --- Catálogo ----------------------------------------------------------------


class Categoria(Base):
    __tablename__ = "categorias"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), unique=True)


class Producto(Base):
    __tablename__ = "productos"
    __table_args__ = (
        CheckConstraint("stock_disponible >= 0", name="ck_producto_stock_no_negativo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    nombre: Mapped[str] = mapped_column(String(150))
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categorias.id"))
    # jardin, lavamanos, paso, otro
    tipo: Mapped[str | None] = mapped_column(String(20))
    precio_venta: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    costo: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    # True para grifería y cajas de clavos (por su cartón). Ver nota 18 del vault.
    requiere_inspeccion: Mapped[bool] = mapped_column(Boolean, default=False)
    # Cache: la fuente de verdad es `movimientos_stock`.
    stock_disponible: Mapped[int] = mapped_column(Integer, default=0)
    stock_minimo: Mapped[int] = mapped_column(Integer, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Proveedor(Base):
    __tablename__ = "proveedores"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150))
    contacto: Mapped[str | None] = mapped_column(String(150))


class Cliente(Base):
    __tablename__ = "clientes"
    # Con nombre explícito: una restricción sin nombre no se puede revertir en Alembic.
    __table_args__ = (UniqueConstraint("identificacion", name="uq_cliente_identificacion"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150))
    # Cédula o RUC. Único cuando existe (varios clientes sin identificación sí se permiten).
    identificacion: Mapped[str | None] = mapped_column(String(20))
    telefono: Mapped[str | None] = mapped_column(String(30))


# --- Ventas y compras --------------------------------------------------------


class Venta(Base):
    __tablename__ = "ventas"
    __table_args__ = (
        # Un mismo usuario no puede reutilizar una clave de idempotencia (varias ventas sin clave sí).
        UniqueConstraint("usuario_id", "clave_idempotencia", name="uq_venta_usuario_clave"),
        # Una venta anulada siempre dice cuándo y por qué; una completada no.
        CheckConstraint(
            "(estado = 'completada' AND anulada_en IS NULL AND motivo_anulacion IS NULL)"
            " OR (estado = 'anulada' AND anulada_en IS NOT NULL AND motivo_anulacion IS NOT NULL)",
            name="ck_venta_anulacion_coherente",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int | None] = mapped_column(ForeignKey("clientes.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = _ahora()
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    estado: Mapped[EstadoVenta] = mapped_column(
        _enum(EstadoVenta), default=EstadoVenta.COMPLETADA, server_default=EstadoVenta.COMPLETADA.value
    )
    anulada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anulada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", name="fk_ventas_anulada_por_usuarios")
    )
    motivo_anulacion: Mapped[str | None] = mapped_column(String(300))
    # Idempotencia: clave enviada por el cliente y huella (SHA-256) del contenido de la solicitud.
    clave_idempotencia: Mapped[str | None] = mapped_column(String(64))
    huella_solicitud: Mapped[str | None] = mapped_column(String(64))


class DetalleVenta(Base):
    __tablename__ = "detalle_ventas"
    __table_args__ = (CheckConstraint("cantidad > 0", name="ck_detalle_venta_cantidad"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    venta_id: Mapped[int] = mapped_column(ForeignKey("ventas.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Compra(Base):
    __tablename__ = "compras"

    id: Mapped[int] = mapped_column(primary_key=True)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = _ahora()
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    estado: Mapped[str] = mapped_column(String(20), default="abierta")


class DetalleCompra(Base):
    __tablename__ = "detalle_compras"
    __table_args__ = (CheckConstraint("cantidad > 0", name="ck_detalle_compra_cantidad"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    compra_id: Mapped[int] = mapped_column(ForeignKey("compras.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    costo_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2))


# --- Recepción e inspección --------------------------------------------------


class Recepcion(Base):
    __tablename__ = "recepciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    compra_id: Mapped[int | None] = mapped_column(ForeignKey("compras.id"))
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = _ahora()
    estado: Mapped[str] = mapped_column(String(20), default="abierta")


class RecepcionItem(Base):
    __tablename__ = "recepcion_items"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="ck_item_cantidad"),
        # Un mismo artículo físico no se registra dos veces en la misma recepción.
        # Si un lote_codigo se duplicara con distinto significado, la división
        # train/val/test "por lote" dejaría de evitar la fuga de datos.
        UniqueConstraint("recepcion_id", "lote_codigo", name="uq_item_recepcion_lote"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recepcion_id: Mapped[int] = mapped_column(ForeignKey("recepciones.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"))
    # ID del artículo físico o lote. Sirve para dividir train/val/test por
    # artículo y no por foto (anteproyecto, sección 7.4).
    lote_codigo: Mapped[str] = mapped_column(String(60), index=True)
    cantidad: Mapped[int] = mapped_column(Integer, default=1)
    estado: Mapped[EstadoItem] = mapped_column(_enum(EstadoItem), default=EstadoItem.PENDIENTE)


class Inspeccion(Base):
    __tablename__ = "inspecciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    recepcion_item_id: Mapped[int] = mapped_column(ForeignKey("recepcion_items.id"))
    imagen_ruta: Mapped[str | None] = mapped_column(String(300))
    modelo_version: Mapped[str] = mapped_column(String(60))
    umbral_confianza: Mapped[float] = mapped_column(Float)
    estado_servicio: Mapped[EstadoServicio] = mapped_column(_enum(EstadoServicio))
    resultado: Mapped[Resultado] = mapped_column(_enum(Resultado))
    latencia_ms: Mapped[int | None] = mapped_column(Integer)
    creada_en: Mapped[datetime] = _ahora()


class Deteccion(Base):
    __tablename__ = "detecciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    inspeccion_id: Mapped[int] = mapped_column(ForeignKey("inspecciones.id"))
    clase: Mapped[ClaseDefecto] = mapped_column(_enum(ClaseDefecto))
    confianza: Mapped[float] = mapped_column(Float)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    ancho: Mapped[float] = mapped_column(Float)
    alto: Mapped[float] = mapped_column(Float)


class Decision(Base):
    """Auditoría: quién decidió qué sobre cada inspección. Solo inserción."""

    __tablename__ = "decisiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    inspeccion_id: Mapped[int] = mapped_column(ForeignKey("inspecciones.id"))
    # Quien decidió. En `apto_auto` es el operador que ejecutó la inspección (para
    # saber quién fotografió); solo sería null en un proceso sin usuario.
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    decision: Mapped[DecisionHumana] = mapped_column(_enum(DecisionHumana))
    motivo: Mapped[str | None] = mapped_column(String(300))
    fecha: Mapped[datetime] = _ahora()


class MovimientoStock(Base):
    """Kardex. Solo inserción; `cantidad` lleva signo."""

    __tablename__ = "movimientos_stock"

    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    tipo: Mapped[TipoMovimiento] = mapped_column(_enum(TipoMovimiento))
    ubicacion: Mapped[Ubicacion] = mapped_column(_enum(Ubicacion))
    cantidad: Mapped[int] = mapped_column(Integer)
    ref_tipo: Mapped[str | None] = mapped_column(String(30))
    ref_id: Mapped[int | None] = mapped_column(Integer)
    # Obligatorio en ajustes manuales (carga inicial, merma, corrección).
    motivo: Mapped[str | None] = mapped_column(String(300))
    fecha: Mapped[datetime] = _ahora()


class Configuracion(Base):
    __tablename__ = "configuracion"

    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(String(300))
