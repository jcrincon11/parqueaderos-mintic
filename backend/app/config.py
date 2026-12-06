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
# ADMIN_TOKEN ya no da acceso al panel (ahora hay usuarios con rol); se conserva como
# respaldo para firmar los JWT si JWT_SECRET no está definido.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "admin-dev")
JWT_SECRET = os.getenv("JWT_SECRET", "").strip() or ADMIN_TOKEN
if JWT_SECRET in ("admin-dev", ""):
    log.warning("JWT_SECRET no definido: se usa una clave de desarrollo. Defínalo en producción.")
JWT_HOURS = float(os.getenv("JWT_HOURS", "10"))
# Enlaces de activación / restablecimiento: no se muestra vencimiento al usuario; se invalidan al
# usarse o al generar uno nuevo. Vigencia técnica amplia como respaldo de seguridad.
LINK_VALID_DAYS = float(os.getenv("LINK_VALID_DAYS", "30"))

# URL pública del frontend (para los enlaces de activación de los correos)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").strip().rstrip("/")

# --- Correo ------------------------------------------------------------------
# Prioridad: API HTTPS de Brevo (puerto 443; Render gratuito bloquea 25/465/587).
# Sin BREVO_API_KEY se usa SMTP. SMTP_FROM es el remitente en ambos casos (en Brevo debe
# ser un remitente verificado).
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "").strip() or SMTP_USER
# "starttls" (587), "ssl" (465) o "none"
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "").strip().lower() or ("ssl" if SMTP_PORT == 465 else "starttls")

# --- Usuarios iniciales -----------------------------------------------------
# Las contraseñas NUNCA se versionan: se toman de variables de entorno (Render) y solo se
# usan para crear el usuario si aún no existe. Después puede borrar las variables.
SEED_USERS = [
    (os.getenv("SEED_ADMIN_EMAIL", "jcrincon@mintic.gov.co"), os.getenv("SEED_ADMIN_PASSWORD", ""), "admin",
     os.getenv("SEED_ADMIN_NAME", "Administrador")),
    (os.getenv("SEED_EDITOR_EMAIL", "kbolivar@mintic.gov.co"), os.getenv("SEED_EDITOR_PASSWORD", ""), "editor",
     os.getenv("SEED_EDITOR_NAME", "")),
]
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
# Previews de Vercel (https://<proyecto>-<hash>-<equipo>.vercel.app), opcional
CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX") or None
