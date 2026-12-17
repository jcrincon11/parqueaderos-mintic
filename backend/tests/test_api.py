import os
import tempfile
from io import BytesIO
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-solo-para-pruebas-0123456789"
# Credenciales ficticias, solo para pruebas
os.environ["SEED_ADMIN_EMAIL"] = "Admin@mintic.gov.co"
os.environ["SEED_ADMIN_PASSWORD"] = "Prueba#Admin1"
os.environ["SEED_EDITOR_EMAIL"] = "editor@mintic.gov.co"
os.environ["SEED_EDITOR_PASSWORD"] = "Prueba#Editor1"
for _k in ("SMTP_HOST", "SMTP_USER", "SMTP_FROM", "BREVO_API_KEY"):
    os.environ.pop(_k, None)

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import TEMPLATE_PATH  # noqa: E402
from app.main import app  # noqa: E402
from app.normalize import extract_plates, normalize_plate_input  # noqa: E402

H: dict[str, str] = {}


def login(c, email, password):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        H.update(login(c, "admin@mintic.gov.co", "Prueba#Admin1"))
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
    assert [x["plate"] for x in d] == ["NJS782"]  # plazas 54 y 71 (mismo vehículo eléctrico)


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

    # placa duplicada en otra plaza del mes: el portal la rechaza e indica dónde figura
    r = client.patch(f"/api/portal/{code}/slots/{target['id']}", json={"placa": "njp-437", "nombre": " Ana  Ruiz "})
    assert r.status_code == 409
    assert "NJP437" in r.json()["detail"] and "VEHICULOS" in r.json()["detail"]
    assert client.get(f"/api/portal/{code}/slots").json()  # nada se guardó a medias
    assert next(s for s in client.get(f"/api/portal/{code}/slots").json() if s["id"] == target["id"])["nombre"] != "Ana Ruiz"

    # edición válida + normalización
    r = client.patch(f"/api/portal/{code}/slots/{target['id']}", json={"placa": "zzz-901", "nombre": " Ana  Ruiz "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["slot"]["placa"] == "ZZZ901" and body["slot"]["nombre"] == "Ana Ruiz" and body["conflicts"] == []
    # volver a guardar la misma placa (sin cambio) no se bloquea
    assert client.patch(f"/api/portal/{code}/slots/{target['id']}",
                        json={"placa": "ZZZ901", "observaciones": "ok"}).status_code == 200

    audit = client.get("/api/audit", params={"period_id": period["id"]}, headers=H).json()
    assert any(a["actor"] == "area:viceministerio-ctv" and a["field"] == "placa" and a["new_value"] == "ZZZ901"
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


def test_export_workbook(client, period):
    pid = period["id"]
    car = next(s for s in slots(client, pid, category="CARRO") if s["slot_number"] == 16)
    bici = next(s for s in slots(client, pid, category="BICICLETA") if s["slot_number"] == 2)
    client.patch(f"/api/slots/{car['id']}", json={"nombre": "Nuevo Nombre", "is_sorteo": True}, headers=H)
    client.patch(f"/api/slots/{bici['id']}", json={"is_sorteo": True}, headers=H)
    client.patch(f"/api/periods/{pid}", json={"bici_note_date": "10 de Dic de 2026"}, headers=H)

    r = client.get(f"/api/periods/{pid}/export", headers=H)
    assert r.status_code == 200
    out = openpyxl.load_workbook(BytesIO(r.content))
    assert out.sheetnames == ["Resumen", "Carros", "Motos", "Patinetas", "Bicicletas"]
    all_slots = slots(client, pid)
    HEAD, FIRST = 6, 7                                   # fila de títulos y primera fila de datos

    for ws in out.worksheets:
        assert ws["A1"].value == "Ministerio de Tecnologías de la Información y las Comunicaciones"
        assert ws["A1"].fill.fgColor.rgb == "FF002552" and ws["A2"].fill.fgColor.rgb == "FFE8A045"
        # impresión: carta horizontal, márgenes del manual, una página de ancho, títulos repetidos
        assert str(ws.page_setup.paperSize) == "1" and ws.page_setup.orientation == "landscape"
        assert ws.page_setup.fitToWidth == 1 and ws.sheet_properties.pageSetUpPr.fitToPage
        assert (ws.page_margins.left, ws.page_margins.top) == (1.18, 0.98)
        assert "minticresponde@mintic.gov.co" in ws.oddFooter.left.text and "&P" in ws.oddFooter.right.text
        assert ws.title == "Resumen" or ws.freeze_panes == f"A{FIRST}"
        head = [c.value for c in ws[HEAD] if c.value]
        assert head and all(not h.isupper() or len(h) <= 3 for h in head)   # títulos en tipo oración
        assert ws.cell(HEAD, 1).fill.fgColor.rgb == "FF002552"
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    assert c.font.name == "Verdana" and c.font.size == 11, (ws.title, c.coordinate)
        if ws.title != "Resumen":
            assert ws.print_title_rows.replace("$", "") == f"{HEAD}:{HEAD}"
            # cabe a lo ancho de la carta a 80 % o más (área útil ≈ 622 pt, 1 unidad ≈ 5,4 pt)
            width = sum(ws.column_dimensions[c].width for c in "ABCDEFGHIJ" if c in ws.column_dimensions)
            assert width * 5.4 * 0.80 <= 622 + 1, (ws.title, width)

    cars = out["Carros"]
    rows = [[c.value for c in r] for r in cars.iter_rows(min_row=FIRST, max_row=FIRST + 81)]
    assert [r[0] for r in rows] == sorted(r[0] for r in rows)
    assert [r[0] for r in rows].count(11) == 2                       # plaza doble: dos filas
    r16 = next(i for i, r in enumerate(rows, start=FIRST) if r[0] == 16)
    assert cars.cell(r16, 3).value == "Nuevo Nombre" and cars.cell(r16, 7).value == "Sí"
    assert cars.cell(r16, 7).fill.fgColor.rgb == "FF92D050"
    assert any(r[2] == "Libre" for r in rows)                        # cupo vacío dice que está libre

    bic = out["Bicicletas"]
    b2 = next(r for r in range(FIRST, FIRST + 38) if bic.cell(r, 1).value == 2)
    assert bic.cell(b2, 5).value == "Sí" and bic.cell(b2, 5).fill.fgColor.rgb == "FF92D050"
    notes = [c.value for c in bic["B"] if isinstance(c.value, str)]
    assert any(n.endswith("10 de Dic de 2026") for n in notes)
    pat = out["Patinetas"]
    vals = [c.value for r in pat.iter_rows(min_row=FIRST, min_col=3, max_col=7) for c in r]
    assert 1 in vals and all(v in (1, "DISP", None) for v in vals)

    res = out["Resumen"]
    assert res.page_setup.fitToHeight == 1                           # el resumen cabe en una hoja
    totals = {res.cell(r, 1).value: res.cell(r, 2).value for r in range(FIRST, FIRST + 4)}
    for cat, title in (("CARRO", "Carros"), ("MOTO", "Motos"), ("BICICLETA", "Bicicletas")):
        listed = [s for s in all_slots if s["category"] == cat and (s["slot_number"] is not None
                                                                    or s["nombre"] or s["placa"])]
        assert totals[title] == len(listed), title
    assert res.cell(FIRST + 4, 2).value == f"=SUM(B{FIRST}:B{FIRST + 3})"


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
    for label in ("FONDO", "MESA DE SERVICIO", "TALENTO HUMANO", "PROVEDOR", "GIT DE PROCESOS JUDICIALES Y EXTRAJUDICIALES"):
        assert bici[label] == sa, label
    # los cupos fijos de carro siguen en Especiales
    car10 = next(s for s in all_slots if s["category"] == "CARRO" and s["slot_number"] == 1)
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


def test_add_and_remove_shared_cupo(client, period):
    cars = slots(client, period["id"], category="CARRO")
    one = next(s for s in cars if s["slot_number"] is not None and not s["is_double"])
    num, total = one["slot_number"], len(cars)
    r = client.post(f"/api/slots/{one['id']}/add-cupo", headers=H)
    assert r.status_code == 201, r.text
    plaza = r.json()
    assert [(s["slot_index"], s["is_double"]) for s in plaza] == [(1, True), (2, True)]
    new = plaza[1]
    assert new["slot_number"] == num and new["nombre"] is None and not new["is_sorteo"] and not new["is_fixed"]
    assert new["macro_area_id"] == one["macro_area_id"]
    assert len(slots(client, period["id"], category="CARRO")) == total + 1
    # una plaza ya doble admite un tercer cupo
    third = client.post(f"/api/slots/{new['id']}/add-cupo", headers=H).json()
    assert [s["slot_index"] for s in third] == [1, 2, 3]
    # no se quita un cupo con datos
    client.patch(f"/api/slots/{third[2]['id']}", json={"nombre": "PERSONA FICTICIA"}, headers=H)
    assert client.delete(f"/api/slots/{third[2]['id']}/cupo", headers=H).status_code == 422
    client.post(f"/api/slots/{third[2]['id']}/release", headers=H)
    assert [s["slot_index"] for s in client.delete(f"/api/slots/{third[2]['id']}/cupo", headers=H).json()] == [1, 2]
    rest = client.delete(f"/api/slots/{new['id']}/cupo", headers=H).json()
    assert [(s["id"], s["slot_index"], s["is_double"]) for s in rest] == [(one["id"], 1, False)]
    assert client.delete(f"/api/slots/{one['id']}/cupo", headers=H).status_code == 422
    assert len(slots(client, period["id"], category="CARRO")) == total
    actions = [a["action"] for a in client.get("/api/audit", headers=H).json()]
    assert "add_cupo" in actions and "remove_cupo" in actions


# --- Autenticación, roles y usuarios ------------------------------------------
@pytest.mark.parametrize("pwd,ok", [
    ("Ejemplo#2026", True), ("Abcdefg1!", True),
    ("Ab1@", False), ("sinmayuscula1@", False), ("SinNumero@@", False), ("SinEspecial123", False),
])
def test_password_policy(pwd, ok):
    from app.security import password_problems
    assert (password_problems(pwd) == []) is ok


def test_login_errors(client):
    assert client.post("/api/auth/login", json={"email": "admin@mintic.gov.co", "password": "malo"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nadie@mintic.gov.co", "password": "x"}).status_code == 401
    assert client.get("/api/periods", headers={"Authorization": "Bearer basura"}).status_code == 401
    me = client.get("/api/auth/me", headers=H).json()
    assert me["role"] == "admin" and "critical" in me["permissions"]


def test_editor_permissions(client, period):
    E = login(client, "EDITOR@mintic.gov.co", "Prueba#Editor1")   # correo sin distinguir mayúsculas
    assert client.get("/api/users", headers=E).status_code == 403
    assert client.delete(f"/api/periods/{period['id']}", headers=E).status_code == 403
    assert client.get("/api/audit", headers=E).status_code == 200
    slot = client.get(f"/api/periods/{period['id']}/slots", headers=E).json()[5]
    assert client.patch(f"/api/slots/{slot['id']}", json={"observaciones": "por editor"}, headers=E).status_code == 200
    assert any(a["actor"] == "editor@mintic.gov.co" for a in client.get("/api/audit", headers=E).json())


def test_create_user_with_temp_password_and_consulta_read_only(client, period):
    r = client.post("/api/users", json={"email": "seguridad@gmail.com", "role": "consulta"}, headers=H)
    assert r.status_code == 422  # solo correos institucionales
    r = client.post("/api/users", json={"email": "Seguridad@MinTIC.gov.co", "name": "Coord. Seguridad",
                                        "role": "consulta"}, headers=H)
    assert r.status_code == 201, r.text
    inv = r.json()
    assert inv["email_sent"] is False and inv["smtp_configured"] is False and inv["activation_link"] is None
    assert inv["login_url"].endswith("/admin")
    temp = inv["temp_password"]
    from app.security import password_problems
    assert temp.startswith("Coord") and password_problems(temp) == []
    u = inv["user"]
    assert u["email"] == "seguridad@mintic.gov.co" and u["activated"] and u["must_change_password"]
    assert "temp_password" not in u
    assert client.post("/api/users", json={"email": "seguridad@mintic.gov.co", "role": "editor"},
                       headers=H).status_code == 409
    # la contraseña temporal no queda en la auditoría
    assert all(temp not in str(a) for a in client.get("/api/audit", headers=H).json())

    # ingresa de inmediato con la contraseña temporal; se le recomienda cambiarla
    C = login(client, "seguridad@mintic.gov.co", temp)
    assert client.get("/api/auth/me", headers=C).json()["must_change_password"] is True
    slots_c = client.get(f"/api/periods/{period['id']}/slots", headers=C).json()
    assert len(slots_c) == 190
    assert client.get(f"/api/periods/{period['id']}/export", headers=C).status_code == 200
    assert client.patch(f"/api/slots/{slots_c[0]['id']}", json={"nombre": "X"}, headers=C).status_code == 403
    assert client.post("/api/periods", json={"year": 2030, "month": 1, "source": "template"},
                       headers=C).status_code == 403
    assert client.get("/api/audit", headers=C).status_code == 403
    assert all(a["access_code"] == "" for a in client.get("/api/macro-areas", headers=C).json())

    # al cambiarla, el aviso desaparece; no se puede repetir la misma
    assert client.post("/api/auth/change-password", json={"current_password": temp, "new_password": temp},
                       headers=C).status_code == 400
    r = client.post("/api/auth/change-password", json={"current_password": temp, "new_password": "Segura#2026"},
                    headers=C)
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is False
    C = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # cambio de rol invalida la sesión anterior
    uid = u["id"]
    assert client.patch(f"/api/users/{uid}", json={"role": "editor"}, headers=H).json()["role"] == "editor"
    assert client.get("/api/auth/me", headers=C).status_code == 401

    # restablecer con enlace (modo por defecto)
    token = client.post(f"/api/users/{uid}/invite", headers=H).json()["activation_link"].rsplit("/", 1)[1]
    assert client.get(f"/api/auth/invite/{token}").json()["reset"] is True
    assert client.post("/api/auth/activate", json={"token": token, "password": "Nueva#2027"}).status_code == 200
    C = login(client, "seguridad@mintic.gov.co", "Nueva#2027")

    # restablecer con nueva contraseña temporal: cierra sesiones y vuelve a pedir el cambio
    r = client.post(f"/api/users/{uid}/invite", json={"mode": "temp"}, headers=H).json()
    assert r["temp_password"] and r["activation_link"] is None and r["user"]["must_change_password"]
    assert client.get("/api/auth/me", headers=C).status_code == 401
    assert client.post("/api/auth/login",
                       json={"email": "seguridad@mintic.gov.co", "password": "Nueva#2027"}).status_code == 401
    login(client, "seguridad@mintic.gov.co", r["temp_password"])
    me = client.get("/api/auth/me", headers=H).json()
    assert client.post(f"/api/users/{me['id']}/invite", json={"mode": "temp"}, headers=H).status_code == 400

    # desactivar y eliminar
    client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=H)
    assert client.post("/api/auth/login",
                       json={"email": "seguridad@mintic.gov.co", "password": r["temp_password"]}).status_code == 401
    assert client.delete(f"/api/users/{uid}", headers=H).status_code == 204


def test_welcome_email_with_temp_password(client, monkeypatch):
    from app.routers import users as users_router
    sent = []
    monkeypatch.setattr(users_router, "smtp_configured", lambda: True)
    monkeypatch.setattr(users_router, "send_welcome", lambda *a: sent.append(a) or True)
    r = client.post("/api/users", json={"email": "bienvenida@mintic.gov.co", "name": "Ana Pérez",
                                        "role": "editor"}, headers=H).json()
    assert r["email_sent"] is True
    to, name, role_label, temp, login_url, regenerated = sent[0]
    assert (to, name, temp, regenerated) == ("bienvenida@mintic.gov.co", "Ana Pérez", r["temp_password"], False)
    assert temp.startswith("Ana") and login_url.endswith("/admin")
    client.delete(f"/api/users/{r['user']['id']}", headers=H)


def test_welcome_email_template():
    from app.mailer import _welcome_html, _welcome_text
    html = _welcome_html("Ana <b>", "Editor", "ana@mintic.gov.co", "Ana#1234", "https://x.test/admin", False)
    assert "Ana#1234" in html and "ana@mintic.gov.co" in html and "Ana &lt;b&gt;" in html
    assert "MinTIC" not in html
    assert "Contraseña temporal: Ana#1234" in _welcome_text("Ana", "Editor", "a@x", "Ana#1234", "u", True)


@pytest.mark.parametrize("name,email,prefix", [
    ("Persona Ficticia", "pficticia@mintic.gov.co", "Persona"),
    (None, "pficticia@mintic.gov.co", "Pficticia"),
    ("  ", "j.perez@mintic.gov.co", "Jperez"),
    ("Ñandú Gómez", "x@mintic.gov.co", "Nandu"),
    (None, "ab@mintic.gov.co", "Usuario"),
])
def test_generate_temp_password(name, email, prefix):
    from app.security import generate_temp_password, password_problems
    pwds = {generate_temp_password(name, email) for _ in range(20)}
    assert all(p.startswith(prefix) and password_problems(p) == [] for p in pwds)
    assert len(pwds) > 1   # sufijo aleatorio


def test_edit_names_including_own(client):
    me = client.get("/api/auth/me", headers=H).json()
    # el administrador puede ponerse nombre desde la gestión de usuarios...
    r = client.patch(f"/api/users/{me['id']}", json={"name": "  Nombre Ficticio Admin "}, headers=H)
    assert r.status_code == 200 and r.json()["name"] == "Nombre Ficticio Admin"
    # ...y cualquier usuario desde Mi cuenta (solo el nombre)
    E = login(client, "editor@mintic.gov.co", "Prueba#Editor1")
    r = client.patch("/api/auth/me", json={"name": "Editora Ficticia"}, headers=E)
    assert r.status_code == 200 and r.json()["name"] == "Editora Ficticia" and r.json()["role"] == "editor"
    assert client.patch("/api/auth/me", json={"role": "admin"}, headers=E).status_code == 422
    assert client.patch("/api/auth/me", json={"name": ""}, headers=E).json()["name"] is None
    assert client.get("/api/auth/me", headers=E).json()["must_change_password"] is False


def test_admin_cannot_lock_himself_out(client):
    me = client.get("/api/auth/me", headers=H).json()
    assert client.patch(f"/api/users/{me['id']}", json={"role": "consulta"}, headers=H).status_code == 400
    assert client.delete(f"/api/users/{me['id']}", headers=H).status_code == 400


def test_change_password(client):
    E = login(client, "editor@mintic.gov.co", "Prueba#Editor1")
    r = client.post("/api/auth/change-password",
                    json={"current_password": "Prueba#Editor1", "new_password": "Prueba#Editor2"}, headers=E)
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=E).status_code == 401   # sesión anterior cerrada
    login(client, "editor@mintic.gov.co", "Prueba#Editor2")


# --- Recuperación de contraseña, clonación con sorteo limpio, health ----------
def test_health_is_minimal(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_forgot_password_flow(client, monkeypatch):
    from app import mailer
    from app.routers import auth as auth_router
    auth_router.forgot_by_ip.reset(); auth_router.forgot_by_email.reset()
    sent = []
    monkeypatch.setattr(mailer, "smtp_configured", lambda: True)
    monkeypatch.setattr(mailer, "send_invite", lambda *a: sent.append(a) or True)
    msg = auth_router.FORGOT_MESSAGE

    # correo inexistente: misma respuesta, sin correo
    r = client.post("/api/auth/forgot-password", json={"email": "nadie@mintic.gov.co"},
                    headers={"X-Forwarded-For": "10.0.0.1"})
    assert r.status_code == 200 and r.json()["message"] == msg and sent == []

    # correo registrado (mayúsculas): se envía enlace de un solo uso con reset=True
    r = client.post("/api/auth/forgot-password", json={"email": " ADMIN@mintic.gov.co "},
                    headers={"X-Forwarded-For": "10.0.0.2"})
    assert r.status_code == 200 and r.json()["message"] == msg
    to, _name, _role, link, reset = sent[0]
    assert to == "admin@mintic.gov.co" and reset is True
    assert link.startswith("http") and "/activar/" in link
    token = link.rsplit("/", 1)[1]
    assert client.get(f"/api/auth/invite/{token}").json()["reset"] is True
    assert client.post("/api/auth/activate", json={"token": token, "password": "Recupera#2026"}).status_code == 200
    H.update(login(client, "admin@mintic.gov.co", "Recupera#2026"))

    # límite: 3 solicitudes cada 15 min por correo...
    for i in range(2):
        assert client.post("/api/auth/forgot-password", json={"email": "x@mintic.gov.co"},
                           headers={"X-Forwarded-For": f"10.1.0.{i}"}).status_code == 200
    assert client.post("/api/auth/forgot-password", json={"email": "x@mintic.gov.co"},
                       headers={"X-Forwarded-For": "10.1.0.9"}).status_code == 200
    assert client.post("/api/auth/forgot-password", json={"email": "x@mintic.gov.co"},
                       headers={"X-Forwarded-For": "10.1.0.10"}).status_code == 429
    # ...y por IP
    for i in range(3):
        client.post("/api/auth/forgot-password", json={"email": f"y{i}@mintic.gov.co"},
                    headers={"X-Forwarded-For": "10.2.0.1"})
    assert client.post("/api/auth/forgot-password", json={"email": "z@mintic.gov.co"},
                       headers={"X-Forwarded-For": "10.2.0.1"}).status_code == 429


def test_forgot_password_without_smtp_does_not_fail(client, monkeypatch):
    from app import mailer
    from app.routers import auth as auth_router
    auth_router.forgot_by_ip.reset(); auth_router.forgot_by_email.reset()
    monkeypatch.setattr(mailer, "send_invite", lambda *a: pytest.fail("no debe enviar sin SMTP"))
    r = client.post("/api/auth/forgot-password", json={"email": "admin@mintic.gov.co"})
    assert r.status_code == 200


def test_clone_clearing_sorteo(client):
    src = client.get("/api/periods", headers=H).json()[0]
    r = client.post("/api/periods", json={"year": 2027, "month": 2, "source": "clone", "clone_from_id": src["id"],
                                          "clear_sorteo": True}, headers=H)
    assert r.status_code == 201, r.text
    new = slots(client, r.json()["id"])
    old = {(s["sheet_name"], s["excel_row"]): s for s in slots(client, src["id"])}
    sorteo = [s for s in new if s["is_sorteo"] and not s["is_fixed"]]
    assert sorteo and all(s["nombre"] is None and s["placa"] is None for s in sorteo)
    assert all(s["cargo"] == "SORTEO" for s in sorteo if s["category"] == "CARRO")
    for s in new:   # lo que no es sorteo se conserva igual
        o = old[(s["sheet_name"], s["excel_row"])]
        assert s["macro_area_id"] == o["macro_area_id"] and s["slot_number"] == o["slot_number"]
        if not s["is_sorteo"]:
            assert (s["nombre"], s["placa"]) == (o["nombre"], o["placa"])


# --- Plantilla de correo, enlaces sin vencimiento visible, envíos por área ------
def test_mail_template_brand_and_no_expiry_text():
    from app import mailer
    for page in (mailer._html("Ana", "Editor", "https://x.test/activar/t", False),
                 mailer._html(None, "Editor", "https://x.test/activar/t", True),
                 mailer._welcome_html("Ana", "Editor", "a@mintic.gov.co", "Ana#1234", "https://x.test/admin", False)):
        assert "/logo-tic-color.png" in page and "/mail-franja.png" in page
        assert "logo-tic-blanco" not in page and "MinTIC" not in page
        assert "vence" not in page and "horas" not in page
    assert "vence" not in mailer._text("Ana", "Editor", "https://x.test/activar/t", True)


def test_admin_link_has_wide_validity_and_is_invalidated(client):
    from datetime import datetime, timezone
    new = client.post("/api/users", json={"email": "enlaces@mintic.gov.co", "role": "consulta"}, headers=H).json()
    E = login(client, "enlaces@mintic.gov.co", new["temp_password"])
    me = new["user"]
    r = client.post(f"/api/users/{me['id']}/invite", headers=H).json()
    exp = datetime.fromisoformat(r["expires_at"].replace("Z", "+00:00"))
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    assert (exp - datetime.now(timezone.utc)).days >= 29
    token = r["activation_link"].rsplit("/", 1)[1]
    # generar uno nuevo invalida el anterior
    token2 = client.post(f"/api/users/{me['id']}/invite", headers=H).json()["activation_link"].rsplit("/", 1)[1]
    assert client.get(f"/api/auth/invite/{token}").status_code == 404
    # cambiar la contraseña en Mi cuenta también lo invalida
    r = client.post("/api/auth/change-password",
                    json={"current_password": new["temp_password"], "new_password": "Enlaces#2026"}, headers=E)
    assert r.status_code == 200
    assert client.get(f"/api/auth/invite/{token2}").status_code == 404
    client.delete(f"/api/users/{me['id']}", headers=H)


def test_area_submissions_and_notifications(client, monkeypatch):
    from app import mailer
    from app.routers import portal as portal_router
    portal_router.submit_limiter.reset()
    notices = []
    monkeypatch.setattr(mailer, "send_notice", lambda rcpt, content: notices.append((rcpt, content)) or len(rcpt))

    areas = {a["slug"]: a for a in client.get("/api/macro-areas", headers=H).json()}   # códigos vigentes
    by_id = {a["id"]: a for a in areas.values()}
    first = areas["viceministerio-ctv"]["access_code"]
    period = client.get(f"/api/portal/{first}").json()["period"]
    required = {s["macro_area_id"] for s in slots(client, period["id"]) if s["macro_area_id"]}
    assert required
    codes = [by_id[i]["access_code"] for i in sorted(required)]

    # un área sin plazas no puede enviar
    empty_areas = [a for a in areas.values() if a["id"] not in required]
    if empty_areas:
        assert client.post(f"/api/portal/{empty_areas[0]['access_code']}/submit").status_code == 400

    # envío parcial: se acepta aunque haya plazas sin diligenciar
    r = client.post(f"/api/portal/{codes[0]}/submit")
    assert r.status_code == 200, r.text
    body = r.json()
    sub = body["submission"]
    assert body["resend"] is False and sub["filled"] + sub["empty"] > 0 and sub["times"] == 1
    assert client.get(f"/api/portal/{codes[0]}").json()["submission"]["filled"] == sub["filled"]
    rcpt, (subject, html, text) = notices[-1]
    assert [e for e, _ in rcpt] == ["admin@mintic.gov.co"]          # solo administradores
    assert by_id[sorted(required)[0]]["name"] in subject and "subió" in subject
    assert f"{sub['filled']} de {sub['filled'] + sub['empty']}" in text

    # reenvío: actualiza, no duplica
    r = client.post(f"/api/portal/{codes[0]}/submit").json()
    assert r["resend"] is True and r["submission"]["times"] == 2 and "actualizó" in notices[-1][1][0]

    # las demás áreas; con la última llega el correo de cierre a admin + coordinadores
    n_before = len(notices)
    for i, code in enumerate(codes[1:], start=1):
        r = client.post(f"/api/portal/{code}/submit").json()
        assert r["all_submitted"] is (i == len(codes) - 1)
    closing = [n for n in notices[n_before:] if n[1][0].startswith("100 %")]
    assert len(closing) == 1
    assert {e for e, _ in closing[0][0]} >= {"admin@mintic.gov.co", "editor@mintic.gov.co"}
    assert all(by_id[i]["name"] in closing[0][1][2] for i in required)
    # un reenvío posterior no repite el cierre
    client.post(f"/api/portal/{codes[0]}/submit")
    assert len([n for n in notices if n[1][0].startswith("100 %")]) == 1

    subs = client.get(f"/api/periods/{period['id']}/submissions", headers=H).json()
    assert {s["macro_area_id"] for s in subs} == required

    # límite anti-spam por área y periodo cerrado
    portal_router.submit_limiter.reset()
    for _ in range(5):
        client.post(f"/api/portal/{codes[0]}/submit")
    assert client.post(f"/api/portal/{codes[0]}/submit").status_code == 429
    portal_router.submit_limiter.reset()
    client.patch(f"/api/periods/{period['id']}", json={"is_open": False}, headers=H)
    assert client.post(f"/api/portal/{codes[0]}/submit").status_code == 423
    client.patch(f"/api/periods/{period['id']}", json={"is_open": True}, headers=H)


def test_notice_without_smtp_does_not_fail():
    from app import mailer
    content = mailer.area_submitted_content("Área Ficticia", "Diciembre 2026", "05/12/2026 09:00 a. m.", 3, 2, False)
    assert mailer.send_notice([("admin@mintic.gov.co", None)], content) == 0
    page = mailer._page(None, content[1], "Abrir el panel", mailer.PANEL_URL)
    assert "Área Ficticia" in page and "3 de 5" in page


class _FakeResp:
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def getcode(self):
        return self.status


def test_brevo_api_send(monkeypatch):
    """Con BREVO_API_KEY el correo sale por la API HTTPS de Brevo (clave ficticia)."""
    import json
    import urllib.request
    from app import mailer
    monkeypatch.setattr(mailer, "BREVO_API_KEY", "clave-ficticia-de-prueba")
    monkeypatch.setattr(mailer, "SMTP_FROM", "remitente@ejemplo.gov.co")
    monkeypatch.setattr(mailer, "SMTP_HOST", "")
    monkeypatch.setattr(mailer.smtplib, "SMTP", lambda *a, **k: pytest.fail("no debe usar SMTP"))
    captured = {}

    def fake_urlopen(req, timeout=None):
        captured["req"], captured["timeout"] = req, timeout
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert mailer.smtp_configured() is True
    ok = mailer.send_invite("persona@ejemplo.gov.co", "Persona Ficticia", "Consulta", "https://x/activar#t", False)
    assert ok is True
    req = captured["req"]
    assert req.full_url == "https://api.brevo.com/v3/smtp/email" and req.get_method() == "POST"
    headers = {k.lower(): v for k, v in req.header_items()}
    assert headers["api-key"] == "clave-ficticia-de-prueba"
    assert headers["content-type"] == "application/json"
    body = json.loads(req.data.decode("utf-8"))
    assert body["sender"] == {"name": mailer.SENDER_NAME, "email": "remitente@ejemplo.gov.co"}
    assert body["to"] == [{"email": "persona@ejemplo.gov.co"}]
    assert body["subject"].startswith("Invitación")
    assert "https://x/activar#t" in body["htmlContent"] and "https://x/activar#t" in body["textContent"]
    assert captured["timeout"]


def test_brevo_api_error_returns_false(monkeypatch, caplog):
    import io
    import urllib.error
    import urllib.request
    from app import mailer
    monkeypatch.setattr(mailer, "BREVO_API_KEY", "clave-ficticia-de-prueba")
    monkeypatch.setattr(mailer, "SMTP_FROM", "remitente@ejemplo.gov.co")

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                     io.BytesIO(b'{"code":"unauthorized","message":"Key not found"}'))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with caplog.at_level("ERROR", logger="parqueaderos.mail"):
        assert mailer._send("persona@ejemplo.gov.co", "Asunto", "texto", "<p>html</p>") is False
    assert "401" in caplog.text and "Key not found" in caplog.text
    assert "clave-ficticia-de-prueba" not in caplog.text
