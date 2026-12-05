import os
import tempfile
from io import BytesIO
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["ADMIN_TOKEN"] = "t"

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import TEMPLATE_PATH  # noqa: E402
from app.main import app  # noqa: E402
from app.normalize import extract_plates, normalize_plate_input  # noqa: E402

H = {"X-Admin-Token": "t"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        r = c.post("/api/periods", json={"year": 2026, "month": 12, "source": "template"}, headers=H)
        assert r.status_code == 201, r.text
        yield c


@pytest.fixture(scope="module")
def period(client):
    return client.get("/api/periods", headers=H).json()[0]


@pytest.fixture(scope="module")
def areas(client):
    return {a["slug"]: a for a in client.get("/api/macro-areas", headers=H).json()}


def _color(c):
    if c is None:
        return None
    return (c.type, c.rgb if c.type == "rgb" else None, c.theme if c.type == "theme" else None,
            c.indexed if c.type == "indexed" else None, round(c.tint or 0, 6))


def _style(cell):
    f, b, ft = cell.fill, cell.border, cell.font
    return (f.fill_type, _color(f.fgColor),
            tuple((getattr(b, s).style, _color(getattr(b, s).color)) for s in ("left", "right", "top", "bottom")),
            ft.name, ft.sz, ft.b, ft.i, _color(ft.color), cell.number_format, cell.alignment.wrap_text)


def slots(client, pid, **params):
    return client.get(f"/api/periods/{pid}/slots", params=params, headers=H).json()


def test_plate_normalization():
    assert normalize_plate_input(" abc-123 ") == "ABC123"
    assert normalize_plate_input("bwc 261 / btw-667") == "BWC261, BTW667"
    assert normalize_plate_input("njs782 (Eléctrico)") == "NJS782 (Eléctrico)"
    assert extract_plates("YZL  31E") == ["YZL31E"]


def test_admin_requires_token(client):
    assert client.get("/api/periods").status_code == 401


def test_import_counts(client, period):
    s = slots(client, period["id"])
    assert len(s) == 190
    assert period["is_active"] and period["is_open"]
    occ = {o["category"]: o for o in client.get(f"/api/periods/{period['id']}/occupancy", headers=H).json()}
    assert occ["CARRO"]["total"] == 82 and occ["BICICLETA"]["total"] == 38


def test_duplicates(client, period):
    d = client.get(f"/api/periods/{period['id']}/duplicates", headers=H).json()
    assert [x["plate"] for x in d] == ["NJP437"]


def test_portal_only_own_area_and_locks(client, period, areas):
    code = areas["viceministerio-ctv"]["access_code"]
    info = client.get(f"/api/portal/{code}").json()
    assert info["area"] == "Viceministerio de Conectividad" and not info["read_only"]
    mine = client.get(f"/api/portal/{code}/slots").json()
    assert mine and all(s["macro_area_id"] == areas["viceministerio-ctv"]["id"] for s in mine)

    # no puede editar el N° ni el área ni el sorteo
    target = next(s for s in mine if s["category"] == "CARRO" and not s["is_sorteo"])
    r = client.patch(f"/api/portal/{code}/slots/{target['id']}", json={"is_sorteo": True})
    assert r.status_code == 422
    r = client.patch(f"/api/portal/{code}/slots/{target['id']}", json={"macro_area_id": 1})
    assert r.status_code == 422
    # sorteo de carro: CARGO bloqueado
    sorteo = next(s for s in mine if s["category"] == "CARRO" and s["is_sorteo"])
    assert "cargo" not in sorteo["editable_fields"]

    # no puede tocar un cupo de otra área
    other = slots(client, period["id"], macro_area_id=areas["secretaria-general"]["id"])[0]
    assert client.patch(f"/api/portal/{code}/slots/{other['id']}", json={"nombre": "X"}).status_code == 404

    # edición válida + normalización + advertencia de duplicado
    r = client.patch(f"/api/portal/{code}/slots/{target['id']}", json={"placa": "njp-437", "nombre": " Ana  Ruiz "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["slot"]["placa"] == "NJP437" and body["slot"]["nombre"] == "Ana Ruiz"
    assert body["conflicts"] and body["conflicts"][0]["plate"] == "NJP437"

    audit = client.get("/api/audit", params={"period_id": period["id"]}, headers=H).json()
    assert any(a["actor"] == "area:viceministerio-ctv" and a["field"] == "placa" and a["new_value"] == "NJP437"
               for a in audit)


def test_closed_period_read_only(client, period, areas):
    code = areas["viceministerio-ctv"]["access_code"]
    client.patch(f"/api/periods/{period['id']}", json={"is_open": False}, headers=H)
    mine = client.get(f"/api/portal/{code}/slots").json()
    assert all(s["editable_fields"] == [] for s in mine)
    assert client.patch(f"/api/portal/{code}/slots/{mine[0]['id']}", json={"nombre": "Y"}).status_code == 423
    client.patch(f"/api/periods/{period['id']}", json={"is_open": True}, headers=H)


def test_regenerate_token(client, areas):
    a = areas["especiales"]
    new = client.post(f"/api/macro-areas/{a['id']}/regenerate", headers=H).json()
    assert new["access_code"] != a["access_code"]
    assert client.get(f"/api/portal/{a['access_code']}").status_code == 404


def test_patineta_days_validation(client, period, areas):
    pat = slots(client, period["id"], category="PATINETA")[0]
    r = client.patch(f"/api/slots/{pat['id']}", json={"day_mon": "x"}, headers=H)
    assert r.status_code == 422
    r = client.patch(f"/api/slots/{pat['id']}", json={"day_mon": "disp", "macro_area_id": areas["secretaria-general"]["id"]},
                     headers=H)
    assert r.json()["slot"]["day_mon"] == "DISP"


def test_export_roundtrip(client, period):
    pid = period["id"]
    car = next(s for s in slots(client, pid, category="CARRO") if s["slot_number"] == 16)
    bici = next(s for s in slots(client, pid, category="BICICLETA") if s["slot_number"] == 2)
    client.patch(f"/api/slots/{car['id']}", json={"nombre": "Nuevo Nombre", "is_sorteo": True}, headers=H)
    client.patch(f"/api/slots/{bici['id']}", json={"is_sorteo": True}, headers=H)
    client.patch(f"/api/periods/{pid}", json={"bici_note_date": "10 de Dic de 2026"}, headers=H)

    r = client.get(f"/api/periods/{pid}/export", headers=H)
    assert r.status_code == 200
    out = openpyxl.load_workbook(BytesIO(r.content))
    orig = openpyxl.load_workbook(TEMPLATE_PATH)
    assert out.sheetnames == orig.sheetnames

    ws = out["VEHICULOS "]
    assert ws["F22"].value == "Nuevo Nombre" and ws["D22"].value == "SORTEO"
    assert ws["A22"].fill.fgColor.rgb == "FF92D050"
    assert ws["A22"].value == 16                       # N° intacto
    assert out["BICICLETAS"]["F3"].fill.fgColor.rgb == "FF92D050"
    assert out["BICICLETAS"]["H3"].value.endswith("10 de Dic de 2026")
    assert out["MOTO Y PATINETAS ELECTRICAS"]["G3"].value == 1   # entero, no texto
    assert out["MOTOS "]["I41"].fill.fgColor.rgb == "FF92D050"   # verde original no tocado

    # Estructura idéntica: mismas dimensiones, combinadas, anchos y celdas no editables
    for name in orig.sheetnames:
        a, b = orig[name], out[name]
        assert a.dimensions == b.dimensions
        assert set(map(str, a.merged_cells.ranges)) == set(map(str, b.merged_cells.ranges))
        assert {k: v.width for k, v in a.column_dimensions.items()} == \
               {k: v.width for k, v in b.column_dimensions.items()}
    # Toda celda no editada queda idéntica (valor y relleno), incluidos \xa0 y espacios originales
    from app.layout import LAYOUT_BY_SHEET
    by_id = {s["id"]: s for s in slots(client, pid)}
    edited = {("BICICLETAS", "H3")}
    for a in client.get("/api/audit", params={"period_id": pid}, headers=H).json():
        if a["action"] == "update_slot":
            s = by_id[a["slot_id"]]
            col = LAYOUT_BY_SHEET[s["sheet_name"]].fields.get(a["field"])
            if col:
                edited.add((s["sheet_name"], f"{col}{s['excel_row']}"))
    assert ("VEHICULOS ", "F22") in edited and ("VEHICULOS ", "D22") in edited
    recolored = {("VEHICULOS ", f"{c}22") for c in "ABCDEF"} | {("BICICLETAS", "F3"), ("BICICLETAS", "G3")}
    for name in orig.sheetnames:
        for row in orig[name].iter_rows():
            for c in row:
                o = out[name][c.coordinate]
                if (name, c.coordinate) not in edited:
                    assert c.value == o.value, (name, c.coordinate, c.value, o.value)
                if (name, c.coordinate) not in recolored:
                    assert _style(c) == _style(o), (name, c.coordinate, _style(c), _style(o))


def test_clone_period(client, period):
    r = client.post("/api/periods", json={"year": 2027, "month": 1, "source": "clone", "clone_from_id": period["id"]},
                    headers=H)
    assert r.status_code == 201
    new = r.json()
    assert new["name"] == "Enero 2027" and new["is_active"]
    s = slots(client, new["id"])
    assert len(s) == 190 and any(x["nombre"] == "Nuevo Nombre" for x in s)


def test_default_area_assignment(client, period, areas):
    sa = areas["subdireccion-administrativa"]["id"]
    all_slots = slots(client, period["id"])
    assert not [s for s in all_slots if s["macro_area_id"] is None]
    pat = [s for s in all_slots if s["category"] == "PATINETA"]
    assert len(pat) == 13 and sum(s["macro_area_id"] == sa for s in pat) >= 12  # 1 reasignada en otro test
    moto58 = next(s for s in all_slots if s["sheet_name"] == "MOTOS " and s["excel_row"] == 58)
    assert moto58["macro_area_id"] == sa
    bici = {s["area_label"]: s["macro_area_id"] for s in all_slots if s["category"] == "BICICLETA" and s["area_label"]}
    for label in ("FONDO", "MESA DE SERVICIO", "GIT INCLUSION", "PROVEDOR", "GIT DE PROCESOS JUDICIALES Y EXTRAJUDICIALES"):
        assert bici[label] == sa, label
    # los cupos fijos de carro siguen en Especiales
    car10 = next(s for s in all_slots if s["category"] == "CARRO" and s["slot_number"] == 10)
    assert car10["macro_area_id"] == areas["especiales"]["id"]


def test_portal_full_person_edit_and_release(client, period, areas):
    code = areas["subdireccion-administrativa"]["access_code"]
    mine = client.get(f"/api/portal/{code}/slots").json()
    bici = next(s for s in mine if s["category"] == "BICICLETA" and s["area_label"] == "FONDO")
    assert set(bici["editable_fields"]) == {"area_label", "nombre", "observaciones"}
    r = client.patch(f"/api/portal/{code}/slots/{bici['id']}", json={"area_label": "Oficina Fondo TIC", "nombre": "Pepa Pérez"})
    assert r.status_code == 200 and r.json()["slot"]["area_label"] == "Oficina Fondo TIC"

    moto = next(s for s in mine if s["category"] == "MOTO")
    r = client.patch(f"/api/portal/{code}/slots/{moto['id']}",
                     json={"placa": "abc-12d", "dependencia": "GIT Servicios", "nombre": "Luis", "observaciones": "x"})
    assert r.status_code == 200 and r.json()["slot"]["placa"] == "ABC12D"

    # varias placas separadas por salto de línea
    car = next(s for s in mine if s["category"] == "CARRO" and not s["is_fixed"])
    r = client.patch(f"/api/portal/{code}/slots/{car['id']}", json={"placa": "abc123\nxyz-789"})
    assert r.json()["slot"]["placa"] == "ABC123, XYZ789"

    # liberar: vacía persona/vehículo pero conserva N°, área, sorteo
    r = client.post(f"/api/portal/{code}/slots/{car['id']}/release")
    assert r.status_code == 200
    s = r.json()["slot"]
    assert all(s[f] is None for f in ("placa", "cargo", "dependencia", "nombre", "observaciones"))
    assert s["slot_number"] == car["slot_number"] and s["macro_area_id"] == car["macro_area_id"]
    pat = next(x for x in mine if x["category"] == "PATINETA")
    s = client.post(f"/api/portal/{code}/slots/{pat['id']}/release").json()["slot"]
    assert s["nombre"] is None and s["day_mon"] is None and s["is_sorteo"] == pat["is_sorteo"]
    audit = client.get("/api/audit", headers=H).json()  # el periodo activo ya es Enero 2027 (clonado)
    assert any(a["action"] == "release_slot" and a["actor"] == "area:subdireccion-administrativa" for a in audit)


def test_release_keeps_sorteo_label(client, period):
    car = next(s for s in slots(client, period["id"], category="CARRO") if s["slot_number"] == 79)
    s = client.post(f"/api/slots/{car['id']}/release", headers=H).json()["slot"]
    assert s["is_sorteo"] and s["cargo"] == "SORTEO" and s["nombre"] is None
