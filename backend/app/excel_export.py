"""Excel descargable del periodo, con la identidad visual institucional y listo para imprimir.

Se arma desde cero (no sobre la plantilla): un Resumen y una hoja por tipo de vehículo, todas con la
misma estructura: banda institucional, título del periodo, tabla con filtros y títulos fijos, leyenda.
Documento Office: Verdana 11 pt en todo, azul #002552, acento ocre #E8A045 (manual de identidad).

Impresión: carta horizontal con los márgenes del manual. Los anchos de columna están medidos para que
cada tabla quepa a lo ancho de la hoja a 80 % o más (1 unidad de ancho ≈ 5,4 pt; área útil ≈ 622 pt),
así la letra impresa nunca baja de ~9 pt. Los títulos de la tabla se repiten en cada página.
La plantilla_base.xlsx sigue siendo solo la fuente para crear periodos.
"""
from collections import Counter
from datetime import datetime
from io import BytesIO

import openpyxl
from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .gate import BOGOTA
from .layout import DAY_FIELDS, Category
from .models import ParkingSlot, Period

# --- Tokens -------------------------------------------------------------------
FONT = "Verdana"
GOV, GOV_TINT, TIC, TIC_TINT, TIC_INK = "FF002552", "FFE6EBF2", "FFE8A045", "FFFDF4E8", "FF8A5512"
GRIS, INK, WHITE, RULE, ZEBRA = "FF585756", "FF1F1F1F", "FFFFFFFF", "FFD5DAE1", "FFF6F7F9"
SORTEO, SORTEO_TINT = "FF92D050", "FFE7F3DA"   # verde funcional del sorteo (planilla original) y su tinte


def _font(color=INK, bold=False, italic=False):
    return Font(name=FONT, size=11, color=color, bold=bold, italic=italic)


def _fill(rgb):
    return PatternFill(fill_type="solid", start_color=rgb, end_color=rgb)


F_BODY, F_MUTED, F_EMPTY = _font(), _font(GRIS), _font(GRIS, italic=True)
F_BAND, F_TITLE, F_HEAD = _font(WHITE, bold=True), _font(GOV, bold=True), _font(WHITE, bold=True)
F_TOTAL, F_SORTEO, F_DISP = _font(bold=True), _font(INK, bold=True), _font(TIC_INK)
thin = lambda c: Side(style="thin", color=c)  # noqa: E731
B_ROW = Border(bottom=thin(RULE))
B_TOTAL = Border(top=Side(style="medium", color=GOV), bottom=thin(RULE))

ENTITY = "Ministerio de Tecnologías de la Información y las Comunicaciones"
FOOTER = ("Edificio Murillo Toro, Cra. 8a entre calles 12A y 12B, Bogotá D.C.\n"
          "Conmutador: +57 (601) 344 34 60. Correo: minticresponde@mintic.gov.co")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")
SHORT = ("Carros", "Motos", "Patinetas", "Bicicletas")   # títulos cortos en la tabla por área
DAY_HEADS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes")
HEAD_ROW = 6          # 1 banda, 2 filete ocre, 3 título, 4 resumen, 5 aire, 6 títulos de la tabla


# --- Columnas: (título, ancho, alineación, valor) -----------------------------------
def _nombre(s: ParkingSlot):
    if s.nombre:
        return s.nombre
    if s.placa:
        return None
    # Cupo sin persona: se dice qué es, en gris (ver _row)
    return (s.area_label or "Plaza fija").capitalize() if s.is_fixed else "Libre"


plaza = ("Plaza", 7, "center", lambda s: s.slot_number)
nombre = ("Nombre", 27, "left", _nombre)
placa = ("Placa", 13, "left", lambda s: s.placa)
responsable = ("Área responsable", 28, "left", lambda s: s.macro_area.name if s.macro_area else None)
sorteo = ("Sorteo", 9, "center", lambda s: "Sí" if s.is_sorteo else None)
obs = lambda w: ("Notas", w, "left", lambda s: s.observaciones)  # noqa: E731
day = lambda h, f: (h, 12, "center", lambda s: 1 if getattr(s, f) == "1" else getattr(s, f))  # noqa: E731

SHEETS = (
    (Category.CARRO, "Carros", "Carros", (
        plaza, placa, nombre,
        ("Cargo", 18, "left", lambda s: s.cargo), ("Dependencia", 22, "left", lambda s: s.dependencia),
        responsable, sorteo, obs(16),
    )),
    (Category.MOTO, "Motos", "Motos", (
        plaza, placa, ("Nombre", 28, "left", _nombre), ("Dependencia", 26, "left", lambda s: s.dependencia),
        responsable, sorteo, obs(14),
    )),
    (Category.PATINETA, "Patinetas", "Motos y patinetas eléctricas", (
        plaza, ("Nombre", 34, "left", _nombre), *(day(h, f) for h, f in zip(DAY_HEADS, DAY_FIELDS)), sorteo,
    )),
    (Category.BICICLETA, "Bicicletas", "Bicicletas", (
        ("Cupo", 8, "center", lambda s: s.slot_number), ("Nombre", 30, "left", _nombre),
        ("Dependencia", 30, "left", lambda s: s.area_label), responsable, sorteo, obs(16),
    )),
)


def _assigned(s: ParkingSlot) -> bool:
    return bool(s.nombre or s.placa)


def _today() -> str:
    d = datetime.now(BOGOTA)
    return f"{d.day} de {MONTHS[d.month - 1]} de {d.year}"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


# --- Piezas comunes -------------------------------------------------------------
def _chrome(ws: Worksheet, ncols: int, title: str, summary: str, tab: str):
    """Banda institucional, título, resumen y configuración de impresión."""
    last = get_column_letter(ncols)
    ws.cell(1, 1, ENTITY).font = F_BAND
    ws.cell(3, 1, title).font = F_TITLE
    ws.cell(4, 1, summary).font = F_MUTED
    for c in range(1, ncols + 1):
        ws.cell(1, c).fill = _fill(GOV)
        ws.cell(2, c).fill = _fill(TIC)
    for r in (1, 3, 4):
        ws.merge_cells(f"A{r}:{last}{r}")
    ws.cell(1, 1).alignment = Alignment(vertical="center", indent=1)
    for r, h in ((1, 30), (2, 4), (3, 24), (4, 18), (5, 10)):
        ws.row_dimensions[r].height = h

    ws.sheet_properties.tabColor = tab
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 90
    ps = ws.page_setup
    ps.paperSize, ps.orientation = ws.PAPERSIZE_LETTER, "landscape"
    ps.fitToWidth, ps.fitToHeight = 1, 0          # una página de ancho, las que haga falta de alto
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    m = ws.page_margins                            # manual: 2,5 cm arriba/abajo, 3 cm a los lados
    m.top = m.bottom = 0.98
    m.left = m.right = 1.18
    m.header = m.footer = 0.49
    ws.print_area = f"A1:{last}{ws.max_row}"
    # La primera página ya lleva la banda; las demás repiten la entidad arriba
    # Pie en cada página: contacto institucional a la izquierda; hoja y página a la derecha
    ws.oddFooter.left.text, ws.oddFooter.left.size, ws.oddFooter.left.font = FOOTER, 8, f"{FONT},Regular"
    ws.oddFooter.right.text = f"{title}\nPágina &P de &N"
    ws.oddFooter.right.size, ws.oddFooter.right.font = 8, f"{FONT},Regular"


def _head(ws: Worksheet, row: int, cols):
    for i, (h, w, align, _) in enumerate(cols, start=1):
        c = ws.cell(row, i, h)
        c.font, c.fill = F_HEAD, _fill(GOV)
        c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True,
                                indent=1 if align == "left" else 0)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 30


def _chars(word: str) -> float:
    """Ancho aproximado en unidades de columna (Verdana 11: mayúsculas ~1,45, resto ~1,1)."""
    return sum(1.45 if ch.isupper() else 1.1 for ch in word)


def _lines(text, width: float) -> int:
    """Líneas que ocupa un texto con ajuste de línea, partiendo por palabras como Excel."""
    if text is None:
        return 1
    usable, n = max(width - 2.5, 1), 0
    for seg in str(text).split("\n"):
        n, cur = n + 1, 0.0
        for w in seg.split():
            ww = _chars(w)
            if cur and cur + 0.6 + ww > usable:
                n, cur = n + 1, 0.0
            cur = ww if not cur else cur + 0.6 + ww
            while cur > usable:          # palabra más larga que la columna
                n, cur = n + 1, cur - usable
    return max(n, 1)


def _row(ws: Worksheet, r: int, cols, s: ParkingSlot, zebra: bool):
    # Alto explícito con aire arriba y abajo (Excel deja las filas ajustadas pegadas al texto)
    ws.row_dimensions[r].height = 6 + 14 * max(_lines(get(s), w) for _, w, _, get in cols)
    base = _fill(SORTEO_TINT) if s.is_sorteo else (_fill(ZEBRA) if zebra else None)
    for j, (h, _, align, get) in enumerate(cols, start=1):
        v = get(s)
        c = ws.cell(r, j, v)
        c.border = B_ROW
        c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True,
                                indent=1 if align == "left" else 0)
        c.font = F_BODY
        if base:
            c.fill = base
        if h == "Nombre" and not s.nombre and v:
            c.font = F_EMPTY
        elif h == "Sorteo" and v:
            c.fill, c.font = _fill(SORTEO), F_SORTEO
        elif h in DAY_HEADS and v == "DISP":
            c.fill, c.font = _fill(TIC_TINT), F_DISP
        elif h == "Plaza" and s.is_double and s.slot_index == 2:   # 2.º cupo de una plaza doble
            c.font = F_MUTED


def _legend(ws: Worksheet, r: int, items: list[tuple[str | None, str]]):
    for i, (rgb, text) in enumerate(items):
        if rgb:
            ws.cell(r + i, 1).fill = _fill(rgb)
            ws.cell(r + i, 1).border = Border(left=thin(WHITE), right=thin(WHITE), top=thin(WHITE),
                                              bottom=thin(WHITE))
        ws.cell(r + i, 2, text).font = F_MUTED


def _vehicle_sheet(ws: Worksheet, title: str, cols, slots: list[ParkingSlot], period: Period,
                   note: str | None):
    used = sum(_assigned(s) for s in slots)
    n_sorteo = sum(s.is_sorteo for s in slots)
    summary = (f"{_plural(len(slots), 'cupo', 'cupos')}: {used} asignados y "
               f"{_plural(len(slots) - used, 'libre', 'libres')}. {n_sorteo} por sorteo. "
               f"Generado el {_today()}.")
    _head(ws, HEAD_ROW, cols)
    r = HEAD_ROW
    for i, s in enumerate(slots):
        r += 1
        _row(ws, r, cols, s, zebra=bool(i % 2))
    last = get_column_letter(len(cols))
    ws.freeze_panes = f"A{HEAD_ROW + 1}"
    ws.auto_filter.ref = f"A{HEAD_ROW}:{last}{max(r, HEAD_ROW + 1)}"
    ws.print_title_rows = f"{HEAD_ROW}:{HEAD_ROW}"
    legend = [(SORTEO, "Asignado por sorteo (columna Sorteo).")]
    if any(s.is_double for s in slots):
        legend += [(None, "Las plazas dobles aparecen en dos filas con el mismo número: una por cupo.")]
    if any(c[0] in DAY_HEADS for c in cols):
        legend += [(TIC_TINT, "DISP: el cupo queda disponible ese día. 1: el titular lo usa.")]
    if note:
        legend += [(None, note)]
    _legend(ws, r + 2, legend)
    _chrome(ws, len(cols), f"{title}, {period.name}", summary, GOV)


def _summary(ws: Worksheet, period: Period, groups: list[tuple[str, list[ParkingSlot]]]):
    heads = [("Tipo de vehículo", 44, "left"), ("Cupos", 11, "right"), ("Asignados", 13, "right"),
             ("Libres", 13, "right"), ("Por sorteo", 13, "right"), ("Ocupación", 14, "right")]
    total = sum(len(s) for _, s in groups)
    used = sum(_assigned(x) for _, s in groups for x in s)
    _head(ws, HEAD_ROW, [(h, w, a, None) for h, w, a in heads])
    r = HEAD_ROW
    for title, slots in groups:
        r += 1
        u = sum(_assigned(s) for s in slots)
        vals = (title, len(slots), u, len(slots) - u, sum(s.is_sorteo for s in slots), f"=IFERROR(C{r}/B{r},0)")
        for j, v in enumerate(vals, start=1):
            c = ws.cell(r, j, v)
            c.font, c.border = F_BODY, B_ROW
            c.alignment = Alignment(horizontal=heads[j - 1][2], vertical="center",
                                    indent=1 if j == 1 else 0)
        ws.row_dimensions[r].height = 22
    first, last = HEAD_ROW + 1, r
    r += 1
    ws.cell(r, 1, "Total")
    for j in range(2, 6):
        col = get_column_letter(j)
        ws.cell(r, j, f"=SUM({col}{first}:{col}{last})")
    ws.cell(r, 6, f"=IFERROR(C{r}/B{r},0)")
    for j in range(1, 7):
        c = ws.cell(r, j)
        c.font, c.border = F_TOTAL, B_TOTAL
        c.alignment = Alignment(horizontal=heads[j - 1][2], vertical="center", indent=1 if j == 1 else 0)
    ws.row_dimensions[r].height = 24
    for row in ws.iter_rows(min_row=first, max_row=r, min_col=2, max_col=5):
        for c in row:
            c.number_format = "#,##0"
    for c in ws[f"F{first}:F{r}"]:
        c[0].number_format = "0%"
    ws.conditional_formatting.add(f"F{first}:F{last}", DataBarRule(
        start_type="num", start_value=0, end_type="num", end_value=1, color=TIC[2:]))

    # Cupos a cargo de cada área responsable, por tipo de vehículo
    r += 3
    ws.cell(r, 1, "Cupos a cargo de cada área").font = F_TITLE
    ws.row_dimensions[r].height = 22
    r += 1
    area_heads = [("Área responsable", 44, "left")] + [(t, 0, "right") for t in SHORT] + [("Total", 14, "right")]
    head_r = r
    for i, (h, _, a) in enumerate(area_heads, start=1):
        c = ws.cell(r, i, h)
        c.font, c.fill = _font(GOV, bold=True), _fill(GOV_TINT)
        c.alignment = Alignment(horizontal=a, vertical="center", wrap_text=True, indent=1 if i == 1 else 0)
    ws.row_dimensions[r].height = 30
    counts = [Counter(s.macro_area.name if s.macro_area else "Sin área" for s in slots) for _, slots in groups]
    names = sorted(set().union(*counts))
    for name in names:
        r += 1
        vals = [name] + [c.get(name) or None for c in counts] + [f"=SUM(B{r}:E{r})"]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(r, j, v)
            c.font, c.border = F_BODY, B_ROW
            c.alignment = Alignment(horizontal=area_heads[j - 1][2], vertical="center", indent=1 if j == 1 else 0)
        ws.row_dimensions[r].height = 20
    ws.conditional_formatting.add(f"F{head_r + 1}:F{r}", CellIsRule(operator="greaterThan", formula=["0"],
                                                                    font=_font(GOV, bold=True)))
    r += 2
    ws.cell(r, 1, "Cada tipo de vehículo tiene su hoja con el detalle por plaza.").font = F_MUTED
    _chrome(ws, len(heads), f"Asignación de parqueaderos, {period.name}",
            f"{total} cupos en total: {used} asignados y {total - used} libres. Generado el {_today()}.", TIC)


def _one_page(ws: Worksheet):
    """El Resumen siempre cabe en una sola hoja."""
    ws.page_setup.fitToHeight = 1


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
    _one_page(summary)
    wb.properties.creator = ENTITY
    wb.properties.title = f"Asignación de parqueaderos, {period.name}"
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
