"""Excel semanal del control de ingreso, con el formato de la planilla de la Coordinación de Vigilancia.

Una hoja por día (bloques VEHICULOS / MOTOCICLETAS / BICICLETAS a la izquierda y vehículos oficiales a
la derecha) más una hoja final con los ciclistas de la semana. La hora de salida queda vacía si nadie la registró.
"""
from collections import OrderedDict
from datetime import date, datetime, timezone
from io import BytesIO

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .gate import BOGOTA
from .models import GateEntry
from .normalize import fold

MESES = ("ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
         "OCTUBRE", "NOVIEMBRE", "DICIEMBRE")
# Identidad visual: Verdana 11 en documentos Office; azul institucional #002552
FONT = "Verdana"
HEAD_FILL = PatternFill(fill_type="solid", start_color="FF002552", end_color="FF002552")
HEAD_FONT = Font(name=FONT, size=11, bold=True, color="FFFFFFFF")
TITLE_FONT = Font(name=FONT, size=11, bold=True, color="FF002552")
LEFT_HEAD = ("# PARQUEADERO", "PLACA", "NOMBRE", "HORA REGISTRO", "HORA SALIDA", "CONFIRMÓ")
RIGHT_HEAD = ("PLACA", "CONDUCTOR", "INGRESA CON DIRECTIVO", "HORA REGISTRO", "HORA SALIDA", "CONFIRMÓ")
RIGHT_COL = len(LEFT_HEAD) + 2   # una columna vacía de separación
BLOCKS = (("VEHICULOS", ("CARRO",)), ("MOTOCICLETAS", ("MOTO",)), ("BICICLETAS", ("BICICLETA", "PATINETA")))
WEEK_LETTERS = ("L", "M", "X", "J", "V")


def hora(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BOGOTA).strftime("%I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")


def sheet_name(d: date) -> str:
    return f"{d.day:02d} {MESES[d.month - 1]}"


def _head(ws, row: int, col: int, values: tuple[str, ...]):
    for i, v in enumerate(values):
        c = ws.cell(row, col + i, v)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _widths(ws, widths: dict[int, int]):
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def _finish(ws):
    """Verdana 11 en todas las celdas sin estilo propio y márgenes de impresión institucionales."""
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None and c.font.name != FONT:
                c.font = Font(name=FONT, size=11, bold=c.font.b)
    ws.page_margins.top = ws.page_margins.bottom = 0.98
    ws.page_margins.left = ws.page_margins.right = 1.18
    ws.page_margins.header = ws.page_margins.footer = 0.49


def _day_sheet(wb, d: date, entries: list[GateEntry]):
    ws = wb.create_sheet(sheet_name(d))
    ws["A1"] = d.strftime("%d/%m/%Y")
    ws["A1"].font = Font(name=FONT, size=11, bold=True)
    _head(ws, 3, 1, LEFT_HEAD)
    _head(ws, 3, RIGHT_COL, RIGHT_HEAD)
    row = 4
    for title, cats in BLOCKS:
        ws.cell(row, 1, title).font = TITLE_FONT
        row += 1
        block = sorted((e for e in entries if e.category in cats), key=lambda e: (e.plaza or 0, e.entry_at))
        for e in block:
            placa = None if title == "BICICLETAS" else e.placa
            for i, v in enumerate((e.plaza, placa, e.nombre, hora(e.entry_at), hora(e.released_at),
                                   e.entry_confirmed_by)):
                ws.cell(row, 1 + i, v)
            row += 1
    orow = 4
    for e in sorted((e for e in entries if e.category == "OFICIAL"), key=lambda e: e.entry_at):
        for i, v in enumerate((e.placa, e.conductor, e.con_directivo, hora(e.entry_at), hora(e.released_at),
                               e.entry_confirmed_by)):
            ws.cell(orow, RIGHT_COL + i, v)
        orow += 1
    _widths(ws, {1: 17, 2: 13, 3: 38, 4: 17, 5: 17, 6: 24, 7: 3, 8: 13, 9: 30, 10: 18, 11: 17, 12: 17, 13: 24})
    _finish(ws)


def _bike_sheet(wb, days: list[tuple[date, list[GateEntry]]]):
    ws = wb.create_sheet("BICICLETAS (SEMANA)")
    _head(ws, 1, 1, ("NOMBRE", "DEPENDENCIA") + WEEK_LETTERS + ("TOTAL DÍAS",))
    people: "OrderedDict[str, dict]" = OrderedDict()
    for d, entries in days:
        for e in entries:
            if e.category != "BICICLETA":
                continue
            p = people.setdefault(fold(e.nombre), {"nombre": e.nombre, "dep": e.dependencia, "days": set()})
            p["dep"] = p["dep"] or e.dependencia
            p["days"].add(d)
    for r, p in enumerate(sorted(people.values(), key=lambda p: fold(p["nombre"])), start=2):
        ws.cell(r, 1, p["nombre"])
        ws.cell(r, 2, p["dep"])
        for d in p["days"]:
            if d.weekday() < 5:
                ws.cell(r, 3 + d.weekday(), "X").alignment = Alignment(horizontal="center")
        ws.cell(r, 8, len(p["days"])).alignment = Alignment(horizontal="center")
    _widths(ws, {1: 38, 2: 32, 3: 6, 4: 6, 5: 6, 6: 6, 7: 6, 8: 14})
    _finish(ws)


def export_week(days: list[tuple[date, list[GateEntry]]]) -> BytesIO:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for d, entries in days:
        _day_sheet(wb, d, entries)
    _bike_sheet(wb, days)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
