"""Portal sin login: el código del enlace identifica la Macro-Área."""
from datetime import timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import mailer
from .. import services as svc
from ..auth import RateLimiter
from ..db import get_db
from ..models import AreaSubmission, MacroArea, ParkingSlot, Period, User
from ..normalize import extract_plates, normalize_plate_input
from ..schemas import (
    Conflict, PeriodOut, PortalInfo, PortalSlotOut, SlotOut, SlotPatch, SlotUpdateResult, SubmissionOut, SubmitResult,
)

router = APIRouter(prefix="/api/portal", tags=["portal"])
BOGOTA = timezone(timedelta(hours=-5), "COT")   # Colombia no tiene horario de verano
# Evita que un enlace dispare decenas de correos: máx. 5 envíos cada 10 min por área
submit_limiter = RateLimiter(5, 10 * 60)


def submission_out(sub: AreaSubmission) -> SubmissionOut:
    return SubmissionOut(macro_area_id=sub.macro_area_id, area=sub.macro_area.name,
                         first_submitted_at=sub.first_submitted_at, submitted_at=sub.submitted_at,
                         filled=sub.filled, empty=sub.empty, times=sub.times)


def _fmt_when(dt) -> str:
    if dt.tzinfo is None:   # SQLite devuelve fechas sin zona
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BOGOTA).strftime("%d/%m/%Y %I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")


def _recipients(db: Session, roles: tuple[str, ...]) -> list[tuple[str, str | None]]:
    users = db.scalars(select(User).where(User.role.in_(roles), User.is_active.is_(True),
                                          User.password_hash.is_not(None)).order_by(User.email))
    return [(u.email, u.name) for u in users]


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
    sub = db.scalar(select(AreaSubmission).where(AreaSubmission.period_id == p.id,
                                                 AreaSubmission.macro_area_id == a.id)) if p else None
    return PortalInfo(area=a.name, area_slug=a.slug, period=PeriodOut.model_validate(p) if p else None,
                      read_only=not (p and p.is_open), submission=submission_out(sub) if sub else None)


@router.post("/{code}/submit", response_model=SubmitResult)
def submit(code: str, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """«Subir lo diligenciado»: registra el envío del área (aunque haya plazas vacías) y avisa por correo."""
    a = _area(code, db)
    p = _active(db)
    if not p:
        raise HTTPException(404, "No hay un periodo activo para reportar")
    if not p.is_open:
        raise HTTPException(423, f"El periodo {p.name} está cerrado: ya no se reciben envíos")
    if not db.scalar(select(ParkingSlot.id).where(ParkingSlot.period_id == p.id, ParkingSlot.macro_area_id == a.id)):
        raise HTTPException(400, "Su área no tiene plazas asignadas en este periodo")
    if not submit_limiter.hit(a.slug):
        raise HTTPException(429, "Ya registró varios envíos seguidos. Espere unos minutos e intente de nuevo.")

    sub, resend, completed = svc.submit_area(db, a, p, request.client.host if request.client else None)
    db.commit()

    # 1) aviso a los administradores por cada envío
    background.add_task(mailer.send_notice, _recipients(db, ("admin",)),
                        mailer.area_submitted_content(a.name, p.name, _fmt_when(sub.submitted_at),
                                                      sub.filled, sub.empty, resend))
    # 2) cierre: la última área completó el 100 % → administradores y coordinadores
    if completed:
        rows = sorted(svc.submissions(db, p.id), key=lambda s: s.macro_area.name)
        background.add_task(mailer.send_notice, _recipients(db, ("admin", "editor")),
                            mailer.all_submitted_content(p.name, [(s.macro_area.name, _fmt_when(s.submitted_at),
                                                                   s.filled, s.empty) for s in rows]))
    return SubmitResult(submission=submission_out(sub), resend=resend, all_submitted=svc.all_areas_submitted(db, p.id))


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


def _reject_duplicate_plate(db: Session, period_id: int, slot: ParkingSlot, new_placa: str | None):
    """Las dependencias no pueden registrar una placa que ya figura en otra plaza del mes."""
    plates = extract_plates(normalize_plate_input(new_placa))
    if not plates or set(plates) <= set((slot.plates_norm or "").split(",")):
        return  # sin placa, o la placa no cambió
    conflicts = [c for c in svc.plate_conflicts(db, period_id, new_placa, slot.id)
                 if c["plate"] not in (slot.plates_norm or "").split(",")]
    if conflicts:
        where = "; ".join(f"{c['plate']} en {c['ref']}" + (f" ({c['area']})" if c["area"] else "") for c in conflicts)
        raise HTTPException(409, f"No se puede guardar: la placa ya está asignada este mes — {where}. "
                                 "Si es un error, comuníquese con la Subdirección Administrativa.")


@router.patch("/{code}/slots/{slot_id}", response_model=SlotUpdateResult)
def update(code: str, slot_id: int, body: SlotPatch, request: Request, db: Session = Depends(get_db)):
    a, p, slot = _editable_slot(code, slot_id, db)
    changes = body.model_dump(exclude_unset=True)
    if "placa" in changes:
        _reject_duplicate_plate(db, p.id, slot, changes["placa"])
    try:
        changed = svc.apply_slot_changes(db, slot, changes, f"area:{a.slug}",
                                         svc.area_editable_fields(slot),
                                         request.client.host if request.client else None)
    except svc.EditError as e:
        raise HTTPException(422, str(e))
    db.commit()
    conflicts = svc.plate_conflicts(db, p.id, slot.placa, slot.id)
    return SlotUpdateResult(slot=SlotOut.model_validate(slot), changed=changed,
                            conflicts=[Conflict(**c) for c in conflicts])
