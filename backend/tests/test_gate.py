"""Control de ingreso por QR (portería y ocupación). Solo datos ficticios."""
import os
import tempfile
from pathlib import Path

if "DATABASE_URL" not in os.environ:   # misma configuración ficticia que test_api.py
    _tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ.setdefault("JWT_SECRET", "test-secret-solo-para-pruebas-0123456789")
os.environ.setdefault("SEED_ADMIN_EMAIL", "Admin@mintic.gov.co")
os.environ.setdefault("SEED_ADMIN_PASSWORD", "Prueba#Admin1")
os.environ.setdefault("SEED_EDITOR_EMAIL", "editor@mintic.gov.co")
os.environ.setdefault("SEED_EDITOR_PASSWORD", "Prueba#Editor1")
for _k in ("SMTP_HOST", "SMTP_USER", "SMTP_FROM", "BREVO_API_KEY"):
    os.environ.pop(_k, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import create_session_token  # noqa: E402


def login(c, email, password):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_user(c, admin_h, email: str, role: str) -> dict[str, str]:
    r = c.post("/api/users", json={"email": email, "name": f"Prueba {role}", "role": role}, headers=admin_h)
    assert r.status_code == 201, r.text
    return login(c, email, r.json()["temp_password"])


@pytest.fixture(scope="module")
def gate_client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def admin_h(gate_client):
    # Token directo: test_api.py cambia la contraseña del admin sembrado en otras pruebas.
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@mintic.gov.co"))
        token, _ = create_session_token(u.id, u.role, u.token_version)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def porteria_h(gate_client, admin_h):
    return make_user(gate_client, admin_h, "porteria.prueba@mintic.gov.co", "porteria")


@pytest.fixture(scope="module")
def ocupacion_h(gate_client, admin_h):
    return make_user(gate_client, admin_h, "ocupacion.prueba@mintic.gov.co", "ocupacion")


# --- Task 1: roles aislados ---------------------------------------------------
def test_new_roles_have_only_their_permission(gate_client, porteria_h, ocupacion_h):
    assert gate_client.get("/api/auth/me", headers=porteria_h).json()["permissions"] == ["gate"]
    assert gate_client.get("/api/auth/me", headers=ocupacion_h).json()["permissions"] == ["occupancy"]


def test_new_roles_cannot_use_existing_panel(gate_client, porteria_h, ocupacion_h):
    for h in (porteria_h, ocupacion_h):
        assert gate_client.get("/api/periods", headers=h).status_code == 403
        assert gate_client.get("/api/macro-areas", headers=h).status_code == 403
        assert gate_client.get("/api/users", headers=h).status_code == 403


def test_admin_gets_gate_and_occupancy(gate_client, admin_h):
    perms = gate_client.get("/api/auth/me", headers=admin_h).json()["permissions"]
    assert "gate" in perms and "occupancy" in perms


# --- Task 2: catálogo físico y fecha Colombia ----------------------------------
def test_catalog_matches_physical_lot():
    from app import gate
    c = gate.catalog()
    assert set(c) == {"CARRO", "MOTO", "BICICLETA", "PATINETA"}
    assert 56 not in c["CARRO"] and 79 in c["CARRO"]
    assert c["CARRO"][53] == 2 and c["CARRO"][1] == 1
    assert max(c["MOTO"]) == 54 and max(c["BICICLETA"]) == 38


def test_catalog_counts_extra_cupos_of_current_month(gate_client, monkeypatch):
    """Una plaza con «+1 cupo» en la asignación del mes en curso sube su capacidad en portería."""
    from datetime import datetime, timezone
    from app import gate
    from app.models import ParkingSlot, Period
    monkeypatch.setattr(gate, "now_utc", lambda: datetime(2031, 5, 6, 15, 0, tzinfo=timezone.utc))
    with SessionLocal() as db:
        p = Period(name="Mayo 2031", year=2031, month=5, source="prueba")
        db.add(p)
        db.flush()
        for i in (1, 2):   # bicicleta 5 con dos cupos
            db.add(ParkingSlot(period_id=p.id, sheet_name="BICICLETAS", excel_row=900 + i, category="BICICLETA",
                               slot_number=5, slot_index=i, is_double=True))
        db.flush()
        try:
            assert gate.catalog(db)["BICICLETA"][5] == 2
            assert gate.catalog()["BICICLETA"][5] == 1 and gate.catalog(db)["CARRO"][53] == 2
        finally:
            db.rollback()


def test_work_date_uses_colombia_time():
    from datetime import datetime, timezone
    from app import gate
    late = datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc)   # 11:30 p. m. del 8 en Bogotá
    assert gate.to_work_date(late).isoformat() == "2026-12-08"


# --- Task 3: registro público y ticket ----------------------------------------
@pytest.fixture(autouse=True)
def _reset_entry_limiter():
    from app.routers import gate as gate_router
    gate_router.entry_limiter.reset()


def test_public_entry_creates_pending_ticket(gate_client):
    r = gate_client.post("/api/gate/entries", json={"category": "CARRO", "plaza": 2, "placa": " abc-123 ",
                                                    "nombre": "ana prueba", "tipo_persona": "FUNCIONARIO",
                                                    "documento": "1000000001"})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "PENDIENTE" and t["placa"] == "ABC123" and t["nombre"] == "ANA PRUEBA"
    assert len(t["ticket_code"]) >= 10 and "documento" not in t
    assert gate_client.get(f"/api/gate/entries/by-ticket/{t['ticket_code']}").json()["id"] == t["id"]


def test_catalog_endpoint(gate_client):
    c = gate_client.get("/api/gate/catalog").json()
    assert 79 in c["categories"]["CARRO"] and "OFICIAL" not in c["categories"]
    assert c["capacity"]["CARRO"]["53"] == 2


def test_unknown_ticket_is_404(gate_client):
    r = gate_client.get("/api/gate/entries/by-ticket/nope")
    assert r.status_code == 404 and r.json()["detail"] == "Ticket no encontrado"


def test_entry_validation(gate_client):
    base = {"nombre": "X", "tipo_persona": "CONTRATISTA"}
    no_plate = gate_client.post("/api/gate/entries", json={**base, "category": "CARRO", "plaza": 2})
    assert no_plate.status_code == 422 and "placa" in no_plate.json()["detail"].lower()
    bad_plaza = gate_client.post("/api/gate/entries", json={**base, "category": "CARRO", "plaza": 60, "placa": "AAA111"})
    assert bad_plaza.status_code == 422 and bad_plaza.json()["detail"] == "La plaza 60 no existe para CARRO"
    assert gate_client.post("/api/gate/entries",
                            json={**base, "category": "OFICIAL", "plaza": 1, "placa": "AAA111"}).status_code == 422
    assert gate_client.post("/api/gate/entries", json={**base, "category": "BICICLETA", "plaza": 3}).status_code == 201


def test_rate_limit_is_per_forwarded_ip(gate_client, monkeypatch):
    from app.auth import RateLimiter
    from app.routers import gate as gate_router
    monkeypatch.setattr(gate_router, "entry_limiter", RateLimiter(2, 600))
    body = {"category": "BICICLETA", "plaza": 4, "nombre": "Y", "tipo_persona": "FUNCIONARIO"}
    h1, h2 = {"X-Forwarded-For": "10.0.0.1"}, {"X-Forwarded-For": "10.0.0.2"}
    codes = [gate_client.post("/api/gate/entries", json=body, headers=h1).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    assert gate_client.post("/api/gate/entries", json=body, headers=h2).status_code == 201


# --- Task 4: portería ------------------------------------------------------------
def _pending(c, **kw):
    body = {"category": "CARRO", "plaza": 5, "placa": "PRB001", "nombre": "P", "tipo_persona": "FUNCIONARIO", **kw}
    r = c.post("/api/gate/entries", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _confirm(c, h, entry_id, by="Celador Prueba"):
    return c.post(f"/api/gate/porteria/entries/{entry_id}/confirm", json={"confirmed_by": by}, headers=h)


def _find_pending(c, h, entry_id):
    return next(x for x in c.get("/api/gate/porteria/pending", headers=h).json() if x["id"] == entry_id)


def test_confirm_flow_keeps_registration_time(gate_client, porteria_h):
    t = _pending(gate_client)
    assert _find_pending(gate_client, porteria_h, t["id"])["status"] == "PENDIENTE"
    r = _confirm(gate_client, porteria_h, t["id"], "Celador Uno")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DENTRO" and r.json()["entry_confirmed_by"] == "Celador Uno"
    assert r.json()["entry_at"] == t["entry_at"]
    again = _confirm(gate_client, porteria_h, t["id"], "X")
    assert again.status_code == 409 and again.json()["detail"] == "Este registro ya fue procesado"


def test_occupied_plaza_warns_but_does_not_block(gate_client, porteria_h):
    a = _pending(gate_client, plaza=8, placa="OCU001")
    _confirm(gate_client, porteria_h, a["id"])
    b = _pending(gate_client, plaza=8, placa="OCU002")
    assert any("Plaza 8 ocupada" in w for w in _find_pending(gate_client, porteria_h, b["id"])["warnings"])
    assert _confirm(gate_client, porteria_h, b["id"]).status_code == 200


def test_same_plate_inside_warns(gate_client, porteria_h):
    a = _pending(gate_client, plaza=9, placa="DUP001")
    _confirm(gate_client, porteria_h, a["id"])
    b = _pending(gate_client, plaza=10, placa="dup-001")
    assert any("DUP001 ya está dentro" in w for w in _find_pending(gate_client, porteria_h, b["id"])["warnings"])


def test_double_plaza_allows_two(gate_client, porteria_h):
    for placa in ("DBL001", "DBL002"):
        e = _pending(gate_client, plaza=53, placa=placa)
        assert _find_pending(gate_client, porteria_h, e["id"])["warnings"] == []
        _confirm(gate_client, porteria_h, e["id"])
    third = _pending(gate_client, plaza=53, placa="DBL003")
    assert any("Plaza 53 ocupada" in w for w in _find_pending(gate_client, porteria_h, third["id"])["warnings"])


def test_release_and_reject(gate_client, porteria_h):
    a = _pending(gate_client, plaza=16, placa="REL001")
    _confirm(gate_client, porteria_h, a["id"])
    r = gate_client.post(f"/api/gate/porteria/entries/{a['id']}/release", json={"confirmed_by": "C"}, headers=porteria_h)
    assert r.status_code == 200 and r.json()["status"] == "LIBERADO"
    assert all(x["id"] != a["id"] for x in gate_client.get("/api/gate/porteria/inside", headers=porteria_h).json())
    b = _pending(gate_client, plaza=17, placa="REJ001")
    r = gate_client.post(f"/api/gate/porteria/entries/{b['id']}/reject", json={"confirmed_by": "C"}, headers=porteria_h)
    assert r.status_code == 200 and r.json()["status"] == "RECHAZADO"
    assert gate_client.get(f"/api/gate/entries/by-ticket/{b['ticket_code']}").json()["status"] == "RECHAZADO"


def test_official_vehicle_direct_entry(gate_client, porteria_h):
    r = gate_client.post("/api/gate/porteria/entries", headers=porteria_h, json={
        "category": "OFICIAL", "placa": "OFI001", "nombre": "Directivo Prueba", "tipo_persona": "FUNCIONARIO",
        "conductor": "Conductor Prueba", "con_directivo": "CON", "confirmed_by": "C"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "DENTRO" and r.json()["conductor"] == "CONDUCTOR PRUEBA"
    bad = gate_client.post("/api/gate/porteria/entries", headers=porteria_h, json={
        "category": "OFICIAL", "placa": "OFI002", "nombre": "D", "tipo_persona": "FUNCIONARIO", "confirmed_by": "C"})
    assert bad.status_code == 422


def test_gate_endpoints_need_gate_permission(gate_client, ocupacion_h):
    assert gate_client.get("/api/gate/porteria/pending", headers=ocupacion_h).status_code == 403
    assert gate_client.get("/api/gate/porteria/pending").status_code == 401


def test_assigned_today_is_informative(gate_client, admin_h, monkeypatch):
    from datetime import datetime, timezone
    from app import gate
    monkeypatch.setattr(gate, "now_utc", lambda: datetime(2027, 3, 3, 15, 0, tzinfo=timezone.utc))  # miércoles
    r = gate_client.post("/api/periods", json={"year": 2027, "month": 3, "source": "template"}, headers=admin_h)
    assert r.status_code == 201, r.text
    slots = gate_client.get(f"/api/periods/{r.json()['id']}/slots", params={"category": "CARRO"}, headers=admin_h).json()
    slot = next(s for s in slots if s["slot_number"] == 2)
    assert gate_client.patch(f"/api/slots/{slot['id']}", json={"nombre": "Titular Prueba"},
                             headers=admin_h).status_code == 200
    e = _pending(gate_client, plaza=2, placa="ASG001")
    p = _find_pending(gate_client, admin_h, e["id"])
    assert "TITULAR PRUEBA" in (p["assigned_to"] or "").upper() and p["status"] == "PENDIENTE"


# --- Task 5: ocupación en vivo y semana -------------------------------------------
def test_live_counts(gate_client, porteria_h, ocupacion_h):
    from app import gate
    e = _pending(gate_client, plaza=20, placa="LIV001")
    _confirm(gate_client, porteria_h, e["id"])
    live = gate_client.get("/api/gate/occupancy/live", headers=ocupacion_h).json()
    carro = next(s for s in live["summary"] if s["category"] == "CARRO")
    assert carro["total"] == sum(gate.catalog()["CARRO"].values())
    assert carro["occupied"] >= 1 and carro["occupied"] + carro["free"] == carro["total"]
    p20 = next(p for p in live["plazas"]["CARRO"] if p["plaza"] == 20)
    assert any(o["placa"] == "LIV001" for o in p20["occupants"])
    assert all("documento" not in o for p in live["plazas"]["CARRO"] for o in p["occupants"])
    assert all(s["category"] != "OFICIAL" for s in live["summary"])


def test_yesterday_pending_confirmed_today_not_occupied(gate_client, porteria_h, ocupacion_h, monkeypatch):
    from datetime import datetime, timezone
    from app import gate
    monkeypatch.setattr(gate, "now_utc", lambda: datetime(2027, 5, 4, 22, 0, tzinfo=timezone.utc))   # martes
    e = _pending(gate_client, plaza=21, placa="AYE001")
    monkeypatch.setattr(gate, "now_utc", lambda: datetime(2027, 5, 5, 13, 0, tzinfo=timezone.utc))   # miércoles
    assert _confirm(gate_client, porteria_h, e["id"]).status_code == 200
    live = gate_client.get("/api/gate/occupancy/live", headers=ocupacion_h).json()
    assert all(o["id"] != e["id"] for p in live["plazas"]["CARRO"] for o in p["occupants"])
    week = gate_client.get("/api/gate/occupancy/week", params={"start": "2027-05-05"}, headers=ocupacion_h).json()
    assert week["start"] == "2027-05-03"
    days = {d["date"]: [x["id"] for x in d["entries"]] for d in week["days"]}
    assert list(days) == ["2027-05-03", "2027-05-04", "2027-05-05", "2027-05-06", "2027-05-07"]
    assert e["id"] in days["2027-05-04"]


def test_week_export_layout(gate_client, porteria_h, ocupacion_h):
    from datetime import timedelta
    from io import BytesIO
    import openpyxl
    from app import gate
    b = _pending(gate_client, category="BICICLETA", plaza=6, placa=None, nombre="Ciclista Prueba")
    _confirm(gate_client, porteria_h, b["id"])
    today = gate.today_bogota()
    monday = today - timedelta(days=today.weekday())
    r = gate_client.get("/api/gate/occupancy/week/export", params={"start": monday.isoformat()}, headers=ocupacion_h)
    assert r.status_code == 200
    assert f'ingresos_semana_{monday.isoformat()}.xlsx' in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert wb.sheetnames[-1] == "BICICLETAS (SEMANA)"
    ws = wb[wb.sheetnames[0]]
    assert [ws.cell(3, c).value for c in range(1, 7)] == ["# PARQUEADERO", "PLACA", "NOMBRE", "HORA REGISTRO",
                                                          "HORA SALIDA", "CONFIRMÓ"]
    assert [ws.cell(3, c).value for c in range(8, 14)] == ["PLACA", "CONDUCTOR", "INGRESA CON DIRECTIVO",
                                                          "HORA REGISTRO", "HORA SALIDA", "CONFIRMÓ"]
    assert ws["A4"].value == "VEHICULOS"
    assert ws["A3"].fill.fgColor.rgb == "FF002552" and ws["A3"].font.name == "Verdana"   # identidad visual
    assert ws["C5"].font.name == "Verdana" or ws["C5"].value is None
    bici = wb["BICICLETAS (SEMANA)"]
    assert [bici.cell(1, c).value for c in range(1, 9)] == ["NOMBRE", "DEPENDENCIA", "L", "M", "X", "J", "V", "TOTAL DÍAS"]
    names = [bici.cell(r_, 1).value for r_ in range(2, bici.max_row + 1)]
    assert "CICLISTA PRUEBA" in names


def test_occupancy_needs_permission(gate_client, porteria_h):
    assert gate_client.get("/api/gate/occupancy/live", headers=porteria_h).status_code == 403
    assert gate_client.get("/api/gate/occupancy/live").status_code == 401


# --- Revisión final ---------------------------------------------------------------
def test_shared_wifi_rush_is_not_blocked(gate_client):
    """Toda la entidad sale por una sola IP pública (NAT): 30 personas en 10 min no deben ver 429."""
    body = {"category": "BICICLETA", "plaza": 7, "nombre": "Z", "tipo_persona": "FUNCIONARIO"}
    h = {"X-Forwarded-For": "200.1.1.1"}
    codes = {gate_client.post("/api/gate/entries", json=body, headers=h).status_code for _ in range(30)}
    assert codes == {201}


def test_new_roles_can_change_their_password(gate_client, admin_h):
    r = gate_client.post("/api/users", json={"email": "porteria.clave@mintic.gov.co", "name": "Prueba clave",
                                             "role": "porteria"}, headers=admin_h)
    temp = r.json()["temp_password"]
    h = login(gate_client, "porteria.clave@mintic.gov.co", temp)
    r = gate_client.post("/api/auth/change-password", json={"current_password": temp, "new_password": "Porteria#2027"},
                         headers=h)
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is False


def test_editor_sees_occupancy_board_but_not_porteria(gate_client, admin_h):
    editor_h = make_user(gate_client, admin_h, "editor.tablero@mintic.gov.co", "editor")
    perms = gate_client.get("/api/auth/me", headers=editor_h).json()["permissions"]
    assert "occupancy" in perms and "gate" not in perms
    assert gate_client.get("/api/gate/occupancy/live", headers=editor_h).status_code == 200
    assert gate_client.get("/api/gate/porteria/pending", headers=editor_h).status_code == 403


# --- Salida registrada por el propio usuario ------------------------------------------
def test_user_registers_exit_with_ticket(gate_client, porteria_h):
    t = _pending(gate_client, category="BICICLETA", plaza=8, placa=None, nombre="Ciclista Salida")
    exit_url = f"/api/gate/entries/by-ticket/{t['ticket_code']}/exit"
    early = gate_client.post(exit_url)
    assert early.status_code == 409 and "no ha confirmado" in early.json()["detail"]
    _confirm(gate_client, porteria_h, t["id"])
    r = gate_client.post(exit_url)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "LIBERADO" and out["released_at"] and "documento" not in out
    again = gate_client.post(exit_url).json()
    assert again["released_at"] == out["released_at"]   # repetir no cambia la hora
    assert all(x["id"] != t["id"] for x in gate_client.get("/api/gate/porteria/inside", headers=porteria_h).json())
    assert gate_client.post("/api/gate/entries/by-ticket/nope/exit").status_code == 404


def test_exit_rejected_for_other_day_or_rejected(gate_client, porteria_h, monkeypatch):
    from datetime import timedelta
    from app import gate
    t = _pending(gate_client, category="BICICLETA", plaza=9, placa=None)
    _confirm(gate_client, porteria_h, t["id"])
    real = gate.now_utc
    monkeypatch.setattr(gate, "now_utc", lambda: real() + timedelta(days=1))
    r = gate_client.post(f"/api/gate/entries/by-ticket/{t['ticket_code']}/exit")
    assert r.status_code == 409 and "otro día" in r.json()["detail"]
    monkeypatch.undo()
    b = _pending(gate_client, category="BICICLETA", plaza=10, placa=None)
    gate_client.post(f"/api/gate/porteria/entries/{b['id']}/reject", json={"confirmed_by": "C"}, headers=porteria_h)
    assert gate_client.post(f"/api/gate/entries/by-ticket/{b['ticket_code']}/exit").status_code == 409
