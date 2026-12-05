"""Exportación fiel: abre la plantilla y sobrescribe SOLO las celdas editables."""
from io import BytesIO
from pathlib import Path

import openpyxl
from openpyxl.styles import PatternFill

from .excel_import import is_green
from .layout import BICI_NOTE_CELL, DAY_FIELDS, LAYOUT_BY_SHEET, Category
from .models import ParkingSlot
from .normalize import clean_text

GREEN_FILL = PatternFill(fill_type="solid", start_color="FF92D050", end_color="FF92D050")
NO_FILL = PatternFill(fill_type=None)


def _template_is_sorteo(ws, layout, row: int) -> bool:
    """Estado de sorteo según la plantilla (misma regla que la importación)."""
    if layout.category == Category.CARRO:
        return str(ws[f"D{row}"].value or "").strip().upper() == "SORTEO"
    if layout.category == Category.MOTO:
        return "SORTEO" in str(ws[f"E{row}"].value or "").upper().split()
    return is_green(ws[f"{layout.green_cols[0]}{row}"])


def _cell_value(field: str, value: str | None):
    if value is None or value == "":
        return None
    if field in DAY_FIELDS and value == "1":
        return 1  # el original guarda el entero 1, no el texto
    return value


def export_workbook(template: Path, slots: list[ParkingSlot], bici_note: str | None) -> BytesIO:
    wb = openpyxl.load_workbook(template)
    for s in slots:
        layout = LAYOUT_BY_SHEET[s.sheet_name]
        ws = wb[s.sheet_name]
        r = s.excel_row
        was_sorteo = _template_is_sorteo(ws, layout, r)  # antes de escribir valores
        cols = dict(layout.fields)
        if layout.area_label_col:
            cols["area_label"] = layout.area_label_col
        for field, col in cols.items():
            cell = ws[f"{col}{r}"]
            new = getattr(s, field) or None
            # Se escribe solo si el dato cambió: lo no editado queda byte a byte como el original
            if clean_text(cell.value) != new:
                cell.value = _cell_value(field, new)

        # Relleno verde: solo se toca si el estado de sorteo cambió respecto a la plantilla,
        # así se preservan intactos los colores originales del resto de filas.
        if s.is_sorteo != was_sorteo:
            for col in layout.green_cols:
                ws[f"{col}{r}"].fill = GREEN_FILL if s.is_sorteo else NO_FILL

    if bici_note is not None:
        sheet, coord = BICI_NOTE_CELL
        wb[sheet][coord].value = bici_note

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
