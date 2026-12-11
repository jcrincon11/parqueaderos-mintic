# Control de ingreso diario por QR — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** QR público de portería → registro de ingreso con plaza digitada → confirmación del celador → ticket descargable; tablero en vivo y Excel semanal para áreas con un rol aislado.

**Architecture:** Módulo nuevo dentro del sistema actual (FastAPI + SQLAlchemy en Render, React/Vite en Vercel). Una tabla nueva `gate_entries`, un servicio `app/gate.py`, un router `app/routers/gate.py`, un exportador `app/gate_export.py`. Dos roles nuevos (`porteria`, `ocupacion`) con permisos propios (`gate`, `occupancy`) que no incluyen `read`, así quedan fuera del panel actual. Frontend: tres páginas nuevas (`/ingreso`, `/porteria`, `/ocupacion`) fuera de `AdminLayout`.

**Tech Stack:** Python 3 · FastAPI · SQLAlchemy 2 · openpyxl · pytest · React 19 · react-router 7 · Tailwind 4 · TypeScript. Una sola dependencia nueva: `qrcode` (npm) para el cartel imprimible (Task 10).

**Spec:** `docs/superpowers/specs/2026-12-11-control-ingreso-qr-design.md`

## Global Constraints

- Antes de cualquier cambio en `frontend/` invocar la skill `mintic-identidad-visual`; logo solo «TIC»; usar `BrandHeader`/`InstitutionalShell` de `frontend/src/components/brand.tsx` y tokens de `frontend/src/index.css`.
- Repositorio PÚBLICO: solo datos ficticios en pruebas; nunca abrir ni commitear `30 DE NOVIEMBRE AL 4 DIC.xlsx` (ya en `.gitignore`).
- Solo tablas nuevas (se crean con `create_all`); no agregar columnas a tablas existentes.
- Zona horaria de negocio: Colombia UTC−5 fija. Reusar `BOGOTA = timezone(timedelta(hours=-5), "COT")` (moverlo a `app/gate.py` e importarlo desde `portal.py`). Guardar en UTC.
- Horas siempre del servidor: el cliente nunca envía horas.
- Los pendientes nunca vencen. No hay hora de salida en ningún reporte.
- IP del cliente: `auth.client_ip(request)` (respeta `X-Forwarded-For` de Render).
- Mensajes de error en español, sin rutas internas.
- Verificación: `cd backend && python -m pytest -q`; frontend `cd frontend && npx tsc -p tsconfig.app.json --noEmit && npx vite build`.
- Commits locales por tarea; **`git push` solo con autorización explícita del usuario** (despliega a producción).

## Review Focus

1. **Registro cerca de medianoche:** un registro a las 11:30 p. m. hora Colombia (04:30 UTC del día siguiente) pertenece al día Colombia → `work_date` y hoja del Excel correctas. Test en Task 2.
2. **Muchas personas detrás del mismo proxy:** el límite anti-spam debe ser por IP real (`client_ip`), no por `request.client.host` (en Render sería la misma para todos y bloquearía a todo el edificio). Test en Task 3.
3. **Persona que pierde la pantalla de espera** (recarga, se va la señal): puede volver a su ticket; `ticket_code` se guarda en `localStorage` y `/ingreso` muestra «Ver mi último ticket». Código desconocido → 404 genérico. Tests en Task 3 y Task 7.
4. **Placa mal escrita o ausente:** «abc-123» se guarda `ABC123`; CARRO/MOTO sin placa → 422 con mensaje claro; BICICLETA/PATINETA sin placa → OK. Test en Task 3.
5. **Pendiente de ayer confirmado hoy:** queda en la hoja de su `work_date` (ayer) y **no** cuenta como ocupado hoy. Test en Task 5.

---

### Task 1: Roles `porteria` y `ocupacion` aislados

**Files:**
- Modify: `backend/app/security.py:12-13` (ROLES, ROLE_LABELS)
- Modify: `backend/app/auth.py:21-27` (PERMISSIONS + docstring de la matriz)
- Modify: `backend/app/schemas.py:222,228` (regex de rol)
- Create: `backend/tests/test_gate.py` (cabecera de entorno + helpers + tests de esta tarea)

**Interfaces:**
- Produces: roles `"porteria"` (label «Portería (celador)») y `"ocupacion"` (label «Ocupación (solo tablero)»); permisos `"gate"` = {admin, porteria}, `"occupancy"` = {admin, ocupacion}. `require("gate")`, `require("occupancy")`.
- Produces (tests): `make_user(client, email: str, role: str) -> dict[str, str]` (crea por `POST /api/users`, inicia sesión con `temp_password`, devuelve headers); fixtures `gate_client`, `admin_h`, `porteria_h`, `ocupacion_h`.

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_gate.py`. Copiar la cabecera de entorno de `test_api.py` (mismas variables ficticias) antes de importar `app`. Fixture `gate_client` module-scoped con `TestClient(app)`.

```python
def test_new_roles_have_only_their_permission(gate_client, porteria_h, ocupacion_h):
    me = gate_client.get("/api/auth/me", headers=porteria_h).json()
    assert me["permissions"] == ["gate"]
    me = gate_client.get("/api/auth/me", headers=ocupacion_h).json()
    assert me["permissions"] == ["occupancy"]

def test_new_roles_cannot_use_existing_panel(gate_client, porteria_h, ocupacion_h):
    for h in (porteria_h, ocupacion_h):
        assert gate_client.get("/api/periods", headers=h).status_code == 403
        assert gate_client.get("/api/macro-areas", headers=h).status_code == 403
        assert gate_client.get("/api/users", headers=h).status_code == 403

def test_admin_gets_gate_and_occupancy(gate_client, admin_h):
    perms = gate_client.get("/api/auth/me", headers=admin_h).json()["permissions"]
    assert "gate" in perms and "occupancy" in perms
```

- [ ] **Step 2: Run** `cd backend && python -m pytest tests/test_gate.py -q` → FAIL (rol inválido 422 al crear usuario).
- [ ] **Step 3: Implement** roles, labels, permisos y regex `^(admin|editor|consulta|porteria|ocupacion)$`.
- [ ] **Step 4: Run** `python -m pytest -q` (toda la suite) → PASS.
- [ ] **Step 5: Commit** `feat: roles porteria y ocupacion aislados del panel`.

---

### Task 2: Modelo `GateEntry` y servicio de catálogo/ocupación

**Files:**
- Modify: `backend/app/models.py` (añadir `GateEntry`)
- Create: `backend/app/gate.py`
- Modify: `backend/app/routers/portal.py:19` (importar `BOGOTA` de `app.gate`)
- Test: `backend/tests/test_gate.py`

**Interfaces:**
- Produces `GateEntry` (`__tablename__ = "gate_entries"`), campos exactos de la spec §6.2 sin campos de salida: `id, category, plaza (int|None), placa, plate_norm, nombre, documento, dependencia, tipo_persona, conductor, con_directivo, status, created_at, entry_at, entry_confirmed_at, entry_confirmed_by, released_at, ticket_code (String(16), unique, index), work_date (Date, index), ip`. Índice compuesto `ix_gate_day_status (work_date, status)`.
- Produces en `app/gate.py`:
  - `BOGOTA`, `CATEGORIES = ("CARRO","MOTO","BICICLETA","PATINETA","OFICIAL")`, `STATUSES = ("PENDIENTE","DENTRO","LIBERADO","RECHAZADO")`, `TIPOS_PERSONA = ("FUNCIONARIO","CONTRATISTA","VISITANTE")`, `CON_DIRECTIVO = ("CON","SIN","UNP","PARTICULAR")`.
  - `now_utc() -> datetime` (único punto de reloj; los tests lo parchean).
  - `today_bogota() -> date`; `to_work_date(dt_utc: datetime) -> date`.
  - `catalog() -> dict[str, dict[int, int]]` — categoría → {número de plaza: capacidad}; de `layout.LAYOUTS` (`expected_numbers`), capacidad 2 para `DOUBLE_CAR_SLOTS` en CARRO, 1 en el resto; sin OFICIAL.
  - `occupied_today(db) -> list[GateEntry]` — status DENTRO y `work_date == today_bogota()`.
  - `plaza_occupants(db, category: str, plaza: int) -> list[GateEntry]` — subconjunto de `occupied_today`.
  - `new_ticket_code() -> str` — `secrets.token_urlsafe(9)` recortado a 12.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import datetime, timezone
from app import gate

def test_catalog_matches_physical_lot():
    c = gate.catalog()
    assert set(c) == {"CARRO", "MOTO", "BICICLETA", "PATINETA"}
    assert 56 not in c["CARRO"] and 79 in c["CARRO"]
    assert c["CARRO"][53] == 2 and c["CARRO"][1] == 1
    assert max(c["MOTO"]) == 54 and max(c["BICICLETA"]) == 38

def test_work_date_uses_colombia_time():
    late = datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc)   # 11:30 p. m. del 8 en Bogotá
    assert gate.to_work_date(late).isoformat() == "2026-12-08"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_gate.py -q -k "catalog or work_date"` → FAIL (módulo no existe).
- [ ] **Step 3: Implement** modelo y funciones listadas.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat: modelo gate_entries y catálogo físico de plazas`.

---

### Task 3: Endpoints públicos (formulario QR y ticket)

**Files:**
- Create: `backend/app/routers/gate.py` (router `prefix="/api/gate"`, `tags=["gate"]`)
- Modify: `backend/app/main.py` (`include_router(gate.router)`)
- Modify: `backend/app/schemas.py` (esquemas de abajo)
- Test: `backend/tests/test_gate.py`

**Interfaces:**
- Produces schemas: `GateEntryIn {category, plaza: int|None, placa: str|None, nombre (1–120), documento: str|None (≤20), dependencia: str|None (≤120), tipo_persona}`; `GateEntryOut {id, category, plaza, placa, nombre, dependencia, tipo_persona, conductor, con_directivo, status, entry_at, entry_confirmed_at, entry_confirmed_by, work_date, warnings: list[str] = [], assigned_to: str|None = None}`; `TicketOut = GateEntryOut + ticket_code`; `CatalogOut {categories: dict[str, list[int]], capacity: dict[str, dict[int, int]]}`. `documento` **nunca** se devuelve en salidas públicas ni en el tablero.
- Endpoints:
  - `GET /api/gate/catalog` → `CatalogOut`.
  - `POST /api/gate/entries` (201) → `TicketOut`, status `PENDIENTE`, `entry_at = created_at = now_utc()`, `work_date = to_work_date(entry_at)`, `ip = client_ip`. Límite `RateLimiter(10, 10*60)` por `client_ip` → 429 «Demasiados registros desde este dispositivo. Intente en unos minutos.».
  - `GET /api/gate/entries/by-ticket/{code}` → `TicketOut` | 404 «Ticket no encontrado».
- Validación (422, mensaje en español): `category` en `CATEGORIES` menos OFICIAL (OFICIAL solo por portería); `plaza` requerida y presente en `catalog()[category]` («La plaza N no existe para CARRO»); `placa` requerida para CARRO/MOTO; `placa` normalizada con `normalize_plate_input`, `plate_norm` = `",".join(extract_plates(...))`; `nombre`/`dependencia` con `clean_text` y en mayúsculas.

- [ ] **Step 1: Write the failing tests**

```python
def test_public_entry_creates_pending_ticket(gate_client):
    r = gate_client.post("/api/gate/entries", json={"category": "CARRO", "plaza": 2, "placa": " abc-123 ",
        "nombre": "ana prueba", "tipo_persona": "FUNCIONARIO"})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "PENDIENTE" and t["placa"] == "ABC123" and t["nombre"] == "ANA PRUEBA"
    assert len(t["ticket_code"]) >= 10 and "documento" not in t
    assert gate_client.get(f"/api/gate/entries/by-ticket/{t['ticket_code']}").json()["id"] == t["id"]

def test_unknown_ticket_is_404(gate_client):
    assert gate_client.get("/api/gate/entries/by-ticket/nope").status_code == 404

def test_entry_validation(gate_client):
    base = {"nombre": "X", "tipo_persona": "CONTRATISTA"}
    assert gate_client.post("/api/gate/entries", json={**base, "category": "CARRO", "plaza": 2}).status_code == 422
    assert gate_client.post("/api/gate/entries", json={**base, "category": "CARRO", "plaza": 60, "placa": "AAA111"}).status_code == 422
    assert gate_client.post("/api/gate/entries", json={**base, "category": "OFICIAL", "plaza": 1, "placa": "AAA111"}).status_code == 422
    assert gate_client.post("/api/gate/entries", json={**base, "category": "BICICLETA", "plaza": 3}).status_code == 201

def test_rate_limit_is_per_forwarded_ip(gate_client, monkeypatch):
    from app.routers import gate as gate_router
    monkeypatch.setattr(gate_router, "entry_limiter", gate_router.RateLimiter(2, 600))
    body = {"category": "BICICLETA", "plaza": 4, "nombre": "Y", "tipo_persona": "FUNCIONARIO"}
    h1, h2 = {"X-Forwarded-For": "10.0.0.1"}, {"X-Forwarded-For": "10.0.0.2"}
    assert [gate_client.post("/api/gate/entries", json=body, headers=h1).status_code for _ in range(3)] == [201, 201, 429]
    assert gate_client.post("/api/gate/entries", json=body, headers=h2).status_code == 201
```

- [ ] **Step 2: Run** `python -m pytest tests/test_gate.py -q` → FAIL (404 en rutas).
- [ ] **Step 3: Implement** router, schemas y registro en `main.py`.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat: registro público de ingreso y consulta de ticket`.

---

### Task 4: Endpoints de portería (confirmar, rechazar, liberar, registro directo)

**Files:**
- Modify: `backend/app/routers/gate.py`, `backend/app/gate.py`, `backend/app/schemas.py`
- Test: `backend/tests/test_gate.py`

**Interfaces:**
- Consumes: `require("gate")`, `GateEntryOut`, `plaza_occupants`, `catalog`.
- Produces en `app/gate.py`:
  - `entry_warnings(db, e: GateEntry) -> list[str]` — «Plaza N ocupada por NOMBRE» si ocupantes (excluyéndose) ≥ capacidad; «La placa ABC123 ya está dentro (plaza N)» si otra entrada DENTRO hoy comparte un `plate_norm`.
  - `assigned_today(db, category: str, plaza: int) -> str | None` — busca el `Period` del mes calendario Colombia actual (`year`, `month` de `today_bogota()`); entre sus `ParkingSlot` con esa categoría y `slot_number`, devuelve los nombres (unidos con « / ») de los que tienen `nombre` y, si la categoría usa días (PATINETA), el campo del día de hoy no vacío; sábado/domingo o sin periodo → `None`. CARRO→`Category.CARRO`, etc.
- Schemas: `ConfirmIn {confirmed_by: str (1–80)}`; `PorteriaEntryIn = GateEntryIn + conductor, con_directivo, confirmed_by` (permite OFICIAL; para OFICIAL `plaza` opcional y sin validar, `conductor` y `con_directivo` requeridos).
- Endpoints (todos `require("gate")`, todos auditan con `svc.audit(db, f"{user.email} ({confirmed_by})", action, field=f"gate:{id}", new=...)`):
  - `GET /api/gate/porteria/pending` → PENDIENTE de cualquier día, más antiguos primero, con `warnings` y `assigned_to`.
  - `GET /api/gate/porteria/inside` → `occupied_today`, por categoría y plaza.
  - `POST /api/gate/porteria/entries` (201) → queda DENTRO de una vez, `entry_confirmed_at = entry_at = now_utc()`.
  - `POST /api/gate/porteria/entries/{id}/confirm` (body `ConfirmIn`) → PENDIENTE→DENTRO; `entry_confirmed_at = now_utc()`; **no** cambia `entry_at`. Otro estado → 409 «Este registro ya fue procesado».
  - `POST .../{id}/reject` (body `ConfirmIn`) → PENDIENTE→RECHAZADO.
  - `POST .../{id}/release` (body `ConfirmIn`) → DENTRO→LIBERADO, `released_at = now_utc()`.

- [ ] **Step 1: Write the failing tests**

```python
def _pending(c, **kw):
    body = {"category": "CARRO", "plaza": 5, "placa": "PRB001", "nombre": "P", "tipo_persona": "FUNCIONARIO", **kw}
    return c.post("/api/gate/entries", json=body).json()

def test_confirm_flow_keeps_registration_time(gate_client, porteria_h):
    t = _pending(gate_client)
    assert any(p["id"] == t["id"] for p in gate_client.get("/api/gate/porteria/pending", headers=porteria_h).json())
    r = gate_client.post(f"/api/gate/porteria/entries/{t['id']}/confirm", json={"confirmed_by": "Celador Uno"}, headers=porteria_h)
    assert r.status_code == 200 and r.json()["status"] == "DENTRO"
    assert r.json()["entry_at"] == t["entry_at"] and r.json()["entry_confirmed_by"] == "Celador Uno"
    assert gate_client.post(f"/api/gate/porteria/entries/{t['id']}/confirm", json={"confirmed_by": "X"}, headers=porteria_h).status_code == 409

def test_occupied_plaza_warns_but_does_not_block(gate_client, porteria_h):
    a = _pending(gate_client, plaza=8, placa="OCU001")
    gate_client.post(f"/api/gate/porteria/entries/{a['id']}/confirm", json={"confirmed_by": "C"}, headers=porteria_h)
    b = _pending(gate_client, plaza=8, placa="OCU002")
    p = next(x for x in gate_client.get("/api/gate/porteria/pending", headers=porteria_h).json() if x["id"] == b["id"])
    assert any("Plaza 8 ocupada" in w for w in p["warnings"])

def test_double_plaza_allows_two(gate_client, porteria_h):
    for placa in ("DBL001", "DBL002"):
        e = _pending(gate_client, plaza=53, placa=placa)
        gate_client.post(f"/api/gate/porteria/entries/{e['id']}/confirm", json={"confirmed_by": "C"}, headers=porteria_h)
    third = _pending(gate_client, plaza=53, placa="DBL003")
    p = next(x for x in gate_client.get("/api/gate/porteria/pending", headers=porteria_h).json() if x["id"] == third["id"])
    assert any("Plaza 53 ocupada" in w for w in p["warnings"])

def test_release_and_reject(gate_client, porteria_h): ...
    # confirmar → release → ya no aparece en /inside; otro pendiente → reject → status RECHAZADO

def test_official_vehicle_direct_entry(gate_client, porteria_h):
    r = gate_client.post("/api/gate/porteria/entries", headers=porteria_h, json={"category": "OFICIAL", "placa": "OFI001",
        "nombre": "Directivo Prueba", "tipo_persona": "FUNCIONARIO", "conductor": "Conductor Prueba",
        "con_directivo": "CON", "confirmed_by": "C"})
    assert r.status_code == 201 and r.json()["status"] == "DENTRO"

def test_gate_endpoints_need_gate_permission(gate_client, ocupacion_h):
    assert gate_client.get("/api/gate/porteria/pending", headers=ocupacion_h).status_code == 403
    assert gate_client.get("/api/gate/porteria/pending").status_code == 401

def test_assigned_today_is_informative(gate_client, admin_h, monkeypatch):
    # parchear gate.now_utc a un miércoles de marzo 2027; crear periodo 2027/3 por API (source template);
    # PATCH del cupo CARRO plaza 2 con nombre «TITULAR PRUEBA»; registrar en plaza 2 →
    # en /pending: assigned_to == "TITULAR PRUEBA" y el registro sigue PENDIENTE (no bloquea)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_gate.py -q` → FAIL.
- [ ] **Step 3: Implement** funciones y endpoints.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat: portería confirma, rechaza, libera y registra oficiales`.

---

### Task 5: Tablero en vivo, semana y Excel semanal

**Files:**
- Modify: `backend/app/routers/gate.py`, `backend/app/schemas.py`
- Create: `backend/app/gate_export.py`
- Test: `backend/tests/test_gate.py`

**Interfaces:**
- Schemas: `LiveCategory {category, total: int, occupied: int, free: int}`; `LiveOut {as_of: datetime, summary: list[LiveCategory], plazas: dict[str, list[{plaza, capacity, occupants: list[GateEntryOut]}]], oficiales: list[GateEntryOut]}` (`total` = suma de capacidades; OFICIAL va solo en `oficiales`); `WeekOut {start: date, days: list[{date, entries: list[GateEntryOut]}]}`.
- Endpoints (`require("occupancy")`):
  - `GET /api/gate/occupancy/live` → `LiveOut` (de `occupied_today`).
  - `GET /api/gate/occupancy/week?start=YYYY-MM-DD` → `start` se ajusta al lunes; días lunes–viernes siempre, sábado/domingo solo si tienen entradas; entradas DENTRO o LIBERADO por `work_date` (no PENDIENTE ni RECHAZADO).
  - `GET /api/gate/occupancy/week/export?start=` → xlsx, `Content-Disposition: attachment; filename="ingresos_semana_YYYY-MM-DD.xlsx"`.
- `gate_export.export_week(days: list[tuple[date, list[GateEntry]]]) -> BytesIO`:
  - Una hoja por día, nombre `"DD MES"` en mayúsculas en español (p. ej. `"30 NOVIEMBRE"`). A1 = fecha (dd/mm/aaaa).
  - Bloque izquierdo encabezado fila 3: `A # PARQUEADERO | B PLACA | C NOMBRE | D HORA REGISTRO | E CONFIRMÓ`; filas-título `VEHICULOS` (CARRO), `MOTOCICLETAS` (MOTO), `BICICLETAS` (BICICLETA y PATINETA, sin placa), ordenadas por plaza.
  - Bloque oficial desde G: `G PLACA | H CONDUCTOR | I INGRESA CON DIRECTIVO | J HORA REGISTRO | K CONFIRMÓ`.
  - Hora en formato `hh:mm a. m./p. m.` hora Colombia.
  - Hoja final `BICICLETAS (SEMANA)`: `NOMBRE | DEPENDENCIA | L | M | X | J | V | TOTAL DÍAS` con «X» por día (agrupar por nombre normalizado con `fold`).
  - Encabezados en negrilla con relleno del color institucional (`#3366CC`, texto blanco); anchos de columna legibles.

- [ ] **Step 1: Write the failing tests**

```python
def test_live_counts(gate_client, ocupacion_h):
    live = gate_client.get("/api/gate/occupancy/live", headers=ocupacion_h).json()
    carro = next(s for s in live["summary"] if s["category"] == "CARRO")
    assert carro["total"] == sum(gate.catalog()["CARRO"].values())
    assert carro["occupied"] + carro["free"] == carro["total"]
    assert all("documento" not in o for p in live["plazas"]["CARRO"] for o in p["occupants"])

def test_yesterday_pending_confirmed_today_not_occupied(gate_client, porteria_h, ocupacion_h, monkeypatch):
    # parchear gate.now_utc al día D, crear pendiente; parchear a D+1, confirmar;
    # /live no lo cuenta; /week de esa semana lo muestra en el día D

def test_week_export_layout(gate_client, ocupacion_h):
    r = gate_client.get("/api/gate/occupancy/week/export", params={"start": <lunes de hoy>}, headers=ocupacion_h)
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert wb.sheetnames[-1] == "BICICLETAS (SEMANA)"
    ws = wb[wb.sheetnames[0]]
    assert [ws.cell(3, c).value for c in range(1, 6)] == ["# PARQUEADERO", "PLACA", "NOMBRE", "HORA REGISTRO", "CONFIRMÓ"]
    assert ws["A4"].value == "VEHICULOS"

def test_occupancy_needs_permission(gate_client, porteria_h):
    assert gate_client.get("/api/gate/occupancy/live", headers=porteria_h).status_code == 403
```

- [ ] **Step 2: Run** `python -m pytest tests/test_gate.py -q` → FAIL.
- [ ] **Step 3: Implement** endpoints y `export_week`.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** `feat: tablero de ocupación en vivo y Excel semanal`.

---

### Task 6: Frontend base — tipos, cliente API y enrutamiento por rol

**Files:**
- Modify: `frontend/src/api.ts` (`Role`, `Permission`, `ROLE_LABELS`, tipos y `gateApi`)
- Modify: `frontend/src/main.tsx` (rutas)
- Modify: `frontend/src/pages/admin/AdminLayout.tsx` (redirección si falta `read`)
- Modify: `frontend/src/pages/admin/Users.tsx:8` (descripciones de los dos roles)
- Create: `frontend/src/lib/home.ts`

**Interfaces:**
- Produces: `Role` += `'porteria' | 'ocupacion'`; `Permission` += `'gate' | 'occupancy'`; tipos TS espejo de `GateEntryOut`, `TicketOut`, `CatalogOut`, `LiveOut`, `WeekOut`.
- Produces `gateApi`: `catalog()`, `createEntry(body)`, `ticket(code)`, `pending()`, `inside()`, `directEntry(body)`, `confirm(id, by)`, `reject(id, by)`, `release(id, by)`, `live()`, `week(start)`, `downloadWeek(start)` (públicos sin auth; el resto con auth, mismo `request<T>()`).
- Produces `homeFor(user: Me): string` → `'/porteria'` si tiene `gate` y no `read`; `'/ocupacion'` si tiene `occupancy` y no `read`; si no `'/admin'`.
- Rutas: `/ingreso` y `/ingreso/ticket/:code` (públicas, Task 7), `/porteria` (Task 8), `/ocupacion` (Task 9), `/admin/qr` con `RequirePerm perm="gate"` (Task 10). En esta tarea apuntan a componentes mínimos que solo muestran el título.
- `AdminLayout`: si hay usuario sin `read` → `<Navigate to={homeFor(user)} replace />`. Ítem de menú «Ocupación» (`perm: 'occupancy'`) que enlaza a `/ocupacion` y «QR de portería» (`perm: 'gate'`) a `/admin/qr`.

- [ ] **Step 1:** Invocar la skill `mintic-identidad-visual`.
- [ ] **Step 2: Implement** lo listado.
- [ ] **Step 3: Verify** `cd frontend && npx tsc -p tsconfig.app.json --noEmit && npx vite build` → sin errores.
- [ ] **Step 4: Manual check** con backend local: un usuario `porteria` que entra por `/admin` termina en `/porteria`; `ocupacion` en `/ocupacion`; admin ve los dos ítems nuevos.
- [ ] **Step 5: Commit** `feat(frontend): roles nuevos y rutas del módulo de ingreso`.

---

### Task 7: Página pública `/ingreso` y ticket descargable

**Files:**
- Create: `frontend/src/pages/gate/Ingreso.tsx`, `frontend/src/pages/gate/Ticket.tsx`, `frontend/src/lib/ticket.ts`

**Interfaces:**
- Consumes: `gateApi.catalog/createEntry/ticket`.
- Produces `lib/ticket.ts`:
  - `drawTicket(t: TicketOut, logo: HTMLImageElement): HTMLCanvasElement` — 1080×1600 px, fondo blanco, franja superior institucional con `logo-tic-color.png`, «Ticket de parqueadero», folio `N.º {id}`, categoría, plaza, placa, nombre, dependencia, fecha y hora de registro (Colombia), «Confirmado por {entry_confirmed_by}».
  - `downloadPng(canvas, filename)` vía `canvas.toBlob`.
  - `downloadPdf(canvas, filename)` — PDF de una página escrito a mano que incrusta `canvas.toDataURL('image/jpeg', 0.92)` como XObject `/DCTDecode` (sin dependencias).
- Comportamiento:
  - `/ingreso`: formulario móvil (tipo de vehículo con botones grandes, plaza como `select` del catálogo según tipo, placa solo para carro/moto, nombre, dependencia, funcionario/contratista/visitante, cédula opcional). Al enviar guarda `ticket_code` en `localStorage['parq_last_ticket']` y navega a `/ingreso/ticket/:code`. Si hay uno guardado de hoy, muestra el enlace «Ver mi último ticket».
  - `/ingreso/ticket/:code`: consulta cada 5 s mientras PENDIENTE («Espere la confirmación del celador»); DENTRO → ticket en pantalla + **Descargar imagen** / **Descargar PDF**; RECHAZADO → «El celador rechazó el registro; verifique los datos» con botón para registrarse de nuevo; 404 → «Ticket no encontrado».

- [ ] **Step 1:** Invocar `mintic-identidad-visual`.
- [ ] **Step 2: Implement** páginas y `lib/ticket.ts`.
- [ ] **Step 3: Verify** tsc + vite build sin errores.
- [ ] **Step 4: Manual check** en el navegador (viewport de celular): registrar → confirmar desde la API como portería → la pantalla cambia sola → PNG y PDF se descargan y abren; recargar la página conserva el ticket.
- [ ] **Step 5: Commit** `feat(frontend): formulario QR de ingreso y ticket PNG/PDF`.

---

### Task 8: Página `/porteria`

**Files:**
- Create: `frontend/src/pages/gate/Porteria.tsx`, `frontend/src/pages/gate/GateShell.tsx` (layout con login para porteria/ocupacion: si no hay usuario muestra `<Login />`; si falta el permiso, `Navigate` a `homeFor`)

**Interfaces:**
- Consumes: `gateApi.pending/inside/confirm/reject/release/directEntry`, `homeFor`.
- Comportamiento:
  - «¿Quién confirma?»: se pide la primera vez y se guarda en `localStorage['parq_porteria_nombre']`; visible arriba con botón «Cambiar».
  - Banda de alerta fija con contador de pendientes (rojo si > 0); refresco cada 10 s; vibración (`navigator.vibrate`) cuando aumenta el contador.
  - Pestañas **Pendientes** (tarjetas con datos, `warnings` en ámbar, «Asignada hoy a X» en gris, botones Confirmar / Rechazar; pendientes de días anteriores con su fecha), **Dentro** (buscador por placa/nombre/plaza, botón Liberar con confirmación), **Registrar** (formulario directo, incluye OFICIAL con conductor y con directivo).

- [ ] **Step 1:** Invocar `mintic-identidad-visual`.
- [ ] **Step 2: Implement.**
- [ ] **Step 3: Verify** tsc + vite build.
- [ ] **Step 4: Manual check** en viewport de celular: confirmar, rechazar, liberar, registrar oficial; el contador baja; aviso de plaza ocupada visible.
- [ ] **Step 5: Commit** `feat(frontend): pantalla de portería para el celador`.

---

### Task 9: Página `/ocupacion`

**Files:**
- Create: `frontend/src/pages/gate/Ocupacion.tsx` (dentro de `GateShell` con `perm="occupancy"`)

**Interfaces:**
- Consumes: `gateApi.live/week/downloadWeek`.
- Comportamiento:
  - **En vivo:** tarjetas por categoría (total / ocupadas / libres), refresco cada 20 s y hora de «actualizado»; cuadrícula de plazas por categoría (libre verde claro, ocupada azul institucional, doble con «1/2» o «2/2»); al tocar una ocupada, panel con nombre, placa, dependencia, hora de registro. Lista de vehículos oficiales dentro. Buscador «¿Dónde está?» por nombre/placa.
  - **Semana:** selector de semana (lunes), tabla por día, botón **Descargar Excel**.
  - Sin enlaces al panel actual para el rol `ocupacion`.

- [ ] **Step 1:** Invocar `mintic-identidad-visual`.
- [ ] **Step 2: Implement.**
- [ ] **Step 3: Verify** tsc + vite build.
- [ ] **Step 4: Manual check**: la cuadrícula cambia tras confirmar/liberar en portería (≤ 20 s); el Excel descargado abre con una hoja por día y la hoja de bicicletas.
- [ ] **Step 5: Commit** `feat(frontend): tablero de ocupación y reporte semanal`.

---

### Task 10: Cartel QR, keep-alive y documentación

**Files:**
- Create: `frontend/src/pages/admin/QrPorteria.tsx` (npm `qrcode` + `@types/qrcode`)
- Create: `.github/workflows/keepalive.yml`
- Modify: `README.md`, `CLAUDE.md` (sección del módulo de ingreso: roles, rutas, tabla nueva)

**Interfaces:**
- `QrPorteria`: cartel imprimible (A4, `@media print`) con logo TIC, «Registre su ingreso al parqueadero», QR a `${window.location.origin}/ingreso`, la URL en texto y botón Imprimir.
- `keepalive.yml`: `on: schedule: cron: "*/10 11-23 * * 1-6"` y `"*/10 0 * * 2-6"` (6:00 a. m.–8:00 p. m. Colombia, lunes–sábado) + `workflow_dispatch`; un paso `curl -fsS "${{ vars.API_URL }}/api/health"`. La URL va en la variable de repositorio `API_URL` (no es secreta, pero no se escribe en el archivo).

- [ ] **Step 1:** Invocar `mintic-identidad-visual`; `cd frontend && npm install qrcode @types/qrcode`.
- [ ] **Step 2: Implement** página, workflow y docs.
- [ ] **Step 3: Verify** suite completa: `cd backend && python -m pytest -q` → PASS; `cd frontend && npx tsc -p tsconfig.app.json --noEmit && npx vite build` → OK; `git status` sin xlsx ni secretos.
- [ ] **Step 4: Commit** `feat: cartel QR de portería, keep-alive y documentación`.
- [ ] **Step 5:** Avisar al usuario: crear la variable `API_URL` en GitHub, crear las cuentas `porteria`/`ocupacion` desde Usuarios, y pedir autorización para `git push origin main`.
