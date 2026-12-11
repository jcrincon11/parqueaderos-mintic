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
| `JWT_HOURS` / `LINK_VALID_DAYS` | `10` / `30` | duración de la sesión; vigencia técnica de los enlaces de activación/restablecimiento (no se muestra al usuario: se invalidan al usarse o al generar uno nuevo) |
| `FRONTEND_URL` | `http://localhost:5173` | base de los enlaces de activación de los correos |
| `ALLOWED_EMAIL_DOMAINS` | `mintic.gov.co` | dominios que se pueden invitar (vacío = cualquiera) |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | `jcrincon@mintic.gov.co` / — | administrador inicial (se crea al arrancar si no existe) |
| `SEED_EDITOR_EMAIL` / `SEED_EDITOR_PASSWORD` | `kbolivar@mintic.gov.co` / — | editor inicial |
| `BREVO_API_KEY` | — | envío de correos por la API HTTPS de Brevo (puerto 443). Tiene prioridad sobre SMTP; es la opción para Render gratuito, que bloquea los puertos 25/465/587. El remitente es `SMTP_FROM` (debe estar verificado en Brevo) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` | — / `587` / … / `starttls` | envío de bienvenidas, enlaces y recuperación; sin `SMTP_HOST` el panel muestra la contraseña temporal o el enlace para copiarlos |
| `TEMPLATE_PATH` | `../plantilla_base.xlsx` | plantilla para importar/exportar |
| `CORS_ORIGINS` | `http://localhost:5173` | orígenes permitidos, separados por coma |
| `ENABLE_API_DOCS` | — | `1` para publicar `/docs` en producción (con SQLite local siempre está activo) |

## Roles (RBAC)
| Rol | Acceso |
|---|---|
| `admin` | Todo: cupos, periodos (incluido eliminarlos), enlaces, auditoría, exportación y **gestión de usuarios** |
| `editor` | Ve y edita cupos, crea/abre/cierra/activa periodos, enlaces, auditoría y tablero de ocupación en vivo. Sin usuarios ni eliminación de periodos |
| `consulta` | Solo lectura: cupos, vehículos, funcionarios, placas, ocupación, duplicados y exportación Excel |
| `porteria` | Cuenta compartida del celador: solo `/porteria` (confirmar ingresos, rechazar, liberar plazas, registrar oficiales). Sin acceso al panel |
| `ocupacion` | Áreas interesadas: solo `/ocupacion` (tablero en vivo y Excel semanal). Sin acceso al panel |
| `enlace_dependencia` | No es un usuario: el enlace tokenizado `/registro/<código>` de cada macro-área permite diligenciar solo sus plazas |

Los usuarios se crean en **Usuarios** (solo admin): el sistema genera una **contraseña temporal** (primera palabra del nombre o del correo + carácter especial + 4 dígitos aleatorios, p. ej. `Nombre#1234`), la muestra una sola vez para copiarla y, si SMTP está configurado, la envía en el correo de bienvenida. La persona ingresa de inmediato y verá un aviso recomendando cambiarla en **Mi cuenta** (`must_change_password`). Para restablecer el acceso, el admin elige *Clave temporal* (nueva contraseña temporal, cierra sesiones) o *Enlace* (enlace de un solo uso `/activar/<token>` para que la persona cree su contraseña). Cualquier usuario puede editar su nombre en **Mi cuenta** (`PATCH /api/auth/me`); el admin puede editar el de todos, incluido el suyo. Política: mínimo 8 caracteres, una mayúscula, un número y un carácter especial. Contraseñas con bcrypt; sesiones JWT HS256 que se invalidan al cambiar clave, rol o estado.

**¿Olvidó su contraseña?** En el login, la persona pide un enlace (`POST /api/auth/forgot-password`). La respuesta es siempre la misma exista o no el correo (no revela cuentas), el enlace es de un solo uso (se anula al usarse, al pedir otro o al cambiar la contraseña), y hay límite de 3 solicitudes cada 15 min por IP y por correo. Requiere correo configurado (`BREVO_API_KEY` o SMTP); sin él solo queda una advertencia en el log.

## Control de ingreso diario por QR
- **`/ingreso`** (público, QR impreso desde *Panel → QR de portería*): la persona digita tipo de vehículo, la plaza que le asignó el celador, placa, nombre y tipo de persona. Queda `PENDIENTE`; la hora es la del servidor al enviar.
- **`/porteria`** (rol `porteria`): alerta de pendientes (nunca vencen), confirmar / rechazar con el nombre de quien confirma, «Liberar plaza» cuando el vehículo sale y registro directo (incluye vehículos oficiales con conductor y «con directivo»). Avisos de plaza ocupada, placa repetida y titular de la asignación mensual (solo informativo).
- **`/ingreso/ticket/<código>`**: la persona espera la confirmación y descarga su ticket en PNG o PDF.
- **`/ocupacion`** (rol `ocupacion`): libres/ocupadas por categoría y quién está en cada plaza (refresco cada 20 s); Excel semanal con una hoja por día en el formato de la planilla de vigilancia más hora de registro y quién confirmó, y hoja *BICICLETAS (SEMANA)*.
- No hay hora de salida. Lo que siga dentro a medianoche (hora Colombia) deja de contar como ocupado.
- Plazas: planta física fija de `layout.py` (dobles de carro = 2 lugares). Tabla `gate_entries` (se crea sola con `create_all`).
- `.github/workflows/keepalive.yml` hace ping a `/api/health` cada 10 min de 6 a. m. a 8 p. m.; requiere la variable de repositorio `API_URL`.

## Reglas clave
- Cada cupo guarda su coordenada inmutable `sheet_name` + `excel_row` (+ `slot_index` 1/2 en las 15 plazas dobles de carro).
- El portal solo devuelve y permite editar cupos de la macro-área del enlace en el periodo activo; N°, área, SORTEO y plazas fijas son de solo lectura y el servidor rechaza cualquier intento de cambiarlos.
- Periodo cerrado ⇒ portal en solo lectura (HTTP 423 al intentar guardar).
- **Subir lo diligenciado** (`POST /api/portal/<código>/submit`): cada área guarda sus plazas una a una (no es obligatorio llenarlas todas) y al final registra su envío en `area_submissions` (fecha, plazas con datos y vacías; los reenvíos actualizan). Cada envío notifica por correo a los administradores activos; cuando la última macro-área con cupos completa su primer envío, se envía un correo de cierre a administradores y coordinadores (`editor`). Máx. 5 envíos cada 10 min por área. El estado se ve en **Enlaces por área** (`GET /api/periods/<id>/submissions`).
- **Placas duplicadas** (Vista global): la tarjeta abre una ventana con todas las plazas en conflicto; administrador y coordinador las corrigen ahí mismo, consulta solo las ve.
- El portal rechaza (HTTP 409) una placa que ya figura en otra plaza del mismo periodo e indica dónde; la administración solo recibe advertencia. Las dependencias solo pueden editar las plazas existentes de su macro-área (no pueden crear cupos).
- "Copiar del mes anterior" clona el periodo; opcionalmente vacía funcionario y vehículo de los cupos de sorteo (conserva N°, área y la marca/etiqueta SORTEO).
- Exportación: solo se escriben las celdas cuyo valor cambió; el relleno verde `#92D050` solo se pone/quita si cambió el estado de sorteo. Todo lo demás queda igual que en la plantilla.
- Toda modificación queda en `audit_logs` (actor, plaza, campo, valor anterior → nuevo, fecha/hora, IP).
