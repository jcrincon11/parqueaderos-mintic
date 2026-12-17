"""Control de ingreso diario por QR: catálogo físico de plazas, reloj y ocupación del día.

Las horas siempre las pone el servidor (`now_utc`, único punto de reloj; las pruebas lo parchean).
Se guarda en UTC y el «día» de negocio es el de Colombia (UTC−5 fijo, sin horario de verano).
"""
import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .layout import DOUBLE_CAR_SLOTS, LAYOUTS, Category
from .models import GateEntry, ParkingSlot, Period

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


def catalog(db: Session | None = None) -> dict[str, dict[int, int]]:
    """Categoría → {número de plaza: capacidad}. Planta física fija de la plantilla.

    Con `db`, una plaza a la que el administrador le agregó cupos en la asignación del mes en curso
    («+1 cupo») sube a esa capacidad. Nunca baja de la planta física.
    """
    out: dict[str, dict[int, int]] = {}
    for lay in LAYOUTS:
        cap = {n: (2 if lay.category == Category.CARRO and n in DOUBLE_CAR_SLOTS else 1)
               for n in lay.expected_numbers}
        out.setdefault(lay.category.value, {}).update(cap)
    if db is not None:
        today = today_bogota()
        period = db.scalar(select(Period).where(Period.year == today.year, Period.month == today.month))
        if period:
            rows = db.execute(select(ParkingSlot.category, ParkingSlot.slot_number, func.count())
                              .where(ParkingSlot.period_id == period.id, ParkingSlot.slot_number.is_not(None))
                              .group_by(ParkingSlot.category, ParkingSlot.slot_number)).all()
            for category, number, count in rows:
                caps = out.get(category)
                if caps is not None and number in caps and count > caps[number]:
                    caps[number] = count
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


def entry_warnings(db: Session, e: GateEntry) -> list[str]:
    """Avisos para el celador antes de confirmar. Nunca bloquean."""
    inside = [o for o in occupied_today(db) if o.id != e.id]
    out: list[str] = []
    if e.category != "OFICIAL" and e.plaza is not None:
        cap = catalog(db).get(e.category, {}).get(e.plaza, 1)
        here = [o for o in inside if o.category == e.category and o.plaza == e.plaza]
        if len(here) >= cap:
            out.append(f"Plaza {e.plaza} ocupada por {' / '.join(o.nombre for o in here)}")
    mine = set((e.plate_norm or "").split(",")) - {""}
    for o in inside:
        shared = mine & set((o.plate_norm or "").split(","))
        if shared:
            where = f"plaza {o.plaza}" if o.plaza is not None else o.category.lower()
            out.append(f"La placa {sorted(shared)[0]} ya está dentro ({where})")
    return out


_DAY_FIELD = {0: "day_mon", 1: "day_tue", 2: "day_wed", 3: "day_thu", 4: "day_fri"}


def assigned_today(db: Session, category: str, plaza: int | None) -> str | None:
    """Titular de la plaza según la asignación mensual del mes calendario en curso. Solo informativo."""
    if category == "OFICIAL" or plaza is None:
        return None
    today = today_bogota()
    day_field = _DAY_FIELD.get(today.weekday())
    if day_field is None:   # sábado y domingo no hay asignación
        return None
    period = db.scalar(select(Period).where(Period.year == today.year, Period.month == today.month))
    if not period:
        return None
    slots = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period.id,
                                                 ParkingSlot.category == category,
                                                 ParkingSlot.slot_number == plaza)
                       .order_by(ParkingSlot.slot_index)).all()
    names = [s.nombre for s in slots if s.nombre
             and (category != Category.PATINETA.value or getattr(s, day_field))]
    return " / ".join(names) or None
