"""Portal sin login: el código del enlace identifica la Macro-Área."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services as svc
from ..db import get_db
from ..models import MacroArea, ParkingSlot, Period
from ..schemas import Conflict, PortalInfo, PortalSlotOut, PeriodOut, SlotOut, SlotPatch, SlotUpdateResult

router = APIRouter(prefix="/api/portal", tags=["portal"])


def _area(code: str, db: Session) -> MacroArea:
    a = db.scalar(select(MacroArea).where(MacroArea.access_code == code))
    if not a:
        raise HTTPException(404, "Enlace inválido o regenerado. Solicite el enlace vigente al administrador.")
    return a


def _active(db: Session) -> Period | None:
    return db.scalar(select(Period).where(Period.is_active.is_(True)))


@router.get("/{code}", response_model=PortalInfo)
def info(code: str, db: Session = Depends(get_db)):
    a = _area(code, db)
    p = _active(db)
    return PortalInfo(area=a.name, area_slug=a.slug, period=PeriodOut.model_validate(p) if p else None,
                      read_only=not (p and p.is_open))


@router.get("/{code}/slots", response_model=list[PortalSlotOut])
def slots(code: str, db: Session = Depends(get_db)):
    a = _area(code, db)
    p = _active(db)
    if not p:
        return []
    rows = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == p.id,
                                                ParkingSlot.macro_area_id == a.id)
                      .order_by(ParkingSlot.sheet_name, ParkingSlot.excel_row)).all()
    out = []
    for s in rows:
        editable = [] if (not p.is_open or s.is_fixed) else list(svc.area_editable_fields(s))
        out.append(PortalSlotOut(**SlotOut.model_validate(s).model_dump(), editable_fields=editable))
    return out


@router.get("/{code}/check-plate", response_model=list[Conflict])
def check_plate(code: str, placa: str, slot_id: int | None = None, db: Session = Depends(get_db)):
    _area(code, db)
    p = _active(db)
    if not p:
        return []
    return [Conflict(**c) for c in svc.plate_conflicts(db, p.id, placa, slot_id)]


def _editable_slot(code: str, slot_id: int, db: Session) -> tuple[MacroArea, Period, ParkingSlot]:
    a = _area(code, db)
    p = _active(db)
    slot = db.get(ParkingSlot, slot_id)
    # El cupo debe ser del área del enlace y del periodo activo: no se puede tocar nada ajeno.
    if not slot or not p or slot.period_id != p.id or slot.macro_area_id != a.id:
        raise HTTPException(404, "Cupo no encontrado para esta área")
    if not p.is_open:
        raise HTTPException(423, f"El periodo {p.name} está cerrado: solo lectura")
    if slot.is_fixed:
        raise HTTPException(403, "Plaza fija: solo el administrador puede modificarla")
    return a, p, slot


@router.post("/{code}/slots/{slot_id}/release", response_model=SlotUpdateResult)
def release(code: str, slot_id: int, request: Request, db: Session = Depends(get_db)):
    a, _p, slot = _editable_slot(code, slot_id, db)
    changed = svc.release_slot(db, slot, f"area:{a.slug}", request.client.host if request.client else None)
    db.commit()
    return SlotUpdateResult(slot=SlotOut.model_validate(slot), changed=changed, conflicts=[])


@router.patch("/{code}/slots/{slot_id}", response_model=SlotUpdateResult)
def update(code: str, slot_id: int, body: SlotPatch, request: Request, db: Session = Depends(get_db)):
    a, p, slot = _editable_slot(code, slot_id, db)
    try:
        changed = svc.apply_slot_changes(db, slot, body.model_dump(exclude_unset=True), f"area:{a.slug}",
                                         svc.area_editable_fields(slot),
                                         request.client.host if request.client else None)
    except svc.EditError as e:
        raise HTTPException(422, str(e))
    db.commit()
    conflicts = svc.plate_conflicts(db, p.id, slot.placa, slot.id)
    return SlotUpdateResult(slot=SlotOut.model_validate(slot), changed=changed,
                            conflicts=[Conflict(**c) for c in conflicts])
