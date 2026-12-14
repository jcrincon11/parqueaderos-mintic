# parqueaderos-mintic

- Antes de crear o modificar UI (`frontend/`), plantillas de correo o documentos oficiales, invoca la skill `mintic-identidad-visual` y cumple sus reglas (Ley 2345 de 2023: el logotipo solo dice `TIC`).
- Componentes de marca: `frontend/src/components/brand.tsx`. Tokens de color: `frontend/src/index.css`.
- Verificación: `python scripts/verify_excel.py`, `cd backend && python -m pytest -q`, `cd frontend && npm run build`.
  En la carpeta de OneDrive `tsc -b` falla con "No inputs were found" en `tsconfig.node.json` (entorno local); `npx tsc -p tsconfig.app.json --noEmit` + `npx vite build` sí sirven. Vercel no tiene el problema.

## Arquitectura de producción
- Base de datos: Supabase PostgreSQL (`https://ilfooueifetfomwrexbg.supabase.co`) vía Shared Pooler IPv4 `aws-0-us-east-2.pooler.supabase.com:6543` (modo transacción: sin sentencias preparadas, ver `backend/app/db.py`). Las tablas se crean con `create_all` al arrancar: una columna nueva en una tabla existente requiere migración manual.
- Backend: Render, servicio `parqueaderos-api` (`render.yaml`, plan gratuito con arranque en frío). Secretos solo como variables cifradas en Render: `DATABASE_URL`, `JWT_SECRET`, `SEED_*`, `BREVO_API_KEY`, `SMTP_*`; además `FRONTEND_URL`.
- Frontend: Vercel `https://parqueaderos-mintic.vercel.app`, desde `frontend/`.
- `git push origin main` despliega ambos automáticamente.

## Control de ingreso por QR
- Backend: `backend/app/gate.py` (reloj `now_utc`, catálogo físico, ocupación del día), `routers/gate.py` (`/api/gate/*`), `gate_export.py` (Excel semanal, Verdana 11). Pruebas: `backend/tests/test_gate.py`.
- Frontend: `pages/gate/` (`Ingreso`, `Ticket`, `Porteria`, `Ocupacion`, `GateShell`), `src/ticket.ts`, `pages/admin/QrPorteria.tsx`.
- Roles `porteria` / `ocupacion` sin permiso `read`: nunca darles acceso al panel. Pendientes no vencen.
- Salida: el usuario vuelve a escanear el QR y toca «Registrar mi salida» (`POST /api/gate/entries/by-ticket/{code}/exit`, solo DENTRO de hoy) o el celador usa «Liberar»; ambas guardan `released_at`, que sale en ticket, tablero semanal y Excel (HORA SALIDA).
- Piloto solo con bicicletas (dic. 2026 – mar. 2027): `PILOT_CATEGORIES` en `frontend/src/ticket.ts` oculta (archiva) carro, moto, patineta y oficial en formulario, portería y tablero. No borrar esas categorías del backend; para reactivarlas, `PILOT_CATEGORIES = null`. El editor también ve el tablero (`occupancy`).
- La planilla real de vigilancia (`30 DE NOVIEMBRE AL 4 DIC.xlsx`) tiene datos personales: está en `.gitignore`, nunca commitearla.

## Seguridad (el repositorio es PÚBLICO)
- NUNCA escribir contraseñas reales, el valor de `JWT_SECRET`, `DATABASE_URL`, credenciales SMTP, tokens ni datos personales sensibles de funcionarios en código, pruebas, este archivo o commits. Solo variables de entorno y datos ficticios en pruebas.
- Antes de cada commit: revisar `git status` (p. ej. `~$*.xlsx` de Excel abierto) y el diff en busca de secretos.
- `/api/health` devuelve solo `{"status": "ok"}`; los mensajes de error no deben incluir rutas internas. `/docs` está desactivado en producción salvo `ENABLE_API_DOCS=1`.
