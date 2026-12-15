"""Mapa exacto de `plantilla_base.xlsx`.

Cada hoja se describe por: rango de filas de datos, columna del número de plaza,
y qué columna del Excel corresponde a cada campo lógico del cupo.
Ninguna otra celda se toca al exportar.
"""
from dataclasses import dataclass, field
from enum import StrEnum


class Category(StrEnum):
    CARRO = "CARRO"
    MOTO = "MOTO"
    PATINETA = "PATINETA"
    BICICLETA = "BICICLETA"


GREEN = "FF92D050"
DAY_FIELDS = ("day_mon", "day_tue", "day_wed", "day_thu", "day_fri")


@dataclass(frozen=True)
class SheetLayout:
    sheet_name: str              # nombre EXACTO (con espacios finales)
    category: Category
    first_row: int
    last_row: int
    number_col: str
    # campo lógico -> columna. Solo estas celdas se escriben al exportar.
    fields: dict[str, str]
    # columna con el texto de área original (solo lectura para áreas)
    area_label_col: str | None
    # columnas que se pintan de verde cuando el cupo es de sorteo
    green_cols: tuple[str, ...]
    expected_numbers: tuple[int, ...] = field(default=())


VEHICULOS = SheetLayout(
    sheet_name="VEHICULOS ",
    category=Category.CARRO,
    first_row=2,
    last_row=83,
    number_col="A",
    fields={"placa": "B", "cargo": "D", "dependencia": "E", "nombre": "F", "observaciones": "G"},
    area_label_col="C",
    green_cols=("A", "B", "C", "D", "E", "F"),
    expected_numbers=tuple(list(range(1, 56)) + list(range(68, 80))),
)

PATINETAS = SheetLayout(
    sheet_name="MOTO Y PATINETAS ELECTRICAS",
    category=Category.PATINETA,
    first_row=3,
    last_row=15,
    number_col="D",
    fields={"nombre": "E", "day_mon": "F", "day_tue": "G", "day_wed": "H", "day_thu": "I", "day_fri": "J"},
    area_label_col=None,
    green_cols=("D",),
    expected_numbers=tuple(range(1, 14)),
)

MOTOS = SheetLayout(
    sheet_name="MOTOS ",
    category=Category.MOTO,
    first_row=2,
    last_row=58,
    number_col="D",
    fields={"dependencia": "F", "placa": "G", "nombre": "H", "observaciones": "I"},
    area_label_col="E",
    green_cols=("D", "E", "F", "G", "H", "I"),
    expected_numbers=tuple(range(1, 55)),
)

BICICLETAS = SheetLayout(
    sheet_name="BICICLETAS",
    category=Category.BICICLETA,
    first_row=2,
    last_row=39,
    number_col="D",
    fields={"nombre": "F", "observaciones": "G"},
    area_label_col="E",
    green_cols=("F", "G"),
    expected_numbers=tuple(range(1, 39)),
)

LAYOUTS: tuple[SheetLayout, ...] = (VEHICULOS, PATINETAS, MOTOS, BICICLETAS)
LAYOUT_BY_SHEET = {l.sheet_name: l for l in LAYOUTS}

# Plazas dobles de VEHICULOS (2 filas consecutivas = Sub-cupo 1 y 2)
DOUBLE_CAR_SLOTS = frozenset({11, 12, 13, 14, 15, 25, 29, 32, 53, 55, 69, 72, 75, 78, 79})
CAR_SORTEO_SLOTS = frozenset({11, 14, 25, 33, 34, 75, 79})  # en la 75 solo el Cupo 1

BICI_NOTE_CELL = ("BICICLETAS", "H3")
BICI_NOTE_TEMPLATE = "Nota: resaltados en color verde inscritos/ganadores sorteo del {fecha}"

# Campos que el enlace de área puede editar, por categoría
AREA_EDITABLE = {
    Category.CARRO: ("placa", "cargo", "dependencia", "nombre", "observaciones"),
    Category.MOTO: ("dependencia", "placa", "nombre", "observaciones"),
    Category.PATINETA: ("nombre",) + DAY_FIELDS,
    Category.BICICLETA: ("area_label", "nombre", "observaciones"),  # E: ÁREA (texto)
}
