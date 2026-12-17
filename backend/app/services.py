from datetime import datetime, timezone
import secrets
from collections import defaultdict
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .excel_import import read_template
from .layout import AREA_EDITABLE, BICI_NOTE_TEMPLATE, DAY_FIELDS, Category
from .models import AreaSubmission, AuditLog, MacroArea, ParkingSlot, Period
from .normalize import MACRO_AREAS, clean_text, extract_plates, normalize_plate_input

MONTHS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
          "Septiembre", "Octubre", "Noviembre", "Diciembre"]

SLOT_DATA_FIELDS = ("placa", "cargo", "dependencia", "nombre", "observaciones") + DAY_FIELDS
ADMIN_FIELDS = SLOT_DATA_FIELDS + ("area_label", "is_sorteo", "is_fixed", "macro_area_id")


def new_access_code(slug: str) -> str:
    return f"{slug}-{secrets.token_hex(6)}"


def seed_macro_areas(db: Session):
    existing = {a.slug for a in db.scalars(select(MacroArea))}
    for slug, name in MACRO_AREAS:
        if slug not in existing:
            db.add(MacroArea(slug=slug, name=name, access_code=new_access_code(slug)))
    db.commit()


def slot_ref(s: ParkingSlot) -> str:
    sheet = s.sheet_name.strip()
    if s.slot_number is None:
        return f"{sheet} fila {s.excel_row} (sin N°)"
    label = f"Plaza {s.slot_number}"
    if s.is_double:
        label += f" - Cupo {s.slot_index}"
    return f"{sheet} fila {s.excel_row} ({label})"


def audit(db: Session, actor: str, action: str, period_id=None, slot: ParkingSlot | None = None,
          field=None, old=None, new=None, ip=None):
    db.add(AuditLog(actor=actor, action=action, period_id=period_id,
                    slot_id=slot.id if slot else None, slot_ref=slot_ref(slot) if slot else None,
                    field=field, old_value=None if old is None else str(old),
                    new_value=None if new is None else str(new), ip=ip))


# --- Periodos ---------------------------------------------------------------
def period_name(year: int, month: int) -> str:
    return f"{MONTHS[month - 1]} {year}"


def create_period_from_template(db: Session, year: int, month: int, template: Path, actor="admin") -> Period:
    res = read_template(template)
    areas = {a.slug: a.id for a in db.scalars(select(MacroArea))}
    p = Period(name=period_name(year, month), year=year, month=month, is_open=True,
               bici_note=res.bici_note, source="template")
    db.add(p)
    db.flush()
    for r in res.slots:
        d = r.as_dict()
        slug = d.pop("macro_area_slug")
        s = ParkingSlot(period_id=p.id, macro_area_id=areas.get(slug) if slug else None, **d)
        s.plates_norm = ",".join(extract_plates(s.placa)) or None
        db.add(s)
    audit(db, actor, "create_period", p.id, new=f"{p.name} desde plantilla ({len(res.slots)} cupos)")
    return p


# Datos de persona/vehículo que se vacían de los cupos de sorteo al clonar con "limpiar sorteo".
# Se conservan N°, macro-área, texto de área, la marca de sorteo y la etiqueta SORTEO del cargo (carros).
SORTEO_CLEAR_FIELDS = ("placa", "plates_norm", "dependencia", "nombre", "observaciones") + DAY_FIELDS


def clone_period(db: Session, source: Period, year: int, month: int, actor="admin",
                 clear_sorteo: bool = False) -> Period:
    p = Period(name=period_name(year, month), year=year, month=month, is_open=True,
               bici_note=source.bici_note, source=f"clone:{source.id}")
    db.add(p)
    db.flush()
    cols = [c.key for c in ParkingSlot.__table__.columns if c.key not in ("id", "period_id", "updated_at")]
    cleared = 0
    for s in source.slots:
        data = {c: getattr(s, c) for c in cols}
        if clear_sorteo and s.is_sorteo and not s.is_fixed:
            for f in SORTEO_CLEAR_FIELDS:
                data[f] = None
            if s.category != Category.CARRO:
                data["cargo"] = None
            cleared += 1
        db.add(ParkingSlot(period_id=p.id, **data))
    note = f" (sorteo limpiado: {cleared} cupos)" if clear_sorteo else ""
    audit(db, actor, "create_period", p.id, new=f"{p.name} clonado de {source.name}{note}")
    return p


def set_active(db: Session, period: Period):
    db.execute(update(Period).values(is_active=False))
    period.is_active = True


# --- Edición de cupos -------------------------------------------------------
class EditError(ValueError):
    pass


def _normalize_value(field: str, value):
    if field == "placa":
        return normalize_plate_input(value)
    if field in DAY_FIELDS:
        v = clean_text(value)
        if v is None:
            return None
        v = v.upper()
        if v not in ("1", "DISP"):
            raise EditError(f"{field}: solo se permite '1' o 'DISP'")
        return v
    if field in ("is_sorteo", "is_fixed"):
        return bool(value)
    if field == "macro_area_id":
        return value
    return clean_text(value)


def area_editable_fields(slot: ParkingSlot) -> tuple[str, ...]:
    fields = AREA_EDITABLE[Category(slot.category)]
    if slot.category == Category.CARRO and slot.is_sorteo:
        fields = tuple(f for f in fields if f != "cargo")  # la etiqueta SORTEO es de solo lectura
    return fields


def apply_slot_changes(db: Session, slot: ParkingSlot, changes: dict, actor: str, allowed: tuple[str, ...],
                       ip: str | None = None) -> list[str]:
    forbidden = set(changes) - set(allowed)
    if forbidden:
        raise EditError(f"Campos no editables: {', '.join(sorted(forbidden))}")
    changed = []
    for field, raw in changes.items():
        new = _normalize_value(field, raw)
        old = getattr(slot, field)
        if old == new:
            continue
        setattr(slot, field, new)
        audit(db, actor, "update_slot", slot.period_id, slot, field, old, new, ip)
        changed.append(field)
        if field == "placa":
            slot.plates_norm = ",".join(extract_plates(new)) or None
        if field == "is_sorteo" and slot.category == Category.CARRO:
            # en VEHICULOS la etiqueta SORTEO vive en la columna D (CARGO)
            target = "SORTEO" if new else None
            if slot.cargo != target and (new or (slot.cargo or "").upper() == "SORTEO"):
                audit(db, actor, "update_slot", slot.period_id, slot, "cargo", slot.cargo, target, ip)
                slot.cargo = target
    return changed


def release_slot(db: Session, slot: ParkingSlot, actor: str, ip: str | None = None) -> list[str]:
    """Libera el cupo (funcionario retirado): vacía datos de persona y vehículo.

    Nunca toca N°, macro-área, SORTEO ni la etiqueta SORTEO del cargo en carros de sorteo.
    """
    fields = area_editable_fields(slot)
    changes = {f: None for f in fields if getattr(slot, f) is not None}
    changed = apply_slot_changes(db, slot, changes, actor, fields, ip)
    if changed:
        audit(db, actor, "release_slot", slot.period_id, slot, new="cupo liberado", ip=ip)
    return changed


# --- Cupos compartidos (como la plaza 32) --------------------------------------
def plaza_siblings(db: Session, slot: ParkingSlot) -> list[ParkingSlot]:
    """Todos los cupos de la misma plaza física en el periodo, en orden de sub-cupo."""
    return list(db.scalars(select(ParkingSlot).where(
        ParkingSlot.period_id == slot.period_id, ParkingSlot.category == slot.category,
        ParkingSlot.slot_number == slot.slot_number).order_by(ParkingSlot.slot_index, ParkingSlot.excel_row)))


def add_shared_cupo(db: Session, slot: ParkingSlot, actor: str, ip: str | None = None) -> ParkingSlot:
    """Agrega un cupo más a la plaza: la plaza queda compartida (Cupo 1, Cupo 2, …).

    El nuevo cupo hereda la macro-área y el texto de área; nace vacío, sin sorteo y sin fijar.
    `excel_row` es solo una coordenada única: se toma la siguiente libre de la hoja.
    """
    if slot.slot_number is None:
        raise EditError("Esta fila no tiene número de plaza")
    siblings = plaza_siblings(db, slot)
    last_row = db.scalar(select(ParkingSlot.excel_row).where(
        ParkingSlot.period_id == slot.period_id, ParkingSlot.sheet_name == slot.sheet_name)
        .order_by(ParkingSlot.excel_row.desc()).limit(1)) or slot.excel_row
    for i, s in enumerate(siblings, start=1):
        s.slot_index, s.is_double = i, True
    new = ParkingSlot(period_id=slot.period_id, macro_area_id=slot.macro_area_id, sheet_name=slot.sheet_name,
                      excel_row=last_row + 1, category=slot.category, slot_number=slot.slot_number,
                      slot_index=len(siblings) + 1, is_double=True, area_label=slot.area_label)
    db.add(new)
    db.flush()
    audit(db, actor, "add_cupo", slot.period_id, new, new=f"plaza {slot.slot_number} con {len(siblings) + 1} cupos", ip=ip)
    return new


def remove_shared_cupo(db: Session, slot: ParkingSlot, actor: str, ip: str | None = None) -> list[ParkingSlot]:
    """Quita un cupo de una plaza compartida. Solo si está vacío; devuelve los cupos que quedan."""
    siblings = plaza_siblings(db, slot)
    if len(siblings) < 2:
        raise EditError("La plaza tiene un solo cupo")
    if any(getattr(slot, f) is not None for f in SLOT_DATA_FIELDS) or slot.is_fixed:
        raise EditError("Libere el cupo (y quite «Fija») antes de quitarlo")
    audit(db, actor, "remove_cupo", slot.period_id, slot,
          new=f"plaza {slot.slot_number} con {len(siblings) - 1} cupos", ip=ip)
    rest = [s for s in siblings if s.id != slot.id]
    db.delete(slot)
    for i, s in enumerate(rest, start=1):
        s.slot_index, s.is_double = i, len(rest) > 1
    db.flush()
    return rest


# --- Consultas ----------------------------------------------------------------
def find_duplicates(db: Session, period_id: int) -> dict[str, list[ParkingSlot]]:
    seen: dict[str, list[ParkingSlot]] = defaultdict(list)
    for s in db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period_id,
                                                  ParkingSlot.plates_norm.is_not(None))):
        for p in s.plates_norm.split(","):
            seen[p].append(s)
    return {p: v for p, v in seen.items() if len(v) > 1}


def plate_conflicts(db: Session, period_id: int, placa: str | None, exclude_slot_id: int | None) -> list[dict]:
    plates = extract_plates(normalize_plate_input(placa))
    if not plates:
        return []
    out = []
    for s in db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period_id,
                                                  ParkingSlot.plates_norm.is_not(None))):
        if s.id == exclude_slot_id:
            continue
        hit = set(plates) & set(s.plates_norm.split(","))
        if hit:
            out.append({"plate": sorted(hit)[0], "slot_id": s.id, "ref": slot_ref(s),
                        "area": s.macro_area.name if s.macro_area else None})
    return out


def is_occupied(s: ParkingSlot) -> bool:
    if s.category == Category.PATINETA:
        return bool(s.nombre)
    return bool(s.nombre or s.placa)


def occupancy(db: Session, period_id: int) -> list[dict]:
    stats: dict[str, dict] = {}
    for s in db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period_id)):
        st = stats.setdefault(s.category, {"category": s.category, "total": 0, "occupied": 0,
                                           "sorteo": 0, "unassigned": 0})
        st["total"] += 1
        st["occupied"] += is_occupied(s)
        st["sorteo"] += s.is_sorteo
        st["unassigned"] += s.macro_area_id is None
    order = [c.value for c in Category]
    return sorted(stats.values(), key=lambda x: order.index(x["category"]))


def bici_note_for(fecha: str) -> str:
    return BICI_NOTE_TEMPLATE.format(fecha=fecha.strip())


# --- Envíos de las macro-áreas ------------------------------------------------
def required_area_ids(db: Session, period_id: int) -> set[int]:
    """Macro-áreas que deben enviar: las que tienen al menos un cupo en el periodo."""
    return set(db.scalars(select(ParkingSlot.macro_area_id).where(
        ParkingSlot.period_id == period_id, ParkingSlot.macro_area_id.is_not(None)).distinct()))


def submissions(db: Session, period_id: int) -> list[AreaSubmission]:
    return list(db.scalars(select(AreaSubmission).where(AreaSubmission.period_id == period_id)))


def all_areas_submitted(db: Session, period_id: int) -> bool:
    required = required_area_ids(db, period_id)
    return bool(required) and required <= {s.macro_area_id for s in submissions(db, period_id)}


def submit_area(db: Session, area: MacroArea, period: Period, ip: str | None = None
                ) -> tuple[AreaSubmission, bool, bool]:
    """Registra el envío del área (se permite diligenciamiento parcial).

    Devuelve (envío, es_reenvío, completó_el_periodo): el último indica que con este envío
    todas las macro-áreas quedaron reportadas por primera vez.
    """
    was_complete = all_areas_submitted(db, period.id)
    rows = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period.id,
                                                ParkingSlot.macro_area_id == area.id)).all()
    filled = sum(is_occupied(s) for s in rows)
    sub = db.scalar(select(AreaSubmission).where(AreaSubmission.period_id == period.id,
                                                 AreaSubmission.macro_area_id == area.id))
    resend = sub is not None
    now = datetime.now(timezone.utc)
    if sub is None:
        sub = AreaSubmission(period_id=period.id, macro_area_id=area.id, first_submitted_at=now, times=0)
        db.add(sub)
    sub.submitted_at = now
    sub.filled, sub.empty = filled, len(rows) - filled
    sub.times += 1
    audit(db, f"area:{area.slug}", "area_submit", period.id, field=area.name,
          new=f"{filled} de {len(rows)} diligenciadas", ip=ip)
    db.flush()
    return sub, resend, (not was_complete) and all_areas_submitted(db, period.id)
