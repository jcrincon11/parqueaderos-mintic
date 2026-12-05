"""Contraseñas (bcrypt), política de claves, JWT de sesión y tokens de invitación."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import JWT_HOURS, JWT_SECRET

ROLES = ("admin", "editor", "consulta")
ROLE_LABELS = {"admin": "Administrador", "editor": "Editor / Coordinador", "consulta": "Consulta (solo lectura)"}
JWT_ALG = "HS256"

# --- Política de contraseñas -------------------------------------------------
PASSWORD_RULES = (
    (lambda p: len(p) >= 8, "mínimo 8 caracteres"),
    (lambda p: re.search(r"[A-ZÁÉÍÓÚÑ]", p) is not None, "al menos 1 letra mayúscula"),
    (lambda p: re.search(r"[0-9]", p) is not None, "al menos 1 número"),
    (lambda p: re.search(r"[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ\s]", p) is not None, "al menos 1 carácter especial (@ * # $ ! …)"),
)


def password_problems(password: str) -> list[str]:
    problems = [msg for ok, msg in PASSWORD_RULES if not ok(password)]
    if len(password.encode()) > 72:  # límite de bcrypt
        problems.append("máximo 72 bytes")
    return problems


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


# Hash de referencia para igualar tiempos cuando el usuario no existe
_DUMMY_HASH = hash_password("Dummy#Password1")


def burn_time(password: str):
    verify_password(password, _DUMMY_HASH)


# --- JWT ---------------------------------------------------------------------
def create_session_token(user_id: int, role: str, token_version: int) -> tuple[str, datetime]:
    exp = datetime.now(timezone.utc) + timedelta(hours=JWT_HOURS)
    token = jwt.encode({"sub": str(user_id), "role": role, "tv": token_version, "exp": exp}, JWT_SECRET,
                       algorithm=JWT_ALG)
    return token, exp


def decode_session_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None


# --- Tokens de invitación ------------------------------------------------------
def new_invite_token() -> tuple[str, str]:
    """(token en claro para el enlace, sha256 que se guarda en BD)."""
    token = secrets.token_urlsafe(32)
    return token, hash_invite_token(token)


def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()
