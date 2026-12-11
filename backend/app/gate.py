"""Control de ingreso diario por QR: catálogo físico de plazas, reloj y ocupación del día.

Las horas siempre las pone el servidor (`now_utc`, único punto de reloj; las pruebas lo parchean).
Se guarda en UTC y el «día» de negocio es el de Colombia (UTC−5 fijo, sin horario de verano).
"""
import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .layout import DOUBLE_CAR_SLOTS, LAYOUTS, Category
from .models import GateEntry

BOGOTA = timezone(timedelta(hours=-5), "COT")
CATEGORIES = ("CARRO", "MOTO", "BICICLETA", "PATINETA", "OFICIAL")
STATUSES = ("PENDIENTE", "DENTRO", "LIBERADO", "RECHAZADO")
TIPOS_PERSONA = ("FUNCIONARIO", "CONTRATISTA", "VISITANTE")
CON_DIRECTIVO = ("CON", "SIN", "UNP", "PARTICULAR")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_work_date(dt_utc: datetime) -> date:
    if dt_utc.tzinfo is None:   # SQLite devuelve fechas sin zona
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    return dt_utc.astimezone(BOGOTA).date()


def today_bogota() -> date:
    return to_work_date(now_utc())


def catalog() -> dict[str, dict[int, int]]:
    """Categoría → {número de plaza: capacidad}. Planta física fija de la plantilla (no depende del periodo)."""
    out: dict[str, dict[int, int]] = {}
    for lay in LAYOUTS:
        cap = {n: (2 if lay.category == Category.CARRO and n in DOUBLE_CAR_SLOTS else 1)
               for n in lay.expected_numbers}
        out.setdefault(lay.category.value, {}).update(cap)
    return out


def occupied_today(db: Session) -> list[GateEntry]:
    """Lo que está DENTRO hoy. Lo DENTRO de días anteriores se considera liberado a medianoche."""
    return list(db.scalars(select(GateEntry).where(GateEntry.status == "DENTRO",
                                                   GateEntry.work_date == today_bogota())
                           .order_by(GateEntry.category, GateEntry.plaza, GateEntry.id)))


def plaza_occupants(db: Session, category: str, plaza: int) -> list[GateEntry]:
    return [e for e in occupied_today(db) if e.category == category and e.plaza == plaza]


def new_ticket_code() -> str:
    return secrets.token_urlsafe(9)[:12]
