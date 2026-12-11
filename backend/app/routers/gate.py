"""Control de ingreso diario por QR.

- Público (sin login): catálogo de plazas, registro de ingreso desde el QR y consulta del propio ticket.
- Portería (permiso `gate`) y ocupación (permiso `occupancy`): ver sus secciones más abajo.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import gate
from ..auth import RateLimiter, client_ip
from ..db import get_db
from ..models import GateEntry
from ..normalize import clean_text, extract_plates, normalize_plate_input
from ..schemas import CatalogOut, GateEntryIn, TicketOut

router = APIRouter(prefix="/api/gate", tags=["gate"])
# Anti-spam del formulario público: máx. 10 registros cada 10 min por dispositivo (IP real tras el proxy)
entry_limiter = RateLimiter(10, 10 * 60)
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
def get_catalog():
    cat = gate.catalog()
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


@router.get("/entries/by-ticket/{code}", response_model=TicketOut)
def get_ticket(code: str, db: Session = Depends(get_db)):
    e = db.scalar(select(GateEntry).where(GateEntry.ticket_code == code))
    if not e:
        raise HTTPException(404, "Ticket no encontrado")
    return e
