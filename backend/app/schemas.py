from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MacroAreaOut(ORM):
    id: int
    slug: str
    name: str
    access_code: str
    token_updated_at: datetime


class PeriodOut(ORM):
    id: int
    name: str
    year: int
    month: int
    is_open: bool
    is_active: bool
    bici_note: str | None
    source: str
    created_at: datetime


class PeriodCreate(BaseModel):
    year: int = Field(ge=2020, le=2100)
    month: int = Field(ge=1, le=12)
    source: str = Field(pattern="^(template|clone)$")
    clone_from_id: int | None = None
    activate: bool = True
    clear_sorteo: bool = False   # al clonar: vaciar persona/vehículo de los cupos de sorteo


class PeriodPatch(BaseModel):
    is_open: bool | None = None
    is_active: bool | None = None
    bici_note_date: str | None = Field(default=None, max_length=60)


class SlotOut(ORM):
    id: int
    period_id: int
    macro_area_id: int | None
    sheet_name: str
    excel_row: int
    category: str
    slot_number: int | None
    slot_index: int
    is_double: bool
    area_label: str | None
    is_sorteo: bool
    is_fixed: bool
    placa: str | None
    cargo: str | None
    dependencia: str | None
    nombre: str | None
    observaciones: str | None
    day_mon: str | None
    day_tue: str | None
    day_wed: str | None
    day_thu: str | None
    day_fri: str | None
    updated_at: datetime


class PortalSlotOut(SlotOut):
    editable_fields: list[str]


class SlotPatch(BaseModel):
    """Solo los campos presentes se aplican; el servidor valida cuáles puede tocar el actor."""
    model_config = ConfigDict(extra="forbid")
    placa: str | None = None
    cargo: str | None = None
    dependencia: str | None = None
    nombre: str | None = None
    observaciones: str | None = None
    day_mon: str | None = None
    day_tue: str | None = None
    day_wed: str | None = None
    day_thu: str | None = None
    day_fri: str | None = None
    # solo admin
    area_label: str | None = None
    is_sorteo: bool | None = None
    is_fixed: bool | None = None
    macro_area_id: int | None = None


class Conflict(BaseModel):
    plate: str
    slot_id: int
    ref: str
    area: str | None


class SlotUpdateResult(BaseModel):
    slot: SlotOut
    changed: list[str]
    conflicts: list[Conflict]


class AuditOut(ORM):
    id: int
    period_id: int | None
    slot_id: int | None
    actor: str
    action: str
    slot_ref: str | None
    field: str | None
    old_value: str | None
    new_value: str | None
    created_at: datetime


class DuplicateOut(BaseModel):
    plate: str
    slots: list[Conflict]


class OccupancyOut(BaseModel):
    category: str
    total: int
    occupied: int
    sorteo: int
    unassigned: int


class SubmissionOut(BaseModel):
    macro_area_id: int
    area: str
    first_submitted_at: datetime
    submitted_at: datetime
    filled: int
    empty: int
    times: int


class SubmitResult(BaseModel):
    submission: SubmissionOut
    resend: bool
    all_submitted: bool


class PortalInfo(BaseModel):
    area: str
    area_slug: str
    period: PeriodOut | None
    read_only: bool
    submission: SubmissionOut | None = None


# --- Autenticación y usuarios -------------------------------------------------
class UserOut(ORM):
    id: int
    email: str
    name: str | None
    role: str
    is_active: bool
    must_change_password: bool = False
    activated: bool = False
    invite_pending: bool = False
    created_at: datetime
    last_login_at: datetime | None


class MeOut(BaseModel):
    id: int
    email: str
    name: str | None
    role: str
    permissions: list[str]
    must_change_password: bool = False


class MeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=160)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: MeOut


class InviteInfo(BaseModel):
    email: str
    name: str | None
    role: str
    reset: bool


class ActivateIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class ForgotIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    name: str | None = Field(default=None, max_length=160)
    role: str = Field(pattern="^(admin|editor|consulta|porteria|ocupacion)$")


class UserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=160)
    role: str | None = Field(default=None, pattern="^(admin|editor|consulta|porteria|ocupacion)$")
    is_active: bool | None = None


class ReissueIn(BaseModel):
    # link: enlace de activación / restablecimiento · temp: nueva contraseña temporal
    mode: str = Field(default="link", pattern="^(link|temp)$")


class InviteResult(BaseModel):
    user: UserOut
    activation_link: str | None = None   # enlace de un solo uso (modo «link»)
    temp_password: str | None = None     # contraseña temporal (solo se muestra en esta respuesta)
    login_url: str
    email_sent: bool
    smtp_configured: bool
    expires_at: datetime | None = None


# --- Control de ingreso por QR (portería / ocupación) ------------------------
class GateEntryIn(BaseModel):
    category: str
    plaza: int | None = None
    placa: str | None = Field(default=None, max_length=60)
    nombre: str = Field(min_length=1, max_length=120)
    documento: str | None = Field(default=None, max_length=20)
    dependencia: str | None = Field(default=None, max_length=120)
    tipo_persona: str


class GateEntryOut(ORM):
    """Nunca incluye `documento`."""
    id: int
    category: str
    plaza: int | None
    placa: str | None
    nombre: str
    dependencia: str | None
    tipo_persona: str
    conductor: str | None
    con_directivo: str | None
    status: str
    entry_at: datetime
    entry_confirmed_at: datetime | None
    entry_confirmed_by: str | None
    released_at: datetime | None = None
    work_date: date
    warnings: list[str] = []
    assigned_to: str | None = None

    @field_validator("entry_at", "entry_confirmed_at", "released_at")
    @classmethod
    def _as_utc(cls, v: datetime | None) -> datetime | None:
        """SQLite devuelve fechas sin zona: siempre se entregan como UTC explícito."""
        return v.replace(tzinfo=timezone.utc) if v is not None and v.tzinfo is None else v


class TicketOut(GateEntryOut):
    ticket_code: str


class CatalogOut(BaseModel):
    categories: dict[str, list[int]]
    capacity: dict[str, dict[int, int]]


class ConfirmIn(BaseModel):
    confirmed_by: str = Field(min_length=1, max_length=80)


class PorteriaEntryIn(GateEntryIn):
    conductor: str | None = Field(default=None, max_length=120)
    con_directivo: str | None = Field(default=None, max_length=20)
    confirmed_by: str = Field(min_length=1, max_length=80)


class LiveCategory(BaseModel):
    category: str
    total: int
    occupied: int
    free: int


class LivePlaza(BaseModel):
    plaza: int
    capacity: int
    occupants: list[GateEntryOut]


class LiveOut(BaseModel):
    as_of: datetime
    summary: list[LiveCategory]
    plazas: dict[str, list[LivePlaza]]
    oficiales: list[GateEntryOut]


class WeekDay(BaseModel):
    date: date
    entries: list[GateEntryOut]


class WeekOut(BaseModel):
    start: date
    days: list[WeekDay]
