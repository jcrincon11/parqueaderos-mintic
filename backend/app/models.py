from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class MacroArea(Base):
    __tablename__ = "macro_areas"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    # código público del enlace: "<slug>-<hex>". Se regenera si se filtra.
    access_code: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    token_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Period(Base):
    __tablename__ = "periods"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)   # "Diciembre 2026"
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)  # el que ven los enlaces
    bici_note: Mapped[str | None] = mapped_column(Text)               # texto de BICICLETAS!H3
    source: Mapped[str] = mapped_column(String(40))                   # "template" | "clone:<id>"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    slots: Mapped[list["ParkingSlot"]] = relationship(back_populates="period", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("year", "month"),)


class ParkingSlot(Base):
    """Un cupo = una fila exacta del Excel en un periodo."""
    __tablename__ = "parking_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id", ondelete="CASCADE"), index=True)
    macro_area_id: Mapped[int | None] = mapped_column(ForeignKey("macro_areas.id", ondelete="SET NULL"), index=True)

    # Coordenada exacta (inmutable)
    sheet_name: Mapped[str] = mapped_column(String(60))
    excel_row: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(20), index=True)    # CARRO|MOTO|PATINETA|BICICLETA
    slot_number: Mapped[int | None] = mapped_column(Integer)         # None en MOTOS filas 56-58
    slot_index: Mapped[int] = mapped_column(Integer, default=1)      # sub-cupo 1/2 en plazas dobles
    is_double: Mapped[bool] = mapped_column(Boolean, default=False)

    # Solo admin
    area_label: Mapped[str | None] = mapped_column(Text)             # texto original columna de área
    is_sorteo: Mapped[bool] = mapped_column(Boolean, default=False)  # etiqueta SORTEO / relleno verde
    is_fixed: Mapped[bool] = mapped_column(Boolean, default=False)   # discapacitados, visitantes...

    # Editables por el enlace del área (según categoría)
    placa: Mapped[str | None] = mapped_column(Text)
    plates_norm: Mapped[str | None] = mapped_column(Text, index=True)  # "ABC123,XYZ789" para duplicados
    cargo: Mapped[str | None] = mapped_column(Text)
    dependencia: Mapped[str | None] = mapped_column(Text)
    nombre: Mapped[str | None] = mapped_column(Text)
    observaciones: Mapped[str | None] = mapped_column(Text)
    day_mon: Mapped[str | None] = mapped_column(String(8))
    day_tue: Mapped[str | None] = mapped_column(String(8))
    day_wed: Mapped[str | None] = mapped_column(String(8))
    day_thu: Mapped[str | None] = mapped_column(String(8))
    day_fri: Mapped[str | None] = mapped_column(String(8))

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    period: Mapped[Period] = relationship(back_populates="slots")
    macro_area: Mapped[MacroArea | None] = relationship()

    __table_args__ = (
        UniqueConstraint("period_id", "sheet_name", "excel_row", name="uq_slot_coord"),
        Index("ix_slot_period_area", "period_id", "macro_area_id"),
    )


class User(Base):
    """Usuario del panel. Roles: admin | editor | consulta.

    El rol `enlace_dependencia` no es un usuario: lo representa el enlace tokenizado de
    cada macro-área (MacroArea.access_code), que solo da acceso a sus plazas.
    """
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)   # siempre en minúsculas
    name: Mapped[str | None] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str | None] = mapped_column(String(100))   # None hasta activar la cuenta
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # invitación / restablecimiento: solo se guarda el SHA-256 del token
    invite_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_version: Mapped[int] = mapped_column(Integer, default=0)   # invalida sesiones al cambiar clave/rol
    # True mientras use la contraseña temporal generada por el administrador
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_id: Mapped[int | None] = mapped_column(ForeignKey("periods.id", ondelete="CASCADE"), index=True)
    slot_id: Mapped[int | None] = mapped_column(ForeignKey("parking_slots.id", ondelete="SET NULL"))
    actor: Mapped[str] = mapped_column(String(120))      # "admin" | "area:viceministerio-ctv"
    action: Mapped[str] = mapped_column(String(40))      # update_slot | create_period | regen_token ...
    slot_ref: Mapped[str | None] = mapped_column(String(80))  # "VEHICULOS!F12 (Plaza 11 - Cupo 1)"
    field: Mapped[str | None] = mapped_column(String(40))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AreaSubmission(Base):
    """Envío («Subir lo diligenciado») de una macro-área para un periodo. Uno por área y periodo;
    los reenvíos actualizan la fecha y el resumen."""
    __tablename__ = "area_submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id", ondelete="CASCADE"), index=True)
    macro_area_id: Mapped[int] = mapped_column(ForeignKey("macro_areas.id", ondelete="CASCADE"))
    first_submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    filled: Mapped[int] = mapped_column(Integer, default=0)
    empty: Mapped[int] = mapped_column(Integer, default=0)
    times: Mapped[int] = mapped_column(Integer, default=1)

    macro_area: Mapped[MacroArea] = relationship()
    __table_args__ = (UniqueConstraint("period_id", "macro_area_id", name="uq_submission_area"),)


class GateEntry(Base):
    """Un ingreso al parqueadero registrado por QR (o por la portería). El id es el folio del ticket.

    Estados: PENDIENTE (espera confirmación del celador; nunca vence) · DENTRO · LIBERADO · RECHAZADO.
    `released_at` es la hora de salida: la registra el propio usuario al volver a escanear el QR
    (`/entries/by-ticket/{code}/exit`) o el celador con «Liberar».
    """
    __tablename__ = "gate_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(20))              # CARRO|MOTO|BICICLETA|PATINETA|OFICIAL
    plaza: Mapped[int | None] = mapped_column(Integer)
    placa: Mapped[str | None] = mapped_column(String(60))
    plate_norm: Mapped[str | None] = mapped_column(String(120), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    documento: Mapped[str | None] = mapped_column(String(20))      # opcional; nunca se expone públicamente
    dependencia: Mapped[str | None] = mapped_column(String(120))
    tipo_persona: Mapped[str] = mapped_column(String(20))          # FUNCIONARIO|CONTRATISTA|VISITANTE
    conductor: Mapped[str | None] = mapped_column(String(120))     # solo OFICIAL
    con_directivo: Mapped[str | None] = mapped_column(String(20))  # solo OFICIAL: CON|SIN|UNP|PARTICULAR
    status: Mapped[str] = mapped_column(String(20), default="PENDIENTE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    entry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))   # hora del servidor al registrar
    entry_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entry_confirmed_by: Mapped[str | None] = mapped_column(String(80))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ticket_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)              # día Colombia del registro
    ip: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (Index("ix_gate_day_status", "work_date", "status"),)
