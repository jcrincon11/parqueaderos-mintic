"""Lectura de plantilla_base.xlsx -> registros de cupo con coordenada exacta."""
from dataclasses import dataclass, field, asdict
from pathlib import Path

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from .layout import (
    BICI_NOTE_CELL, CAR_SORTEO_SLOTS, DAY_FIELDS, DOUBLE_CAR_SLOTS, GREEN, LAYOUTS,
    Category, SheetLayout,
)
from .normalize import DEFAULT_AREA_SLUG, clean_text, extract_plates, fold, is_moto_sorteo, map_macro_area

SPECIAL_CAR_LABELS = {"DISCAPACITADOS", "VISITANTES", "VEHICULO ELECTRICO", "AGENCIA NACIONAL DIGITAL"}


@dataclass
class SlotRecord:
    sheet_name: str
    excel_row: int
    category: str
    slot_number: int | None
    slot_index: int = 1            # 1 o 2 en plazas dobles de carro
    is_double: bool = False
    area_label: str | None = None  # texto original de la columna de área (limpio)
    macro_area_slug: str | None = None
    is_sorteo: bool = False
    is_fixed: bool = False         # discapacitados, visitantes, eléctrico, agencia, vacías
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

    def as_dict(self):
        return asdict(self)


@dataclass
class ImportResult:
    slots: list[SlotRecord] = field(default_factory=list)
    bici_note: str | None = None
    warnings: list[str] = field(default_factory=list)


def is_green(cell) -> bool:
    f = cell.fill
    return bool(f and f.fill_type == "solid" and f.fgColor is not None
                and f.fgColor.type == "rgb" and f.fgColor.rgb == GREEN)


def _day_value(v) -> str | None:
    v = clean_text(v)
    if v is None:
        return None
    if v.upper() == "DISP":
        return "DISP"
    if v == "1":
        return "1"
    return v  # valor inesperado: se conserva y se reporta


def _parse_sheet(ws: Worksheet, layout: SheetLayout, res: ImportResult) -> list[SlotRecord]:
    out: list[SlotRecord] = []
    for r in range(layout.first_row, layout.last_row + 1):
        raw_num = ws[f"{layout.number_col}{r}"].value
        num = int(raw_num) if isinstance(raw_num, (int, float)) else None
        if raw_num is not None and num is None:
            res.warnings.append(f"{layout.sheet_name!r} fila {r}: N° no numérico {raw_num!r}")

        rec = SlotRecord(sheet_name=layout.sheet_name, excel_row=r,
                         category=layout.category.value, slot_number=num)
        for fname, col in layout.fields.items():
            val = ws[f"{col}{r}"].value
            setattr(rec, fname, _day_value(val) if fname in DAY_FIELDS else clean_text(val))
        if layout.area_label_col:
            rec.area_label = clean_text(ws[f"{layout.area_label_col}{r}"].value)

        green = any(is_green(ws[f"{c}{r}"]) for c in layout.green_cols)
        label_f = fold(rec.area_label)

        if layout.category == Category.CARRO:
            rec.is_sorteo = fold(rec.cargo) == "SORTEO"
            rec.macro_area_slug = map_macro_area(rec.area_label)
            rec.is_fixed = label_f in SPECIAL_CAR_LABELS or (rec.area_label is None and not rec.nombre)
            if green != rec.is_sorteo:
                res.warnings.append(f"VEHICULOS fila {r} plaza {num}: verde={green} pero SORTEO={rec.is_sorteo}")
        elif layout.category == Category.MOTO:
            rec.is_sorteo = is_moto_sorteo(rec.area_label)
            rec.macro_area_slug = map_macro_area(rec.area_label, rec.dependencia)
            if green != rec.is_sorteo:
                res.warnings.append(f"MOTOS fila {r} plaza {num}: verde={green} pero SORTEO={rec.is_sorteo}")
        elif layout.category == Category.PATINETA:
            rec.is_sorteo = green
            # la hoja no tiene columna de área: la administra Subdirección Administrativa
            rec.macro_area_slug = DEFAULT_AREA_SLUG
            for d in DAY_FIELDS:
                v = getattr(rec, d)
                if v not in (None, "1", "DISP"):
                    res.warnings.append(f"PATINETAS fila {r}: valor de día no permitido {v!r}")
        else:  # BICICLETA
            rec.is_sorteo = green
            rec.macro_area_slug = map_macro_area(rec.area_label)
        out.append(rec)
    return out


def _link_double_car_slots(slots: list[SlotRecord], res: ImportResult):
    by_num: dict[int, list[SlotRecord]] = {}
    for s in slots:
        if s.slot_number is not None:
            by_num.setdefault(s.slot_number, []).append(s)
    for num, rows in by_num.items():
        rows.sort(key=lambda s: s.excel_row)
        if len(rows) == 2:
            a, b = rows
            if b.excel_row != a.excel_row + 1:
                res.warnings.append(f"VEHICULOS plaza {num}: filas no consecutivas {a.excel_row},{b.excel_row}")
            for i, s in enumerate(rows, start=1):
                s.slot_index, s.is_double = i, True
            # un sub-cupo sin texto de área hereda la macro-área del otro
            for s, other in ((a, b), (b, a)):
                if s.macro_area_slug is None and other.macro_area_slug:
                    s.macro_area_slug = other.macro_area_slug
                    s.is_fixed = False
        elif len(rows) > 2:
            res.warnings.append(f"VEHICULOS plaza {num}: aparece {len(rows)} veces")
    for s in slots:
        if s.macro_area_slug is None and s.is_fixed:
            s.macro_area_slug = "especiales"


def read_template(path: str | Path) -> ImportResult:
    wb = openpyxl.load_workbook(path)
    res = ImportResult()
    for layout in LAYOUTS:
        if layout.sheet_name not in wb.sheetnames:
            raise ValueError(f"Falta la hoja {layout.sheet_name!r}. Hojas: {wb.sheetnames!r}")
        ws = wb[layout.sheet_name]
        slots = _parse_sheet(ws, layout, res)
        if layout.category == Category.CARRO:
            _link_double_car_slots(slots, res)
        res.slots.extend(slots)
    # Todo cupo sin área reconocible queda a cargo de Subdirección Administrativa
    for s in res.slots:
        if s.macro_area_slug is None:
            s.macro_area_slug = DEFAULT_AREA_SLUG
    sheet, coord = BICI_NOTE_CELL
    res.bici_note = clean_text(wb[sheet][coord].value)
    return res


def bici_note_date(note: str | None) -> str | None:
    """Extrae '25 de Nov de 2026' de la nota de BICICLETAS!H3."""
    if not note:
        return None
    marker = "sorteo del "
    i = note.lower().find(marker)
    return note[i + len(marker):].strip() if i >= 0 else None


__all__ = ["read_template", "SlotRecord", "ImportResult", "bici_note_date", "extract_plates",
           "DOUBLE_CAR_SLOTS", "CAR_SORTEO_SLOTS"]
