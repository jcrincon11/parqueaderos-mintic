"""Actualiza los cupos de un periodo existente con los datos de plantilla_base.xlsx.

Uso:  python scripts/sync_period_from_template.py ["Diciembre 2026"] [--apply]
Sin nombre usa el periodo activo. Sin --apply solo muestra los cambios (simulación).
Usa DATABASE_URL igual que el backend. Cada cambio queda en la auditoría.

Se sincronizan los datos de la persona/vehículo de cada hoja y el texto de área.
Las observaciones solo se reemplazan si cambia la persona del cupo. El sorteo se toma
de la plantilla en carros (cargo SORTEO) y motos (SORTEO/RIFA); en bicicletas y
patinetas se conserva el de la base. La macro-área y «fija» se recalculan solo
cuando cambia el texto de área.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.config import TEMPLATE_PATH  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.excel_import import read_template  # noqa: E402
from app.layout import LAYOUT_BY_SHEET, Category  # noqa: E402
from app.models import MacroArea, ParkingSlot, Period  # noqa: E402
from app.normalize import extract_plates, fold  # noqa: E402
from app.services import audit, slot_ref  # noqa: E402

args = [a for a in sys.argv[1:] if a != "--apply"]
apply = "--apply" in sys.argv
name = args[0] if args else None

res = read_template(TEMPLATE_PATH)
tpl = {(r.sheet_name, r.excel_row): r for r in res.slots}

with SessionLocal() as db:
    q = select(Period).where(Period.name == name) if name else select(Period).where(Period.is_active.is_(True))
    period = db.scalar(q)
    if not period:
        sys.exit(f"No existe el periodo {name!r}" if name else "No hay periodo activo")
    areas = {a.slug: a for a in db.scalars(select(MacroArea))}
    area_name = {a.id: a.name for a in areas.values()}
    slots = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == period.id)
                       .order_by(ParkingSlot.sheet_name, ParkingSlot.excel_row)).all()
    print(f"Periodo: {period.name} ({len(slots)} cupos) | plantilla: {len(tpl)} cupos"
          f" | {'APLICANDO' if apply else 'SIMULACIÓN (agrega --apply para guardar)'}\n")

    total = touched = 0
    for s in slots:
        r = tpl.get((s.sheet_name, s.excel_row))
        if r is None:
            print(f"  [AVISO] {slot_ref(s)} no está en la plantilla: se deja igual")
            continue
        layout = LAYOUT_BY_SHEET[s.sheet_name]
        new = {f: getattr(r, f) for f in layout.fields if f != "observaciones"}
        if layout.area_label_col:
            new["area_label"] = r.area_label
        if fold(s.nombre) != fold(r.nombre) and "observaciones" in layout.fields:
            new["observaciones"] = r.observaciones
        if s.category in (Category.CARRO, Category.MOTO):
            new["is_sorteo"] = r.is_sorteo
        if layout.area_label_col and s.area_label != r.area_label:
            new["is_fixed"] = r.is_fixed
            new["macro_area_id"] = areas[r.macro_area_slug].id if r.macro_area_slug else None

        changes = {f: v for f, v in new.items() if getattr(s, f) != v}
        if not changes:
            continue
        touched += 1
        print(f"  {slot_ref(s)}")
        for f, v in changes.items():
            old = getattr(s, f)
            show = (lambda x: area_name.get(x, x)) if f == "macro_area_id" else (lambda x: x)
            print(f"      {f}: {show(old)!r} -> {show(v)!r}")
            setattr(s, f, v)
            audit(db, "admin", "update_slot", period.id, s, f, old, v)
            total += 1
        if "placa" in changes:
            s.plates_norm = ",".join(extract_plates(s.placa)) or None

    print(f"\n{touched} cupos, {total} campos con cambios.")
    if apply:
        db.commit()
        print("Guardado.")
    else:
        db.rollback()
