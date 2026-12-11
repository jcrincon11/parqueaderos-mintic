"""Excel semanal del control de ingreso, con el formato de la planilla de la Coordinación de Vigilancia.

Una hoja por día (bloques VEHICULOS / MOTOCICLETAS / BICICLETAS a la izquierda y vehículos oficiales a
la derecha) más una hoja final con los ciclistas de la semana. Solo hora de registro: no hay hora de salida.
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
HEAD_FILL = PatternFill(fill_type="solid", start_color="FF3366CC", end_color="FF3366CC")
HEAD_FONT = Font(bold=True, color="FFFFFFFF")
TITLE_FONT = Font(bold=True, color="FF3366CC")
LEFT_HEAD = ("# PARQUEADERO", "PLACA", "NOMBRE", "HORA REGISTRO", "CONFIRMÓ")
RIGHT_HEAD = ("PLACA", "CONDUCTOR", "INGRESA CON DIRECTIVO", "HORA REGISTRO", "CONFIRMÓ")
BLOCKS = (("VEHICULOS", ("CARRO",)), ("MOTOCICLETAS", ("MOTO",)), ("BICICLETAS", ("BICICLETA", "PATINETA")))
WEEK_LETTERS = ("L", "M", "X", "J", "V")


def hora(dt: datetime) -> str:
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


def _day_sheet(wb, d: date, entries: list[GateEntry]):
    ws = wb.create_sheet(sheet_name(d))
    ws["A1"] = d.strftime("%d/%m/%Y")
    ws["A1"].font = Font(bold=True, size=13)
    _head(ws, 3, 1, LEFT_HEAD)
    _head(ws, 3, 7, RIGHT_HEAD)
    row = 4
    for title, cats in BLOCKS:
        ws.cell(row, 1, title).font = TITLE_FONT
        row += 1
        block = sorted((e for e in entries if e.category in cats), key=lambda e: (e.plaza or 0, e.entry_at))
        for e in block:
            placa = None if title == "BICICLETAS" else e.placa
            for i, v in enumerate((e.plaza, placa, e.nombre, hora(e.entry_at), e.entry_confirmed_by)):
                ws.cell(row, 1 + i, v)
            row += 1
    orow = 4
    for e in sorted((e for e in entries if e.category == "OFICIAL"), key=lambda e: e.entry_at):
        for i, v in enumerate((e.placa, e.conductor, e.con_directivo, hora(e.entry_at), e.entry_confirmed_by)):
            ws.cell(orow, 7 + i, v)
        orow += 1
    _widths(ws, {1: 15, 2: 12, 3: 34, 4: 15, 5: 22, 6: 3, 7: 12, 8: 28, 9: 16, 10: 15, 11: 22})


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
    _widths(ws, {1: 34, 2: 30, 3: 5, 4: 5, 5: 5, 6: 5, 7: 5, 8: 12})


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
