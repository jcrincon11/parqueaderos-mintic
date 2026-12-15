"""Verifica la lectura de plantilla_base.xlsx contra las reglas de la especificación.

Uso:  python scripts/verify_excel.py [ruta.xlsx]
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.excel_import import read_template, bici_note_date  # noqa: E402
from app.layout import CAR_SORTEO_SLOTS, DOUBLE_CAR_SLOTS, LAYOUTS  # noqa: E402
from app.normalize import extract_plates  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "plantilla_base.xlsx"
res = read_template(path)
ok = fail = 0


def check(cond, msg):
    global ok, fail
    print(("  [OK]   " if cond else "  [FALLA] ") + msg)
    ok, fail = ok + bool(cond), fail + (not cond)


by_sheet = defaultdict(list)
for s in res.slots:
    by_sheet[s.sheet_name].append(s)

print(f"\nArchivo: {path}\nCupos leídos: {len(res.slots)}")
for l in LAYOUTS:
    print(f"  {l.sheet_name!r:32} filas {l.first_row}-{l.last_row} -> {len(by_sheet[l.sheet_name])} cupos")

# ---------------- VEHICULOS ----------------
print("\n== 'VEHICULOS ' ==")
cars = by_sheet["VEHICULOS "]
nums = sorted({s.slot_number for s in cars if s.slot_number})
check(len(cars) == 82, f"82 filas (2..83): {len(cars)}")
check(not set(range(56, 68)) & set(nums), "No existen plazas 56-67")
check(set(nums) == set(range(1, 56)) | set(range(68, 80)), f"Plazas 1-55 y 68-79 ({len(nums)} números)")
row66 = next(s for s in cars if s.excel_row == 66)
row67 = next(s for s in cars if s.excel_row == 67)
check(row66.slot_number == 55 and row67.slot_number == 68, "Fila 66 = plaza 55, fila 67 = plaza 68")
doubles = {s.slot_number for s in cars if s.is_double}
check(doubles == DOUBLE_CAR_SLOTS, f"15 plazas dobles: {sorted(doubles)}")
p11 = sorted((s.excel_row, s.slot_index) for s in cars if s.slot_number == 11)
check(p11 == [(12, 1), (13, 2)], f"Plaza 11 = filas 12 (Cupo 1) y 13 (Cupo 2): {p11}")
sorteo = {s.slot_number for s in cars if s.is_sorteo}
check(sorteo == CAR_SORTEO_SLOTS, f"Plazas SORTEO (verde #92D050): {sorted(sorteo)}")
labels = {s.slot_number: s.area_label for s in cars if s.slot_index == 1}
check(labels[1] == labels[2] == "DISCAPACITADOS", "1-2 DISCAPACITADOS")
check(all(labels[n] == "VISITANTES" for n in range(3, 7)), "3-6 VISITANTES")
check(labels[10] == "SECRETARIA GENERAL" and labels[71] is not None, "10 (Secretaría General) y 71 con área (dic. 2026)")
check(labels[33] == labels[34] == "VEHICULO ELECTRICO", "33-34 VEHICULO ELECTRICO")
check(labels[70] == "AGENCIA NACIONAL DIGITAL", "70 AGENCIA NACIONAL DIGITAL")
r38 = next(s for s in cars if s.excel_row == 38)
check(extract_plates(r38.placa) == ["BWC261", "BTW667", "UUO928"], f"Fila 38 multiplaca: {r38.placa!r} -> {extract_plates(r38.placa)}")
r64 = next(s for s in cars if s.excel_row == 64)
check(extract_plates(r64.placa) == ["NJS782"], f"Fila 64 con nota: {r64.placa!r} -> {extract_plates(r64.placa)}")
check(not any("\xa0" in (getattr(s, f) or "") for s in res.slots
              for f in ("placa", "nombre", "area_label", "dependencia")), "Sin caracteres \\xa0 tras limpieza")

# ---------------- PATINETAS ----------------
print("\n== 'MOTO Y PATINETAS ELECTRICAS' ==")
pat = by_sheet["MOTO Y PATINETAS ELECTRICAS"]
check([s.slot_number for s in pat] == list(range(1, 14)), "Plazas 1-13 en filas 3-15")
vals = Counter(getattr(s, d) for s in pat for d in ("day_mon", "day_tue", "day_wed", "day_thu", "day_fri"))
check(set(vals) <= {"1", "DISP"}, f"Días solo '1'/'DISP': {dict(vals)}")

# ---------------- MOTOS ----------------
print("\n== 'MOTOS ' ==")
motos = by_sheet["MOTOS "]
check([s.slot_number for s in motos[:54]] == list(range(1, 55)), "Plazas 1-54 en filas 2-55")
tail = motos[54:]
check([(s.excel_row, s.slot_number) for s in tail] == [(56, None), (57, None), (58, None)],
      "Filas 56-58 preservadas con N° vacío")
for s in tail:
    print(f"         fila {s.excel_row}: {s.area_label!r} | {s.placa!r} | {s.nombre!r}")
ms = sorted((s.excel_row, s.area_label) for s in motos if s.is_sorteo)
print(f"         {len(ms)} cupos SORTEO: {sorted({l for _, l in ms})}")

# ---------------- BICICLETAS ----------------
print("\n== 'BICICLETAS' ==")
bic = by_sheet["BICICLETAS"]
check([s.slot_number for s in bic] == list(range(1, 39)), "Cupos 1-38 en filas 2-39")
check(all(s.nombre for s in bic[:30]) and not any(s.nombre for s in bic[30:]), "1-30 asignados, 31-38 libres")
print(f"         Nota H3: {res.bici_note!r} -> fecha {bici_note_date(res.bici_note)!r}")
print(f"         Ganadores sorteo (verde): {[s.slot_number for s in bic if s.is_sorteo]}")

# ---------------- Normalización ----------------
print("\n== Normalización de Macro-Áreas ==")
cnt = Counter((s.category, s.macro_area_slug) for s in res.slots)
for (cat, slug), n in sorted(cnt.items(), key=lambda x: (x[0][0], str(x[0][1]))):
    print(f"  {cat:10} {str(slug):30} {n}")
variants = defaultdict(set)
for s in res.slots:
    if s.macro_area_slug and s.area_label:
        variants[s.macro_area_slug].add(s.area_label)
print("\n  Variantes de texto agrupadas:")
for slug, vs in sorted(variants.items()):
    print(f"   {slug}: {sorted(vs)}")
print()
check(all(s.macro_area_slug for s in res.slots), "Ningún cupo queda sin macro-área")
check(all(s.macro_area_slug == "subdireccion-administrativa" for s in pat),
      "13 patinetas -> Subdirección Administrativa (por defecto)")
from app.normalize import map_macro_area  # noqa: E402
print("\n  Asignados por defecto a Subdirección Administrativa (sin área reconocible):")
for s in res.slots:
    if s.category == "PATINETA" or s.macro_area_slug != "subdireccion-administrativa":
        continue
    if map_macro_area(s.area_label, s.dependencia if s.category == "MOTO" else None):
        continue
    if s.category == "CARRO":
        continue  # sub-cupos dobles que heredan área
    print(f"   {s.sheet_name!r} fila {s.excel_row} N°{s.slot_number}: área={s.area_label!r} nombre={s.nombre!r}")

# ---------------- Duplicados ----------------
print("\n== Placas duplicadas ==")
seen = defaultdict(list)
for s in res.slots:
    for p in extract_plates(s.placa):
        seen[p].append(f"{s.sheet_name.strip()}!fila{s.excel_row}")
for p, where in seen.items():
    if len(where) > 1:
        print(f"  {p}: {where}")

if res.warnings:
    print("\n== Advertencias del parser ==")
    for w in res.warnings:
        print("  ", w)

print(f"\nResultado: {ok} OK, {fail} fallas")
sys.exit(1 if fail else 0)
