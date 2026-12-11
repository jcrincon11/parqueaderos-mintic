# Control de ingreso diario por QR — Diseño

Fecha: 2026-12-11 · Estado: aprobado por el usuario (2026-12-11)

## 1. Intención y porqué

Hoy la Coordinación de Vigilancia entrega cada semana una planilla Excel hecha a mano
(una hoja por día, bloques VEHÍCULOS / MOTOCICLETAS / BICICLETAS con # de plaza, placa y
nombre, más un bloque de vehículos oficiales con conductor y «ingresa con directivo»).
Tiene errores de digitación, nombres repetidos y no registra horas.

La jefa del usuario y otras dos áreas necesitan:

1. **En tiempo real, cada día:** qué plazas están libres, cuáles ocupadas y quién las ocupa.
2. **Semanalmente:** el registro de quién ingresó, con qué vehículo y a qué plaza (lo usan, entre
   otras cosas, para el registro de los ciclistas). El sistema **solo entrega el registro**; el cálculo
   de bonos o beneficios no le corresponde.

## 2. Metas, no-metas y anti-metas

**Metas**
- QR público fijo en la portería → formulario donde la persona registra su ingreso.
- El **celador asigna la plaza** de palabra; la persona la digita en el formulario.
- El celador **confirma** el ingreso desde su celular. La hora registrada es la del servidor al enviar el formulario.
- La persona **descarga su ticket** (imagen PNG o PDF) en el celular.
- **No se registra hora de salida** (decisión del usuario: es mucho complique). Para que el tablero sepa
  qué plazas quedan libres, el celador toca **«Liberar plaza»** cuando el vehículo sale (un toque, sin hora
  en el reporte) y a medianoche todo lo que siga ocupado se libera solo.
- Tablero en vivo y reporte semanal en Excel para las áreas interesadas.
- Esas áreas **no ven nada** del sistema actual (periodos, asignación mensual, enlaces, usuarios, auditoría).

**No-metas**
- Calcular bonos, horas o beneficios de ciclistas.
- Control de acceso físico (talanqueras, cámaras, lectura de placas).
- Reemplazar la asignación mensual de cupos que ya existe.

**Anti-metas (fracaso aunque «funcione»)**
- Que un registro se pierda porque el celador no lo confirmó a tiempo → **los pendientes nunca vencen**.
- Que las horas las digite la persona (la certificación perdería valor) → las pone el servidor.
- Que las áreas nuevas, o la cuenta de portería, puedan entrar al panel actual.
- Que se publiquen datos personales reales en el repositorio público.

## 3. Restricciones

- Mismo stack y despliegue: FastAPI en Render (plan gratuito, arranque en frío), Supabase
  PostgreSQL vía pooler en modo transacción, React + Vite en Vercel. `git push origin main` despliega.
- Tablas nuevas se crean con `create_all`; **no** se agregan columnas a tablas existentes
  (requeriría migración manual). Los roles nuevos caben en `users.role` (String(20)) sin migración.
- Identidad visual MinTIC (skill `mintic-identidad-visual`, logo solo «TIC»), componentes de `brand.tsx`.
- Repositorio público: datos ficticios en pruebas; la planilla real queda en `.gitignore`.
- Zona horaria de negocio: `America/Bogota`. Se guarda en UTC y se presenta en hora Colombia.

## 4. Enfoques considerados

| Enfoque | Ventajas | Desventajas |
|---|---|---|
| **A. Módulo dentro del sistema actual** (elegido) | Reusa login, recuperación de clave, correo, marca, exportación Excel y catálogo de plazas; un solo despliegue | Hay que aislar bien los roles; arranque en frío de Render |
| B. Aplicación separada | Aislamiento total | Duplica usuarios, login, despliegues y mantenimiento; dos servicios que se duermen |
| C. Google/Microsoft Forms + hoja | Rapidísimo | Sin confirmación del celador, sin tablero en vivo, sin ticket: no cumple el objetivo |

**Elegido: A**, por el usuario, para aprovechar lo que ya funciona y mantener un solo sistema.

## 5. Decisiones tomadas con el usuario

- La plaza la asigna el celador y la persona la **digita**.
- El ticket se descarga de inmediato en el celular (imagen o PDF).
- El celador tiene celular con internet.
- **Sin límite de tiempo** para confirmar: el celador ve una **alerta** de ingresos pendientes.
- **Una sola cuenta de portería** (compartida); al confirmar, el celador escribe **quién confirma**.
- **Sin hora de salida:** solo se registra la hora del ticket (ingreso). Liberar plaza y reinicio a
  medianoche son decisión del diseñador para mantener el tablero en vivo (ver meta correspondiente).
- **Cruce con la asignación mensual solo informativo:** el registro diario es de ese momento; si el
  titular de la plaza no vino, el celador puede asignarla a otra persona. Se muestra «asignada hoy a X»
  como referencia, nunca bloquea.

## 6. Diseño

### 6.1 Roles y aislamiento

Se agregan dos roles a `security.ROLES` y dos permisos a `auth.PERMISSIONS`:

| Rol | Permisos | Ve |
|---|---|---|
| `porteria` | `gate` | Solo `/porteria` |
| `ocupacion` | `occupancy` | Solo `/ocupacion` |
| `admin` | todos los actuales + `gate` + `occupancy` | Todo |
| `editor`, `consulta` | sin cambios (opcional `occupancy`, ver §8) | Lo actual |

- `porteria` y `ocupacion` **no** reciben `read`, así que los endpoints actuales los rechazan con 403.
- El frontend redirige tras el login según el rol: `porteria` → `/porteria`, `ocupacion` → `/ocupacion`,
  resto → `/admin`. `AdminLayout` no deja entrar a esos dos roles.
- Los usuarios se crean desde la gestión de usuarios actual (admin), con los mismos flujos de
  invitación / contraseña temporal. La cuenta de portería usa un correo institucional genérico.

### 6.2 Modelo de datos (tablas nuevas)

**`gate_entries`** — un ingreso al parqueadero.

| Campo | Tipo | Notas |
|---|---|---|
| id | int PK | también es el **folio** del ticket |
| category | str | CARRO · MOTO · BICICLETA · PATINETA · OFICIAL |
| plaza | int | número digitado |
| placa | str null | obligatoria salvo bici/patineta |
| plate_norm | str null | normalizada (reusar `normalize.py`) |
| nombre | str | |
| documento | str null | cédula, opcional (ver §8) |
| dependencia | str null | |
| tipo_persona | str | FUNCIONARIO · CONTRATISTA · VISITANTE |
| conductor | str null | solo OFICIAL |
| con_directivo | str null | solo OFICIAL: CON · SIN · UNP · PARTICULAR |
| status | str | PENDIENTE · DENTRO · LIBERADO · RECHAZADO |
| created_at | datetime | registro en el formulario |
| entry_at | datetime | hora de ingreso = hora del servidor al enviar el formulario (no la de confirmación, que puede llegar tarde porque no vence) |
| entry_confirmed_at | datetime null | cuándo confirmó el celador |
| entry_confirmed_by | str null | nombre que escribe el celador |
| released_at | datetime null | interno (bitácora): cuándo se liberó la plaza; **no** sale en reportes |
| ticket_code | str | código corto aleatorio para ver/volver a descargar el ticket |
| work_date | date | fecha Colombia del registro |
| ip | str null | |

Índices: `(work_date, status)`, `(status)`, `plate_norm`.

**Catálogo de plazas (decisión del diseñador):** sale de la planta física fija de `layout.py`
(`expected_numbers` de VEHICULOS 1–55 y 68–79, MOTOS 1–54, BICICLETAS 1–38, PATINETAS 1–13),
**no** de un periodo, porque el periodo activo puede ser el borrador del mes siguiente.
Las plazas dobles de carros (`DOUBLE_CAR_SLOTS`) tienen **capacidad 2**: la persona digita solo el
número; dos ocupantes en una plaza doble no disparan el aviso de «ocupada», un tercero sí; en el
tablero cuentan como 2 lugares. No se crea tabla `gate_plazas`.
OFICIAL no tiene catálogo: el tablero lo muestra solo como lista «dentro ahora», sin totales.
VISITANTE usa el número de plaza que le asigne el celador, validado como cualquier otro.

### 6.3 Flujo

```
Persona escanea QR ──► /ingreso (público)
  digita: tipo de vehículo, plaza, placa, nombre, dependencia, tipo de persona
  ──► POST /api/gate/entries  → status PENDIENTE, ticket_code
  ──► pantalla «Espere la confirmación del celador» (consulta su estado cada pocos segundos)

Celador en /porteria
  ve lista PENDIENTES (alerta visible + contador)
  ──► Confirmar ingreso (pide/recuerda «quién confirma») → DENTRO, entry_confirmed_at = ahora
  ──► o Rechazar (dato errado) → RECHAZADO

Persona: su pantalla pasa a «Ingreso confirmado» ──► Descargar ticket (PNG / PDF)

Salida: celador busca por placa/nombre/plaza en «Dentro» ──► «Liberar plaza» → LIBERADO
Medianoche (hora Colombia): todo lo DENTRO de días anteriores se considera LIBERADO
  (se aplica al consultar: el tablero solo cuenta como ocupado lo DENTRO con work_date = hoy;
   no requiere tarea programada)
```

- Vehículos oficiales: el celador los registra directamente desde `/porteria` (formulario con
  conductor y «con directivo»), quedan DENTRO de una vez.
- El celador también puede registrar a alguien sin celular directamente desde `/porteria`.
- Nombre de quién confirma: se pide una vez y se recuerda en el dispositivo (`localStorage`),
  editable en un clic; se guarda en cada confirmación.

### 6.4 Validaciones

- La plaza debe existir en el catálogo físico para esa categoría (OFICIAL no se valida).
- Si la plaza ya está DENTRO con otra persona, el formulario la acepta pero el celador ve
  **«plaza ocupada por X»** antes de confirmar.
- Si la misma placa ya está DENTRO hoy, se avisa (posible plaza no liberada).
- Límite de envíos por IP en el endpoint público (anti-spam) y tamaño máximo de campos.
- Normalización de placas y nombres (mayúsculas, espacios) con lo que ya existe en `normalize.py`.

**Asignación mensual (solo informativa):** al confirmar, el celador ve «Plaza N: asignada hoy a X»
(según el periodo del mes calendario en curso y el día de la semana; si no hay periodo de ese mes,
no se muestra). En el tablero, cada plaza ocupada puede mostrar «asignada a X». Nunca bloquea.

### 6.5 Alertas al celador (sin vencimiento)

- **Pendientes de ingreso:** banda superior con contador, siempre visible en `/porteria`; la lista
  se refresca cada ~10 s; sonido/vibración opcional al llegar uno nuevo.
- Los pendientes de ingreso nunca vencen; los de días anteriores siguen en la lista, marcados con su fecha.

### 6.6 Ticket

Generado en el navegador de la persona (sin carga al servidor): logo TIC, folio, categoría, plaza,
placa, nombre, fecha y hora de registro, quién confirmó. Botones **Descargar imagen** y
**Descargar PDF**. El enlace `/ingreso/ticket/{ticket_code}` permite volver a verlo.

### 6.7 Tablero en vivo (`/ocupacion`)

- Resumen por categoría: total de plazas, ocupadas, libres.
- Mapa/cuadrícula de plazas por categoría (libre / ocupada), al tocar una ocupada: quién, placa,
  hora de ingreso.
- Lista de «Dentro ahora» con buscador.
- Refresco cada 15–30 s por consulta al API (sin WebSockets ni acceso directo a Supabase).

### 6.8 Reporte semanal

- Selector de semana (lunes a viernes; incluye sábado/domingo si hay registros).
- Descarga Excel: **una hoja por día** con los mismos bloques de la planilla actual (VEHÍCULOS,
  MOTOCICLETAS, BICICLETAS, vehículos oficiales con conductor/«con directivo») y columnas nuevas
  de **hora de registro y quién confirmó**; hoja final **BICICLETAS (semana)** con
  la lista de ciclistas y los días que ingresaron.
- Formato institucional MinTIC.

Formato de la planilla actual (leído del archivo real; ejemplo con datos ficticios). Cada hoja
diaria tiene, a la izquierda, columnas `# PARQUEADERO | PLACA | NOMBRE` con filas-título
`VEHICULOS`, luego `MOTOCICLETAS`, luego `BICICLETAS` (bicis sin placa); a la derecha, desde la
columna E, el bloque oficial `PLACA | CONDUCTOR | INGRESA CON DIRECTIVO`. A1 lleva la fecha.

```
A: # PARQUEADERO  B: PLACA   C: NOMBRE          E: PLACA   F: CONDUCTOR    G: INGRESA CON DIRECTIVO
VEHICULOS                                       ABC123     PEDRO PÉREZ     CON
2                 XYZ987     ANA GÓMEZ          DEF456     LUIS RUIZ       SIN
MOTOCICLETAS
1                 ABC12D     JUAN DÍAZ
BICICLETAS
1                            MARÍA LÓPEZ
```
Se agregan las columnas `HORA REGISTRO | CONFIRMÓ` (también en el bloque oficial). Una entrada va en la hoja del día de `entry_at` (hora Colombia).

### 6.9 Endpoints (prefijo `/api/gate`)

| Método | Ruta | Acceso |
|---|---|---|
| GET | `/catalog` | público: categorías y números de plaza válidos |
| POST | `/entries` | público, limitado por IP |
| GET | `/entries/by-ticket/{code}` | público: estado y datos del propio ticket |
| GET | `/porteria/pending` · `/porteria/inside` | `gate` |
| POST | `/porteria/entries` | `gate` (registro directo / oficiales) |
| POST | `/porteria/entries/{id}/confirm` · `/reject` · `/release` | `gate` |
| GET | `/occupancy/live` | `occupancy` |
| GET | `/occupancy/week?start=YYYY-MM-DD` · `/occupancy/week/export` | `occupancy` |

Cada acción de portería queda en `audit_logs` (actor = correo de la cuenta + nombre de quien confirma).

### 6.10 Arranque en frío

Un ping programado gratuito (GitHub Actions cron o similar) a `/api/health` cada ~10 min de
6:00 a. m. a 8:00 p. m. hora Colombia, para que la portería no espere ~50 s por la mañana.

## 7. Pruebas

- Backend (pytest, datos ficticios): flujo completo pendiente → dentro → liberado; rechazo; liberar plaza; reinicio a medianoche; roles
  `porteria`/`ocupacion` reciben 403 en endpoints actuales y viceversa; validación de plaza;
  aviso de plaza ocupada; límite por IP; reporte semanal con hojas por día.
- Frontend: `npx tsc -p tsconfig.app.json --noEmit` + `npx vite build`.

## 8. Lo que queda al constructor / por confirmar

- Si `editor`/`consulta` también ven `/ocupacion` (propuesta: sí, solo admin por defecto + rol `ocupacion`).
- Si se pide cédula (propuesta: opcional, no se muestra en el tablero).
- Diseño visual exacto de las tres pantallas, dentro de la identidad MinTIC.
