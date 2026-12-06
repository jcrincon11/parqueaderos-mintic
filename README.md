# Parqueaderos – asignación mensual

Reemplaza la edición manual de `plantilla_base.xlsx`. Cada macro-área diligencia **solo sus plazas** por un enlace único; el admin controla periodos, áreas y sorteos, y exporta un `.xlsx` idéntico a la plantilla con los datos actualizados.

## Estructura
```
plantilla_base.xlsx        plantilla original (también se usa para exportar)
scripts/verify_excel.py    verifica la lectura de la plantilla contra las reglas
backend/  FastAPI + SQLAlchemy + openpyxl
  app/layout.py            mapa exacto hoja/fila/columna de cada campo
  app/normalize.py         limpieza, placas y reglas de Macro-Áreas
  app/excel_import.py      plantilla -> cupos (sheet_name + excel_row + slot_index)
  app/excel_export.py      cupos -> plantilla (solo celdas modificadas)
  tests/test_api.py        pruebas (import, candados, exportación celda a celda)
frontend/ React + Vite + TypeScript + Tailwind
```

## Ejecutar en local
```bash
# Backend (http://localhost:8000, docs en /docs)
cd backend
pip install -r requirements.txt
SEED_ADMIN_PASSWORD='Una#Clave1' python -m uvicorn app.main:app --reload --port 8000

# Frontend (http://localhost:5173, /api se redirige al backend)
cd frontend
npm install
npm run dev
```
Entre a `http://localhost:5173/admin` con `jcrincon@mintic.gov.co` y la contraseña de `SEED_ADMIN_PASSWORD`, cree el periodo importando la plantilla y copie los enlaces en **Enlaces por área**.

Verificar plantilla y pruebas:
```bash
python scripts/verify_excel.py
cd backend && python -m pytest -q
```

## Variables de entorno (backend)
| Variable | Por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | `sqlite:///backend/parqueaderos.db` | PostgreSQL/Supabase: `postgresql+psycopg://user:pass@host:5432/db` (instalar `psycopg[binary]`) |
| `JWT_SECRET` | `ADMIN_TOKEN` | firma de las sesiones (Render la genera) |
| `JWT_HOURS` / `INVITE_HOURS` | `10` / `72` | duración de la sesión y del enlace de activación |
| `FRONTEND_URL` | `http://localhost:5173` | base de los enlaces de activación de los correos |
| `ALLOWED_EMAIL_DOMAINS` | `mintic.gov.co` | dominios que se pueden invitar (vacío = cualquiera) |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | `jcrincon@mintic.gov.co` / — | administrador inicial (se crea al arrancar si no existe) |
| `SEED_EDITOR_EMAIL` / `SEED_EDITOR_PASSWORD` | `kbolivar@mintic.gov.co` / — | editor inicial |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` | — / `587` / … / `starttls` | envío de bienvenidas, enlaces y recuperación; sin `SMTP_HOST` el panel muestra la contraseña temporal o el enlace para copiarlos |
| `TEMPLATE_PATH` | `../plantilla_base.xlsx` | plantilla para importar/exportar |
| `CORS_ORIGINS` | `http://localhost:5173` | orígenes permitidos, separados por coma |
| `ENABLE_API_DOCS` | — | `1` para publicar `/docs` en producción (con SQLite local siempre está activo) |

## Roles (RBAC)
| Rol | Acceso |
|---|---|
| `admin` | Todo: cupos, periodos (incluido eliminarlos), enlaces, auditoría, exportación y **gestión de usuarios** |
| `editor` | Ve y edita cupos, crea/abre/cierra/activa periodos, enlaces y auditoría. Sin usuarios ni eliminación de periodos |
| `consulta` | Solo lectura: cupos, vehículos, funcionarios, placas, ocupación, duplicados y exportación Excel |
| `enlace_dependencia` | No es un usuario: el enlace tokenizado `/registro/<código>` de cada macro-área permite diligenciar solo sus plazas |

Los usuarios se crean en **Usuarios** (solo admin): el sistema genera una **contraseña temporal** (primera palabra del nombre o del correo + carácter especial + 4 dígitos aleatorios, p. ej. `Nombre#1234`), la muestra una sola vez para copiarla y, si SMTP está configurado, la envía en el correo de bienvenida. La persona ingresa de inmediato y verá un aviso recomendando cambiarla en **Mi cuenta** (`must_change_password`). Para restablecer el acceso, el admin elige *Clave temporal* (nueva contraseña temporal, cierra sesiones) o *Enlace* (enlace de un solo uso `/activar/<token>` para que la persona cree su contraseña). Cualquier usuario puede editar su nombre en **Mi cuenta** (`PATCH /api/auth/me`); el admin puede editar el de todos, incluido el suyo. Política: mínimo 8 caracteres, una mayúscula, un número y un carácter especial. Contraseñas con bcrypt; sesiones JWT HS256 que se invalidan al cambiar clave, rol o estado.

**¿Olvidó su contraseña?** En el login, la persona pide un enlace (`POST /api/auth/forgot-password`). La respuesta es siempre la misma exista o no el correo (no revela cuentas), el enlace vence en 1 hora y es de un solo uso, y hay límite de 3 solicitudes cada 15 min por IP y por correo. Requiere SMTP; sin `SMTP_HOST` solo queda una advertencia en el log.

## Reglas clave
- Cada cupo guarda su coordenada inmutable `sheet_name` + `excel_row` (+ `slot_index` 1/2 en las 15 plazas dobles de carro).
- El portal solo devuelve y permite editar cupos de la macro-área del enlace en el periodo activo; N°, área, SORTEO y plazas fijas son de solo lectura y el servidor rechaza cualquier intento de cambiarlos.
- Periodo cerrado ⇒ portal en solo lectura (HTTP 423 al intentar guardar).
- El portal rechaza (HTTP 409) una placa que ya figura en otra plaza del mismo periodo e indica dónde; la administración solo recibe advertencia. Las dependencias solo pueden editar las plazas existentes de su macro-área (no pueden crear cupos).
- "Copiar del mes anterior" clona el periodo; opcionalmente vacía funcionario y vehículo de los cupos de sorteo (conserva N°, área y la marca/etiqueta SORTEO).
- Exportación: solo se escriben las celdas cuyo valor cambió; el relleno verde `#92D050` solo se pone/quita si cambió el estado de sorteo. Todo lo demás queda igual que en la plantilla.
- Toda modificación queda en `audit_logs` (actor, plaza, campo, valor anterior → nuevo, fecha/hora, IP).
