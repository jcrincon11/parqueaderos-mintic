from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


class PortalInfo(BaseModel):
    area: str
    area_slug: str
    period: PeriodOut | None
    read_only: bool
