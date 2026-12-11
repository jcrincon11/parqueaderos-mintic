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


def test_work_date_uses_colombia_time():
    from datetime import datetime, timezone
    from app import gate
    late = datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc)   # 11:30 p. m. del 8 en Bogotá
    assert gate.to_work_date(late).isoformat() == "2026-12-08"
