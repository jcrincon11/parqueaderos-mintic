import sys, openpyxl
def color(c):
    f = c.fill
    if not f or f.fill_type != "solid": return None
    fg = f.fgColor
    if fg.type == "rgb" and isinstance(fg.rgb, str): return fg.rgb
    if fg.type == "theme": return f"theme{fg.theme}{'+%.2f'%fg.tint if fg.tint else ''}"
    if fg.type == "indexed": return f"idx{fg.indexed}"
    return None
wb = openpyxl.load_workbook(sys.argv[1])
for ws in wb.worksheets:
    print(f"\n=== {ws.title!r} dims={ws.dimensions} merged={list(map(str, ws.merged_cells.ranges))}")
    for row in ws.iter_rows():
        cells = []
        for c in row:
            col = color(c)
            if c.value is None and not col: continue
            cells.append(f"{c.column_letter}={c.value!r}" + (f"<{col}>" if col else ""))
        if cells: print(f"  r{row[0].row}:", " | ".join(cells))
