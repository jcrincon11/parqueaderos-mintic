"""Excel descargable del periodo, con la identidad visual institucional.

Se arma desde cero (no sobre la plantilla): una hoja de resumen y una por tipo de vehículo, todas con
la misma estructura: encabezado institucional, tabla con filtros y fila de títulos fija, y la leyenda
del sorteo. Documento Office: Verdana 11 pt en todo, azul #002552, acento ocre #E8A045, hoja carta.
La plantilla_base.xlsx sigue siendo solo la fuente para crear periodos.
"""
from datetime import datetime
from io import BytesIO

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .gate import BOGOTA
from .layout import DAY_FIELDS, Category
from .models import ParkingSlot, Period

# --- Tokens -------------------------------------------------------------------
FONT = "Verdana"
GOV, TIC, GRIS = "FF002552", "FFE8A045", "FF585756"
SORTEO_GREEN = "FF92D050"            # color funcional del sorteo (el mismo de la planilla original)
ZEBRA, RULE, WHITE, INK = "FFF4F6F9", "FFD9DDE3", "FFFFFFFF", "FF1F1F1F"

F_BODY = Font(name=FONT, size=11, color=INK)
F_MUTED = Font(name=FONT, size=11, color=GRIS)
F_ENTITY = Font(name=FONT, size=11, bold=True, color=GOV)
F_TITLE = Font(name=FONT, size=11, bold=True, color=INK)
F_HEAD = Font(name=FONT, size=11, bold=True, color=WHITE)
F_TOTAL = Font(name=FONT, size=11, bold=True, color=INK)

fill = lambda rgb: PatternFill(fill_type="solid", start_color=rgb, end_color=rgb)  # noqa: E731
FILL_HEAD, FILL_SORTEO, FILL_ZEBRA = fill(GOV), fill(SORTEO_GREEN), fill(ZEBRA)
B_ROW = Border(bottom=Side(style="thin", color=RULE))
B_ACCENT = Border(bottom=Side(style="medium", color=TIC))
B_TOTAL = Border(top=Side(style="thin", color=GOV))

ENTITY = "Ministerio de Tecnologías de la Información y las Comunicaciones"
FOOTER = ("Edificio Murillo Toro, Cra. 8a entre calles 12A y 12B, Bogotá D.C., Colombia\n"
          "Conmutador: +57 (601) 344 34 60. Correo: minticresponde@mintic.gov.co")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")
DAY_HEADS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes")
HEAD_ROW = 5                          # filas 1-3 encabezado, 4 aire, 5 títulos de la tabla

# --- Hojas: (categoría, nombre de la hoja, título, columnas) ---------------------
# columna = (título, ancho, función que da el valor)
plaza = lambda s: s.slot_number  # noqa: E731
cupo = lambda s: s.slot_index if s.is_double else None  # noqa: E731
area = lambda s: s.macro_area.name if s.macro_area else None  # noqa: E731
sorteo = lambda s: "Sí" if s.is_sorteo else None  # noqa: E731
day = lambda f: (lambda s: 1 if getattr(s, f) == "1" else getattr(s, f))  # noqa: E731

SHEETS = (
    (Category.CARRO, "Carros", "Carros", (
        ("Plaza", 12, plaza), ("Cupo", 11, cupo), ("Placa", 16, lambda s: s.placa),
        ("Nombre", 34, lambda s: s.nombre), ("Cargo", 20, lambda s: s.cargo),
        ("Dependencia", 34, lambda s: s.dependencia), ("Área en la planilla", 34, lambda s: s.area_label),
        ("Área responsable", 32, area), ("Sorteo", 14, sorteo), ("Observaciones", 30, lambda s: s.observaciones),
    )),
    (Category.MOTO, "Motos", "Motos", (
        ("Plaza", 12, plaza), ("Placa", 14, lambda s: s.placa), ("Nombre", 34, lambda s: s.nombre),
        ("Dependencia", 34, lambda s: s.dependencia), ("Área en la planilla", 26, lambda s: s.area_label),
        ("Área responsable", 32, area), ("Sorteo", 14, sorteo), ("Observaciones", 30, lambda s: s.observaciones),
    )),
    (Category.PATINETA, "Patinetas", "Motos y patinetas eléctricas", (
        ("Plaza", 12, plaza), ("Nombre", 42, lambda s: s.nombre),
        *((h, 17, day(f)) for h, f in zip(DAY_HEADS, DAY_FIELDS)),
        ("Sorteo", 14, sorteo),
    )),
    (Category.BICICLETA, "Bicicletas", "Bicicletas", (
        ("Cupo", 11, plaza), ("Nombre", 36, lambda s: s.nombre), ("Área en la planilla", 40, lambda s: s.area_label),
        ("Área responsable", 32, area), ("Sorteo", 14, sorteo), ("Observaciones", 30, lambda s: s.observaciones),
    )),
)
CENTERED = {"Plaza", "Cupo", "Sorteo", *DAY_HEADS}


def _assigned(s: ParkingSlot) -> bool:
    return bool(s.nombre or s.placa)


def _today() -> str:
    d = datetime.now(BOGOTA)
    return f"{d.day} de {MONTHS[d.month - 1]} de {d.year}"


def _setup(ws: Worksheet, ncols: int, title: str, subtitle: str):
    """Encabezado institucional, impresión carta horizontal y márgenes del manual."""
    last = get_column_letter(ncols)
    for r, (text, font) in enumerate(((ENTITY, F_ENTITY), (title, F_TITLE), (subtitle, F_MUTED)), start=1):
        ws.cell(r, 1, text).font = font
        ws.merge_cells(f"A{r}:{last}{r}")
        ws.row_dimensions[r].height = 18
    for c in range(1, ncols + 1):
        ws.cell(3, c).border = B_ACCENT
    ws.row_dimensions[4].height = 8
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 90
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.top = ws.page_margins.bottom = 0.98
    ws.page_margins.left = ws.page_margins.right = 1.18
    ws.page_margins.header = ws.page_margins.footer = 0.49
    ws.oddHeader.right.text = ENTITY
    ws.oddHeader.right.size, ws.oddHeader.right.font = 8, f"{FONT},Regular"
    ws.oddFooter.left.text = FOOTER
    ws.oddFooter.left.size, ws.oddFooter.left.font = 8, f"{FONT},Regular"
    ws.oddFooter.right.text = "Página &P de &N"
    ws.oddFooter.right.size, ws.oddFooter.right.font = 8, f"{FONT},Regular"


def _head(ws: Worksheet, row: int, heads: list[str], widths: list[int]):
    for i, (h, w) in enumerate(zip(heads, widths), start=1):
        c = ws.cell(row, i, h)
        c.font, c.fill = F_HEAD, FILL_HEAD
        c.alignment = Alignment(horizontal="center" if h in CENTERED else "left", vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 24


def _vehicle_sheet(ws: Worksheet, title: str, cols, slots: list[ParkingSlot], period: Period, note: str | None):
    used = sum(_assigned(s) for s in slots)
    _setup(ws, len(cols), f"{title}, {period.name}",
           f"{len(slots)} cupos, {used} asignados, {len(slots) - used} libres. Generado el {_today()}.")
    heads = [c[0] for c in cols]
    _head(ws, HEAD_ROW, heads, [c[1] for c in cols])
    r = HEAD_ROW
    for i, s in enumerate(slots):
        r += 1
        row_fill = FILL_SORTEO if s.is_sorteo else (FILL_ZEBRA if i % 2 else None)
        for j, (h, _, get) in enumerate(cols, start=1):
            c = ws.cell(r, j, get(s))
            c.font, c.border = F_BODY, B_ROW
            c.alignment = Alignment(horizontal="center" if h in CENTERED else "left",
                                    vertical="top", wrap_text=True)
            if row_fill:
                c.fill = row_fill
    last = get_column_letter(len(cols))
    ws.freeze_panes = f"A{HEAD_ROW + 1}"
    ws.auto_filter.ref = f"A{HEAD_ROW}:{last}{max(r, HEAD_ROW + 1)}"
    ws.print_title_rows = f"{HEAD_ROW}:{HEAD_ROW}"
    # Leyenda: el color nunca va solo, la columna Sorteo dice lo mismo en texto
    r += 2
    ws.cell(r, 1).fill = FILL_SORTEO
    ws.cell(r, 2, "Asignado por sorteo (columna Sorteo = Sí).").font = F_MUTED
    if note:
        ws.cell(r + 1, 2, note).font = F_MUTED


def _summary(ws: Worksheet, period: Period, groups: list[tuple[str, list[ParkingSlot]]]):
    heads = ["Tipo de vehículo", "Cupos", "Asignados", "Libres", "Por sorteo"]
    _setup(ws, len(heads), f"Asignación de parqueaderos, {period.name}",
           f"Resumen por tipo de vehículo. Generado el {_today()}.")
    _head(ws, HEAD_ROW, heads, [34, 12, 14, 12, 14])
    for i in range(2, 6):
        ws.cell(HEAD_ROW, i).alignment = Alignment(horizontal="right", vertical="center")
    ws.freeze_panes = f"A{HEAD_ROW + 1}"
    r = HEAD_ROW
    for title, slots in groups:
        r += 1
        used = sum(_assigned(s) for s in slots)
        vals = (title, len(slots), used, len(slots) - used, sum(s.is_sorteo for s in slots))
        for j, v in enumerate(vals, start=1):
            c = ws.cell(r, j, v)
            c.font, c.border = F_BODY, B_ROW
    r += 1
    first, last = HEAD_ROW + 1, r - 1
    ws.cell(r, 1, "Total")
    for j in range(2, 6):
        col = get_column_letter(j)
        ws.cell(r, j, f"=SUM({col}{first}:{col}{last})")
    for j in range(1, 6):
        ws.cell(r, j).font, ws.cell(r, j).border = F_TOTAL, B_TOTAL
    for row in ws.iter_rows(min_row=first, max_row=r, min_col=2, max_col=5):
        for c in row:
            c.number_format = "#,##0"
    r += 2
    ws.cell(r, 1, "Cada tipo de vehículo tiene su hoja con el detalle por plaza.").font = F_MUTED


def export_workbook(period: Period, slots: list[ParkingSlot]) -> BytesIO:
    wb = openpyxl.Workbook()
    summary = wb.active
    summary.title = "Resumen"
    groups = []
    for cat, sheet, title, cols in SHEETS:
        rows = sorted((s for s in slots if s.category == cat
                       and (s.slot_number is not None or _assigned(s))),   # filas sin N° vacías no se listan
                      key=lambda s: (s.slot_number is None, s.slot_number or 0, s.slot_index, s.excel_row))
        groups.append((title, rows))
        note = period.bici_note if cat == Category.BICICLETA else None
        _vehicle_sheet(wb.create_sheet(sheet), title, cols, rows, period, note)
    _summary(summary, period, groups)
    wb.properties.creator = ENTITY
    wb.properties.title = f"Asignación de parqueaderos, {period.name}"
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
