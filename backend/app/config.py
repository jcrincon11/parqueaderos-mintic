import logging
import os
from pathlib import Path

log = logging.getLogger("parqueaderos")

BACKEND_DIR = Path(__file__).resolve().parents[1]   # .../backend
PROJECT_DIR = BACKEND_DIR.parent                     # raíz del repositorio

# --- Base de datos ----------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", "").strip() or f"sqlite:///{(BACKEND_DIR / 'parqueaderos.db').as_posix()}"
# Supabase/Render entregan "postgres://" o "postgresql://": se fuerza el driver psycopg (v3).
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]
        break
IS_SQLITE = DATABASE_URL.startswith("sqlite")


# --- Plantilla Excel --------------------------------------------------------
def _resolve_template() -> Path:
    """Ubica plantilla_base.xlsx igual en local y en Render.

    Orden: TEMPLATE_PATH (absoluta, o relativa a la raíz del repo) → raíz del repo → backend/.
    Funciona sin importar el directorio de trabajo desde el que se lance uvicorn.
    """
    candidates: list[Path] = []
    env = os.getenv("TEMPLATE_PATH", "").strip()
    if env:
        p = Path(env)
        candidates.append(p if p.is_absolute() else PROJECT_DIR / p)
    candidates += [PROJECT_DIR / "plantilla_base.xlsx", BACKEND_DIR / "plantilla_base.xlsx"]
    for c in candidates:
        if c.is_file():
            return c.resolve()
    log.warning("No se encontró plantilla_base.xlsx. Buscado en: %s", ", ".join(map(str, candidates)))
    return candidates[0]


TEMPLATE_PATH = _resolve_template()

# --- Seguridad / CORS -------------------------------------------------------
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "admin-dev")
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
# Previews de Vercel (https://<proyecto>-<hash>-<equipo>.vercel.app), opcional
CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX") or None
