from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import services as svc
from ..auth import actor_of, require
from ..config import TEMPLATE_PATH
from ..db import get_db
from ..excel_export import export_workbook
from ..models import AuditLog, MacroArea, ParkingSlot, Period, User
from ..schemas import (
    SubmissionOut,
    AuditOut, Conflict, DuplicateOut, MacroAreaOut, OccupancyOut, PeriodCreate, PeriodOut, PeriodPatch,
    SlotOut, SlotPatch, SlotUpdateResult,
)


router = APIRouter(prefix="/api", dependencies=[Depends(require("read"))], tags=["admin"])
can_write = require("write")
can_audit = require("audit")
can_links = require("links")
admin_only = require("critical")


def _period(db: Session, period_id: int) -> Period:
    p = db.get(Period, period_id)
    if not p:
        raise HTTPException(404, "Periodo no encontrado")
    return p


@router.get("/admin/ping")
def ping():
    return {"ok": True}


# --- Periodos ---------------------------------------------------------------
@router.get("/periods", response_model=list[PeriodOut])
def list_periods(db: Session = Depends(get_db)):
    return db.scalars(select(Period).order_by(Period.year.desc(), Period.month.desc())).all()


@router.post("/periods", response_model=PeriodOut, status_code=201)
def create_period(body: PeriodCreate, db: Session = Depends(get_db), user: User = Depends(can_write)):
    if db.scalar(select(Period).where(Period.year == body.year, Period.month == body.month)):
        raise HTTPException(409, f"Ya existe el periodo {svc.period_name(body.year, body.month)}")
    if body.source == "template":
        if not TEMPLATE_PATH.exists():
            raise HTTPException(500, "No se encuentra la plantilla base en el servidor")
        p = svc.create_period_from_template(db, body.year, body.month, TEMPLATE_PATH, actor_of(user))
    else:
        src = db.get(Period, body.clone_from_id) if body.clone_from_id else db.scalar(
            select(Period).order_by(Period.year.desc(), Period.month.desc()))
        if not src:
            raise HTTPException(400, "No hay periodo previo para clonar")
        p = svc.clone_period(db, src, body.year, body.month, actor_of(user), clear_sorteo=body.clear_sorteo)
    if body.activate:
        svc.set_active(db, p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Periodo duplicado")
    return p


@router.patch("/periods/{period_id}", response_model=PeriodOut)
def patch_period(period_id: int, body: PeriodPatch, db: Session = Depends(get_db),
                 user: User = Depends(can_write)):
    p = _period(db, period_id)
    if body.is_open is not None and body.is_open != p.is_open:
        svc.audit(db, actor_of(user), "open_period" if body.is_open else "close_period", p.id,
                  old=p.is_open, new=body.is_open)
        p.is_open = body.is_open
    if body.is_active:
        svc.set_active(db, p)
        svc.audit(db, actor_of(user), "activate_period", p.id, new=p.name)
    if body.bici_note_date:
        new = svc.bici_note_for(body.bici_note_date)
        svc.audit(db, actor_of(user), "bici_note", p.id, field="BICICLETAS!H3", old=p.bici_note, new=new)
        p.bici_note = new
    db.commit()
    return p


@router.delete("/periods/{period_id}", status_code=204)
def delete_period(period_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    p = _period(db, period_id)
    svc.audit(db, actor_of(user), "delete_period", new=p.name)
    db.delete(p)
    db.commit()


@router.get("/periods/{period_id}/export")
def export_period(period_id: int, db: Session = Depends(get_db)):
    p = _period(db, period_id)
    slots = db.scalars(select(ParkingSlot).where(ParkingSlot.period_id == p.id)).all()
    buf = export_workbook(p, slots)
    fname = f"parqueaderos_{p.year}_{p.month:02d}.xlsx"
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/periods/{period_id}/occupancy", response_model=list[OccupancyOut])
def period_occupancy(period_id: int, db: Session = Depends(get_db)):
    _period(db, period_id)
    return svc.occupancy(db, period_id)


@router.get("/periods/{period_id}/duplicates", response_model=list[DuplicateOut])
def period_duplicates(period_id: int, db: Session = Depends(get_db)):
    _period(db, period_id)
    return [DuplicateOut(plate=p, slots=[Conflict(plate=p, slot_id=s.id, ref=svc.slot_ref(s),
                                                   area=s.macro_area.name if s.macro_area else None)
                                          for s in slots])
            for p, slots in sorted(svc.find_duplicates(db, period_id).items())]


@router.get("/periods/{period_id}/submissions", response_model=list[SubmissionOut])
def period_submissions(period_id: int, db: Session = Depends(get_db)):
    """Envíos («Subir lo diligenciado») de las macro-áreas en el periodo."""
    from .portal import submission_out
    _period(db, period_id)
    return sorted((submission_out(s) for s in svc.submissions(db, period_id)), key=lambda s: s.area)


@router.get("/periods/{period_id}/check-plate", response_model=list[Conflict])
def check_plate(period_id: int, placa: str, slot_id: int | None = None, db: Session = Depends(get_db)):
    return [Conflict(**c) for c in svc.plate_conflicts(db, period_id, placa, slot_id)]


# --- Cupos ------------------------------------------------------------------
@router.get("/periods/{period_id}/slots", response_model=list[SlotOut])
def list_slots(period_id: int, category: str | None = None, macro_area_id: int | None = None,
               unassigned: bool = False, db: Session = Depends(get_db)):
    q = select(ParkingSlot).where(ParkingSlot.period_id == period_id)
    if category:
        q = q.where(ParkingSlot.category == category)
    if unassigned:
        q = q.where(ParkingSlot.macro_area_id.is_(None))
    elif macro_area_id:
        q = q.where(ParkingSlot.macro_area_id == macro_area_id)
    return db.scalars(q.order_by(ParkingSlot.sheet_name, ParkingSlot.excel_row)).all()


@router.patch("/slots/{slot_id}", response_model=SlotUpdateResult)
def admin_update_slot(slot_id: int, body: SlotPatch, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(can_write)):
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Cupo no encontrado")
    changes = body.model_dump(exclude_unset=True)
    if "macro_area_id" in changes and changes["macro_area_id"] is not None \
            and not db.get(MacroArea, changes["macro_area_id"]):
        raise HTTPException(400, "Macro-área inexistente")
    try:
        changed = svc.apply_slot_changes(db, slot, changes, actor_of(user), svc.ADMIN_FIELDS,
                                         request.client.host if request.client else None)
    except svc.EditError as e:
        raise HTTPException(422, str(e))
    db.commit()
    conflicts = svc.plate_conflicts(db, slot.period_id, slot.placa, slot.id)
    return SlotUpdateResult(slot=SlotOut.model_validate(slot), changed=changed,
                            conflicts=[Conflict(**c) for c in conflicts])


@router.post("/slots/{slot_id}/release", response_model=SlotUpdateResult)
def admin_release_slot(slot_id: int, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(can_write)):
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Cupo no encontrado")
    changed = svc.release_slot(db, slot, actor_of(user), request.client.host if request.client else None)
    db.commit()
    return SlotUpdateResult(slot=SlotOut.model_validate(slot), changed=changed, conflicts=[])


@router.post("/slots/{slot_id}/add-cupo", response_model=list[SlotOut], status_code=201)
def add_cupo(slot_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(can_write)):
    """La plaza recibe un cupo más (queda compartida, como la 32). Devuelve todos los cupos de la plaza."""
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Cupo no encontrado")
    try:
        svc.add_shared_cupo(db, slot, actor_of(user), request.client.host if request.client else None)
    except svc.EditError as e:
        raise HTTPException(422, str(e))
    db.commit()
    return svc.plaza_siblings(db, slot)


@router.delete("/slots/{slot_id}/cupo", response_model=list[SlotOut])
def remove_cupo(slot_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(can_write)):
    """Quita un cupo vacío de una plaza compartida. Devuelve los cupos que quedan en la plaza."""
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Cupo no encontrado")
    try:
        rest = svc.remove_shared_cupo(db, slot, actor_of(user), request.client.host if request.client else None)
    except svc.EditError as e:
        raise HTTPException(422, str(e))
    db.commit()
    return rest


# --- Macro-áreas / enlaces --------------------------------------------------
@router.get("/macro-areas", response_model=list[MacroAreaOut])
def list_areas(db: Session = Depends(get_db), user: User = Depends(require("read"))):
    areas = db.scalars(select(MacroArea).order_by(MacroArea.id)).all()
    if user.role in ("admin", "editor"):
        return areas
    # rol de consulta: no ve los códigos (con ellos podría editar desde el portal)
    return [MacroAreaOut(id=a.id, slug=a.slug, name=a.name, access_code="", token_updated_at=a.token_updated_at)
            for a in areas]


@router.post("/macro-areas/{area_id}/regenerate", response_model=MacroAreaOut)
def regenerate_token(area_id: int, db: Session = Depends(get_db), user: User = Depends(can_links)):
    a = db.get(MacroArea, area_id)
    if not a:
        raise HTTPException(404, "Área no encontrada")
    old = a.access_code
    a.access_code = svc.new_access_code(a.slug)
    a.token_updated_at = datetime.now().astimezone()
    svc.audit(db, actor_of(user), "regen_token", field=a.slug, old=old[-4:].rjust(len(old), "*"),
              new=a.access_code[-4:].rjust(len(a.access_code), "*"))
    db.commit()
    return a


# --- Auditoría --------------------------------------------------------------
@router.get("/audit", response_model=list[AuditOut])
def audit_log(period_id: int | None = None, limit: int = Query(200, le=2000), db: Session = Depends(get_db),
              _: User = Depends(can_audit)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if period_id:
        q = q.where(AuditLog.period_id == period_id)
    return db.scalars(q).all()
