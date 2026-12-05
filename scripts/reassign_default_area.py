"""Asigna a Subdirección Administrativa los cupos sin macro-área de un periodo existente.

Uso:  python scripts/reassign_default_area.py ["Diciembre 2026"]
(sin argumento aplica a todos los periodos). Usa DATABASE_URL igual que el backend.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import MacroArea, ParkingSlot, Period  # noqa: E402
from app.normalize import DEFAULT_AREA_SLUG  # noqa: E402
from app.services import audit, slot_ref  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else None
with SessionLocal() as db:
    area = db.scalar(select(MacroArea).where(MacroArea.slug == DEFAULT_AREA_SLUG))
    q = select(Period)
    if name:
        q = q.where(Period.name == name)
    periods = db.scalars(q).all()
    if not periods:
        sys.exit(f"No existe el periodo {name!r}")
    for p in periods:
        pending = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == p.id,
                                                       ParkingSlot.macro_area_id.is_(None))
                             .order_by(ParkingSlot.sheet_name, ParkingSlot.excel_row)).all()
        for s in pending:
            s.macro_area_id = area.id
            audit(db, "admin", "update_slot", p.id, s, "macro_area_id", None, area.id)
            print(f"  {p.name}: {slot_ref(s)} -> {area.name}")
        print(f"{p.name}: {len(pending)} cupos reasignados a {area.name}")
    db.commit()
