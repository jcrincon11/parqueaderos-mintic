"""Gestión de usuarios y roles (solo administradores)."""
import os
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services as svc
from ..auth import require
from ..config import FRONTEND_URL, INVITE_HOURS
from ..db import get_db
from ..mailer import send_invite, send_welcome, smtp_configured
from ..models import User
from ..schemas import InviteResult, ReissueIn, UserCreate, UserOut, UserPatch
from ..security import ROLE_LABELS, generate_temp_password, hash_password, new_invite_token, normalize_email

router = APIRouter(prefix="/api/users", tags=["users"])
admin_only = require("critical")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Dominios permitidos para invitar (coma). Vacío = cualquier dominio.
LOGIN_URL = f"{FRONTEND_URL}/admin"
ALLOWED_DOMAINS = [d.strip().lower() for d in os.getenv("ALLOWED_EMAIL_DOMAINS", "mintic.gov.co").split(",") if d.strip()]


def user_out(u: User) -> UserOut:
    out = UserOut.model_validate(u)
    out.activated = u.password_hash is not None
    out.invite_pending = u.invite_token_hash is not None
    return out


def _get(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    return u


def _active_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(
        User.role == "admin", User.is_active.is_(True), User.password_hash.is_not(None))) or 0


def _issue_invite(db: Session, u: User, actor: User) -> InviteResult:
    token, token_hash = new_invite_token()
    u.invite_token_hash = token_hash
    u.invite_expires_at = datetime.now(timezone.utc) + timedelta(hours=INVITE_HOURS)
    reset = u.password_hash is not None
    svc.audit(db, actor.email, "reset_link" if reset else "invite_user", field=u.email, new=u.role)
    db.commit()
    link = f"{FRONTEND_URL}/activar/{token}"
    sent = send_invite(u.email, u.name, ROLE_LABELS.get(u.role, u.role), link, reset, int(INVITE_HOURS))
    return InviteResult(user=user_out(u), activation_link=link, login_url=LOGIN_URL, email_sent=sent,
                        smtp_configured=smtp_configured(), expires_at=u.invite_expires_at)


def _issue_temp_password(db: Session, u: User, actor: User) -> InviteResult:
    """Asigna una contraseña temporal: la persona puede ingresar de inmediato y se le recomienda cambiarla.

    La contraseña solo viaja en esta respuesta y en el correo; en la base de datos queda su hash bcrypt.
    """
    regenerated = u.password_hash is not None
    temp = generate_temp_password(u.name, u.email)
    u.password_hash = hash_password(temp)
    u.must_change_password = True
    u.invite_token_hash = None          # anula enlaces pendientes
    u.invite_expires_at = None
    u.token_version += 1                # cierra sesiones abiertas con la clave anterior
    svc.audit(db, actor.email, "temp_password" if regenerated else "create_user", field=u.email, new=u.role)
    db.commit()
    sent = send_welcome(u.email, u.name, ROLE_LABELS.get(u.role, u.role), temp, LOGIN_URL, regenerated)
    return InviteResult(user=user_out(u), temp_password=temp, login_url=LOGIN_URL, email_sent=sent,
                        smtp_configured=smtp_configured())


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.created_at))]


@router.post("", response_model=InviteResult, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    email = normalize_email(body.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(422, "Correo electrónico no válido")
    if ALLOWED_DOMAINS and email.rsplit("@", 1)[1] not in ALLOWED_DOMAINS:
        raise HTTPException(422, f"Solo se permiten correos institucionales (@{', @'.join(ALLOWED_DOMAINS)})")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Ya existe un usuario con ese correo")
    u = User(email=email, name=(body.name or "").strip() or None, role=body.role)
    db.add(u)
    db.flush()
    return _issue_temp_password(db, u, actor)


@router.patch("/{user_id}", response_model=UserOut)
def patch_user(user_id: int, body: UserPatch, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    u = _get(db, user_id)
    changes = body.model_dump(exclude_unset=True)
    losing_admin = (u.role == "admin" and (changes.get("role", "admin") != "admin" or changes.get("is_active") is False))
    if losing_admin and u.id == actor.id:
        raise HTTPException(400, "No puede quitarse a sí mismo el rol de administrador ni desactivarse")
    if losing_admin and u.password_hash is not None and _active_admins(db) <= 1:
        raise HTTPException(400, "Debe quedar al menos un administrador activo")
    for field, value in changes.items():
        if field == "name":
            value = (value or "").strip() or None
        old = getattr(u, field)
        if old != value:
            setattr(u, field, value)
            svc.audit(db, actor.email, "update_user", field=f"{u.email}:{field}", old=old, new=value)
            if field in ("role", "is_active"):
                u.token_version += 1  # fuerza a reingresar con los nuevos permisos
    db.commit()
    return user_out(u)


@router.post("/{user_id}/invite", response_model=InviteResult)
def reissue_invite(user_id: int, body: ReissueIn | None = None, db: Session = Depends(get_db),
                   actor: User = Depends(admin_only)):
    """Restablece el acceso: enlace de un solo uso (mode=link) o nueva contraseña temporal (mode=temp)."""
    u = _get(db, user_id)
    if not u.is_active:
        raise HTTPException(400, "Active el usuario antes de restablecer su acceso")
    if body and body.mode == "temp":
        if u.id == actor.id:
            raise HTTPException(400, "Para su propia cuenta use «Cambiar contraseña» en Mi cuenta")
        return _issue_temp_password(db, u, actor)
    return _issue_invite(db, u, actor)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    u = _get(db, user_id)
    if u.id == actor.id:
        raise HTTPException(400, "No puede eliminar su propio usuario")
    if u.role == "admin" and u.is_active and u.password_hash is not None and _active_admins(db) <= 1:
        raise HTTPException(400, "Debe quedar al menos un administrador activo")
    svc.audit(db, actor.email, "delete_user", field=u.email, old=u.role)
    db.delete(u)
    db.commit()
