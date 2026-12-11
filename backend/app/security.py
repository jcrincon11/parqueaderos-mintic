"""Contraseñas (bcrypt), política de claves, JWT de sesión y tokens de invitación."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import JWT_HOURS, JWT_SECRET

ROLES = ("admin", "editor", "consulta", "porteria", "ocupacion")
ROLE_LABELS = {"admin": "Administrador", "editor": "Editor / Coordinador", "consulta": "Consulta (solo lectura)",
               "porteria": "Portería (celador)", "ocupacion": "Ocupación (solo tablero)"}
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


_TEMP_SPECIALS = "#@*$!"


def generate_temp_password(name: str | None, email: str) -> str:
    """Contraseña temporal fácil de dictar que cumple la política: «Kbolivar#4821».

    Base: primera palabra del nombre (o el usuario del correo), sin tildes, capitalizada;
    sufijo aleatorio criptográfico (carácter especial + 4 dígitos).
    """
    import unicodedata
    raw = (name or "").split()[0] if (name or "").strip() else email.split("@")[0]
    base = "".join(c for c in unicodedata.normalize("NFD", raw) if c.isascii() and c.isalpha())[:12]
    base = base.capitalize() if len(base) >= 3 else "Usuario"
    while True:
        pwd = f"{base}{secrets.choice(_TEMP_SPECIALS)}{secrets.randbelow(10000):04d}"
        if not password_problems(pwd):
            return pwd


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
