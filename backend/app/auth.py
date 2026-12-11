"""Dependencias de autenticación y control de acceso por rol (RBAC).

Matriz de permisos:
  read    → admin, editor, consulta   (ver periodos, cupos, reportes, exportar Excel)
  write   → admin, editor             (editar cupos, crear/abrir/cerrar periodos, enlaces)
  audit   → admin, editor             (bitácora de cambios)
  links   → admin, editor             (ver/regenerar códigos de los enlaces por área)
  critical→ admin                     (eliminar periodos, gestión de usuarios y roles)
  gate    → admin, porteria           (control de ingreso: confirmar, rechazar, liberar plazas)
  occupancy→ admin, editor, ocupacion (tablero de ocupación en vivo y reporte semanal)
Los roles porteria y ocupacion no tienen `read`: no ven nada del panel de asignación mensual.
"""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import SEED_USERS
from .db import get_db
from .models import User
from .security import ROLES, decode_session_token, hash_password, normalize_email, password_problems

PERMISSIONS = {
    "read": {"admin", "editor", "consulta"},
    "write": {"admin", "editor"},
    "audit": {"admin", "editor"},
    "links": {"admin", "editor"},
    "critical": {"admin"},
    "gate": {"admin", "porteria"},
    "occupancy": {"admin", "editor", "ocupacion"},
}


def role_permissions(role: str) -> list[str]:
    return sorted(p for p, roles in PERMISSIONS.items() if role in roles)


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Inicie sesión para continuar")
    claims = decode_session_token(token)
    if not claims:
        raise HTTPException(401, "Sesión vencida o inválida. Inicie sesión de nuevo.")
    user = db.get(User, int(claims["sub"]))
    if not user or not user.is_active or user.password_hash is None or claims.get("tv") != user.token_version:
        raise HTTPException(401, "Sesión no válida. Inicie sesión de nuevo.")
    return user


def require(permission: str):
    allowed = PERMISSIONS[permission]

    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(403, "Su rol no tiene permiso para esta acción")
        return user
    return dep


def actor_of(user: User) -> str:
    return user.email


# --- Bloqueo por intentos fallidos (en memoria, por correo) -------------------
_FAILS: dict[str, tuple[int, datetime]] = {}
MAX_FAILS, LOCK_MIN = 5, 10


def check_locked(email: str):
    n, until = _FAILS.get(email, (0, datetime.min.replace(tzinfo=timezone.utc)))
    if n >= MAX_FAILS and until > datetime.now(timezone.utc):
        raise HTTPException(429, f"Demasiados intentos fallidos. Intente de nuevo en {LOCK_MIN} minutos.")


def register_fail(email: str):
    n, _ = _FAILS.get(email, (0, None))
    _FAILS[email] = (n + 1, datetime.now(timezone.utc) + timedelta(minutes=LOCK_MIN))


def clear_fails(email: str):
    _FAILS.pop(email, None)


# --- Límite de solicitudes (ventana deslizante, en memoria) ---------------------
class RateLimiter:
    def __init__(self, max_hits: int, window_s: int):
        self.max_hits, self.window = max_hits, timedelta(seconds=window_s)
        self._hits: dict[str, list[datetime]] = {}

    def hit(self, key: str) -> bool:
        """Registra un intento; False si la clave ya superó el límite."""
        now = datetime.now(timezone.utc)
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        if len(hits) >= self.max_hits:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True

    def reset(self):
        self._hits.clear()


def client_ip(request) -> str:
    """IP del cliente detrás del proxy de Render: la última entrada de X-Forwarded-For es la
    que agrega el proxy (las anteriores las puede falsear el cliente)."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff.strip():
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else "desconocida"


# --- Usuarios iniciales ---------------------------------------------------------
def seed_users(db: Session, log=None):
    """Crea los usuarios iniciales si no existen y su contraseña viene por entorno."""
    for email, password, role, name in SEED_USERS:
        email = normalize_email(email or "")
        if not email or role not in ROLES:
            continue
        if db.scalar(select(User).where(User.email == email)):
            continue
        if not password:
            if log:
                log.info("Usuario inicial %s no creado: falta su contraseña en el entorno", email)
            continue
        if password_problems(password) and log:
            log.warning("La contraseña inicial de %s no cumple la política; cámbiela al ingresar", email)
        db.add(User(email=email, name=name or None, role=role, password_hash=hash_password(password)))
    db.commit()
