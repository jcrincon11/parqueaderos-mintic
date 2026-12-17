"""Control de ingreso diario por QR.

- Público (sin login): catálogo de plazas, registro de ingreso desde el QR y consulta del propio ticket.
- Portería (permiso `gate`) y ocupación (permiso `occupancy`): ver sus secciones más abajo.
"""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import gate
from .. import services as svc
from ..auth import RateLimiter, client_ip, require
from ..db import get_db
from ..gate_export import export_week
from ..models import GateEntry, User
from ..normalize import clean_text, extract_plates, normalize_plate_input
from ..schemas import (
    CatalogOut, ConfirmIn, GateEntryIn, GateEntryOut, LiveCategory, LiveOut, LivePlaza, PorteriaEntryIn, TicketOut,
    WeekDay, WeekOut,
)

router = APIRouter(prefix="/api/gate", tags=["gate"])
# Anti-spam del formulario público: máx. 60 registros cada 10 min por IP real. Generoso porque en la
# entidad muchas personas salen por la misma IP pública (wifi con NAT) en la hora pico de llegada.
entry_limiter = RateLimiter(60, 10 * 60)
PLATE_REQUIRED = ("CARRO", "MOTO")


def _upper(value: str | None) -> str | None:
    v = clean_text(value)
    return v.upper() if v else None


def build_entry(body: GateEntryIn, *, allow_official: bool) -> GateEntry:
    """Valida y normaliza lo digitado. Lanza 422 con mensaje en español."""
    category = (body.category or "").strip().upper()
    allowed = gate.CATEGORIES if allow_official else tuple(c for c in gate.CATEGORIES if c != "OFICIAL")
    if category not in allowed:
        raise HTTPException(422, "Tipo de vehículo no válido")
    tipo = (body.tipo_persona or "").strip().upper()
    if tipo not in gate.TIPOS_PERSONA:
        raise HTTPException(422, "Indique si es funcionario, contratista o visitante")
    nombre = _upper(body.nombre)
    if not nombre:
        raise HTTPException(422, "Escriba su nombre")
    if category != "OFICIAL":
        if body.plaza is None:
            raise HTTPException(422, "Indique la plaza que le asignó el celador")
        if body.plaza not in gate.catalog()[category]:
            raise HTTPException(422, f"La plaza {body.plaza} no existe para {category}")
    placa = normalize_plate_input(body.placa)
    if category in PLATE_REQUIRED + ("OFICIAL",) and not placa:
        raise HTTPException(422, "Escriba la placa del vehículo")
    plates = extract_plates(placa) if placa else []
    now = gate.now_utc()
    return GateEntry(category=category, plaza=body.plaza, placa=placa,
                     plate_norm=",".join(plates) or None, nombre=nombre,
                     documento=clean_text(body.documento), dependencia=_upper(body.dependencia),
                     tipo_persona=tipo, status="PENDIENTE", created_at=now, entry_at=now,
                     work_date=gate.to_work_date(now), ticket_code=gate.new_ticket_code())


# --- Público -------------------------------------------------------------------
@router.get("/catalog", response_model=CatalogOut)
def get_catalog(db: Session = Depends(get_db)):
    cat = gate.catalog(db)
    return CatalogOut(categories={k: sorted(v) for k, v in cat.items()}, capacity=cat)


@router.post("/entries", response_model=TicketOut, status_code=201)
def create_entry(body: GateEntryIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not entry_limiter.hit(ip):
        raise HTTPException(429, "Demasiados registros desde este dispositivo. Intente en unos minutos.")
    e = build_entry(body, allow_official=False)
    e.ip = ip
    db.add(e)
    db.commit()
    return e


def _by_ticket(db: Session, code: str) -> GateEntry:
    e = db.scalar(select(GateEntry).where(GateEntry.ticket_code == code))
    if not e:
        raise HTTPException(404, "Ticket no encontrado")
    return e


@router.get("/entries/by-ticket/{code}", response_model=TicketOut)
def get_ticket(code: str, db: Session = Depends(get_db)):
    return _by_ticket(db, code)


@router.post("/entries/by-ticket/{code}/exit", response_model=TicketOut)
def register_exit(code: str, request: Request, db: Session = Depends(get_db)):
    """El usuario registra su salida desde el mismo celular (el código del ticket es su credencial).
    Solo para un ingreso confirmado de hoy; repetirlo no cambia la hora ya registrada."""
    ip = client_ip(request)
    if not entry_limiter.hit(ip):
        raise HTTPException(429, "Demasiados intentos desde este dispositivo. Intente en unos minutos.")
    e = _by_ticket(db, code)
    if e.status == "LIBERADO":
        return e
    if e.status == "PENDIENTE":
        raise HTTPException(409, "El celador aún no ha confirmado su ingreso")
    if e.status != "DENTRO":
        raise HTTPException(409, "Este registro no tiene un ingreso confirmado")
    if e.work_date != gate.today_bogota():
        raise HTTPException(409, "Este ingreso es de otro día. Avise al celador")
    e.status, e.released_at = "LIBERADO", gate.now_utc()
    svc.audit(db, "usuario (QR)", "gate_exit", field=f"gate:{e.id}", old="DENTRO", new="LIBERADO", ip=ip)
    db.commit()
    return e


# --- Portería (permiso gate) -------------------------------------------------------
can_gate = require("gate")


def entry_out(db: Session, e: GateEntry, context: bool = False) -> GateEntryOut:
    out = GateEntryOut.model_validate(e)
    if context:
        out.warnings = gate.entry_warnings(db, e)
        out.assigned_to = gate.assigned_today(db, e.category, e.plaza)
    return out


def _actor(user: User, by: str) -> str:
    return f"{user.email} ({clean_text(by)})"[:120]


def _get(db: Session, entry_id: int) -> GateEntry:
    e = db.get(GateEntry, entry_id)
    if not e:
        raise HTTPException(404, "Registro no encontrado")
    return e


def _transition(db: Session, entry_id: int, expected: str, new: str, body: ConfirmIn, user: User,
                request: Request, action: str) -> GateEntryOut:
    e = _get(db, entry_id)
    if e.status != expected:
        raise HTTPException(409, "Este registro ya fue procesado")
    now = gate.now_utc()
    e.status = new
    if new == "DENTRO":
        e.entry_confirmed_at, e.entry_confirmed_by = now, clean_text(body.confirmed_by)
    elif new == "LIBERADO":
        e.released_at = now
    elif new == "RECHAZADO":
        e.entry_confirmed_by = clean_text(body.confirmed_by)
    svc.audit(db, _actor(user, body.confirmed_by), action, field=f"gate:{e.id}", old=expected, new=new,
              ip=client_ip(request))
    db.commit()
    return entry_out(db, e)


@router.get("/porteria/pending", response_model=list[GateEntryOut])
def porteria_pending(db: Session = Depends(get_db), user: User = Depends(can_gate)):
    rows = db.scalars(select(GateEntry).where(GateEntry.status == "PENDIENTE").order_by(GateEntry.id)).all()
    return [entry_out(db, e, context=True) for e in rows]


@router.get("/porteria/inside", response_model=list[GateEntryOut])
def porteria_inside(db: Session = Depends(get_db), user: User = Depends(can_gate)):
    return [entry_out(db, e) for e in gate.occupied_today(db)]


@router.post("/porteria/entries", response_model=GateEntryOut, status_code=201)
def porteria_direct_entry(body: PorteriaEntryIn, request: Request, db: Session = Depends(get_db),
                          user: User = Depends(can_gate)):
    e = build_entry(body, allow_official=True)
    if e.category == "OFICIAL":
        conductor = _upper(body.conductor)
        con = (body.con_directivo or "").strip().upper()
        if not conductor or con not in gate.CON_DIRECTIVO:
            raise HTTPException(422, "Para vehículo oficial indique el conductor y si ingresa con directivo")
        e.conductor, e.con_directivo = conductor, con
    e.status = "DENTRO"
    e.entry_confirmed_at, e.entry_confirmed_by = e.entry_at, clean_text(body.confirmed_by)
    e.ip = client_ip(request)
    db.add(e)
    db.flush()
    svc.audit(db, _actor(user, body.confirmed_by), "gate_direct_entry", field=f"gate:{e.id}", new="DENTRO",
              ip=e.ip)
    db.commit()
    return entry_out(db, e)


@router.post("/porteria/entries/{entry_id}/confirm", response_model=GateEntryOut)
def porteria_confirm(entry_id: int, body: ConfirmIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(can_gate)):
    return _transition(db, entry_id, "PENDIENTE", "DENTRO", body, user, request, "gate_confirm")


@router.post("/porteria/entries/{entry_id}/reject", response_model=GateEntryOut)
def porteria_reject(entry_id: int, body: ConfirmIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(can_gate)):
    return _transition(db, entry_id, "PENDIENTE", "RECHAZADO", body, user, request, "gate_reject")


@router.post("/porteria/entries/{entry_id}/release", response_model=GateEntryOut)
def porteria_release(entry_id: int, body: ConfirmIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(can_gate)):
    return _transition(db, entry_id, "DENTRO", "LIBERADO", body, user, request, "gate_release")


# --- Ocupación (permiso occupancy) ---------------------------------------------------
can_occupancy = require("occupancy")
REPORTED = ("DENTRO", "LIBERADO")   # lo confirmado; ni pendientes ni rechazados


@router.get("/occupancy/live", response_model=LiveOut)
def occupancy_live(db: Session = Depends(get_db), user: User = Depends(can_occupancy)):
    inside = gate.occupied_today(db)
    summary, plazas = [], {}
    for category, caps in gate.catalog(db).items():
        here = [e for e in inside if e.category == category]
        total = sum(caps.values())
        occupied = sum(min(caps[n], sum(1 for e in here if e.plaza == n)) for n in caps)
        summary.append(LiveCategory(category=category, total=total, occupied=occupied, free=total - occupied))
        plazas[category] = [LivePlaza(plaza=n, capacity=c,
                                      occupants=[entry_out(db, e) for e in here if e.plaza == n])
                            for n, c in sorted(caps.items())]
    oficiales = [entry_out(db, e) for e in inside if e.category == "OFICIAL"]
    return LiveOut(as_of=gate.now_utc(), summary=summary, plazas=plazas, oficiales=oficiales)


def _week(db: Session, start: date | None) -> tuple[date, list[tuple[date, list[GateEntry]]]]:
    start = start or gate.today_bogota()
    monday = start - timedelta(days=start.weekday())
    sunday = monday + timedelta(days=6)
    rows = db.scalars(select(GateEntry).where(GateEntry.work_date >= monday, GateEntry.work_date <= sunday,
                                              GateEntry.status.in_(REPORTED))
                      .order_by(GateEntry.entry_at)).all()
    days = []
    for i in range(7):
        d = monday + timedelta(days=i)
        entries = [e for e in rows if e.work_date == d]
        if i < 5 or entries:
            days.append((d, entries))
    return monday, days


@router.get("/occupancy/week", response_model=WeekOut)
def occupancy_week(start: date | None = None, db: Session = Depends(get_db), user: User = Depends(can_occupancy)):
    monday, days = _week(db, start)
    return WeekOut(start=monday, days=[WeekDay(date=d, entries=[entry_out(db, e) for e in es]) for d, es in days])


@router.get("/occupancy/week/export")
def occupancy_week_export(start: date | None = None, db: Session = Depends(get_db),
                          user: User = Depends(can_occupancy)):
    monday, days = _week(db, start)
    return StreamingResponse(
        export_week(days), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="ingresos_semana_{monday.isoformat()}.xlsx"'})
