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
ADMIN_TOKEN=mi-clave python -m uvicorn app.main:app --reload --port 8000

# Frontend (http://localhost:5173, /api se redirige al backend)
cd frontend
npm install
npm run dev
```
Entre a `http://localhost:5173/admin` con la clave `ADMIN_TOKEN` (por defecto `admin-dev`), cree el periodo importando la plantilla y copie los enlaces en **Enlaces por área**.

Verificar plantilla y pruebas:
```bash
python scripts/verify_excel.py
cd backend && python -m pytest -q
```

## Variables de entorno (backend)
| Variable | Por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | `sqlite:///backend/parqueaderos.db` | PostgreSQL/Supabase: `postgresql+psycopg://user:pass@host:5432/db` (instalar `psycopg[binary]`) |
| `ADMIN_TOKEN` | `admin-dev` | clave del módulo `/admin` (cámbiela en producción) |
| `TEMPLATE_PATH` | `../plantilla_base.xlsx` | plantilla para importar/exportar |
| `CORS_ORIGINS` | `http://localhost:5173` | orígenes permitidos, separados por coma |

## Reglas clave
- Cada cupo guarda su coordenada inmutable `sheet_name` + `excel_row` (+ `slot_index` 1/2 en las 15 plazas dobles de carro).
- El portal solo devuelve y permite editar cupos de la macro-área del enlace en el periodo activo; N°, área, SORTEO y plazas fijas son de solo lectura y el servidor rechaza cualquier intento de cambiarlos.
- Periodo cerrado ⇒ portal en solo lectura (HTTP 423 al intentar guardar).
- Exportación: solo se escriben las celdas cuyo valor cambió; el relleno verde `#92D050` solo se pone/quita si cambió el estado de sorteo. Todo lo demás queda igual que en la plantilla.
- Toda modificación queda en `audit_logs` (actor, plaza, campo, valor anterior → nuevo, fecha/hora, IP).
