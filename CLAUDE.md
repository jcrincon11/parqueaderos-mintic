# parqueaderos-mintic

- Antes de crear o modificar UI (`frontend/`), plantillas de correo o documentos oficiales, invoca la skill `mintic-identidad-visual` y cumple sus reglas (Ley 2345 de 2023: el logotipo solo dice `TIC`).
- Componentes de marca: `frontend/src/components/brand.tsx`. Tokens de color: `frontend/src/index.css`.
- Verificación: `python scripts/verify_excel.py`, `cd backend && python -m pytest -q`, `cd frontend && npm run build`.
