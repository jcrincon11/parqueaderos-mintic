"""Inicio de sesión, perfil, activación de cuenta y cambio de contraseña."""
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import mailer
from .. import services as svc
from ..auth import RateLimiter, check_locked, clear_fails, client_ip, current_user, register_fail, role_permissions
from ..config import FRONTEND_URL, LINK_VALID_DAYS
from ..db import get_db
from ..models import User
from ..schemas import ActivateIn, ChangePasswordIn, ForgotIn, InviteInfo, LoginIn, LoginOut, MeOut, MeUpdate
from ..security import (
    ROLE_LABELS, burn_time, create_session_token, hash_invite_token, hash_password, new_invite_token,
    normalize_email, password_problems, verify_password,
)

log = logging.getLogger("parqueaderos.auth")
FORGOT_MESSAGE = ("Si el correo está registrado en el sistema, recibirás en unos minutos un enlace para restablecer "
                  "tu contraseña. Revisa también tu carpeta de correo no deseado.")
# Máximo 3 solicitudes cada 15 minutos, por IP y por correo
forgot_by_ip = RateLimiter(3, 15 * 60)
forgot_by_email = RateLimiter(3, 15 * 60)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def me_out(u: User) -> MeOut:
    return MeOut(id=u.id, email=u.email, name=u.name, role=u.role, permissions=role_permissions(u.role),
                 must_change_password=bool(u.must_change_password))


def _check_policy(password: str):
    problems = password_problems(password)
    if problems:
        raise HTTPException(422, "La contraseña no cumple la política: " + ", ".join(problems))


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    email = normalize_email(body.email)
    check_locked(email)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        burn_time(body.password)
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        register_fail(email)
        raise HTTPException(401, "Correo o contraseña incorrectos")
    clear_fails(email)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token, exp = create_session_token(user.id, user.role, user.token_version)
    return LoginOut(access_token=token, expires_at=exp, user=me_out(user))


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(current_user)):
    return me_out(user)


@router.patch("/me", response_model=MeOut)
def update_me(body: MeUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cada usuario puede actualizar su propio nombre (el rol y el estado solo los cambia un administrador)."""
    if "name" in body.model_fields_set:
        name = (body.name or "").strip() or None
        if name != user.name:
            svc.audit(db, user.email, "update_user", field=f"{user.email}:name", old=user.name, new=name)
            user.name = name
            db.commit()
    return me_out(user)


def _user_by_invite(token: str, db: Session) -> User:
    user = db.scalar(select(User).where(User.invite_token_hash == hash_invite_token(token)))
    exp = user.invite_expires_at if user else None
    if exp is not None and exp.tzinfo is None:  # SQLite devuelve fechas sin zona
        exp = exp.replace(tzinfo=timezone.utc)
    if not user or not user.is_active or not exp or exp < datetime.now(timezone.utc):
        raise HTTPException(404, "Este enlace ya fue utilizado o fue reemplazado por uno más reciente. Solicite uno nuevo.")
    return user


@router.get("/invite/{token}", response_model=InviteInfo)
def invite_info(token: str, db: Session = Depends(get_db)):
    u = _user_by_invite(token, db)
    return InviteInfo(email=u.email, name=u.name, role=u.role, reset=u.password_hash is not None)


@router.post("/activate", response_model=LoginOut)
def activate(body: ActivateIn, db: Session = Depends(get_db)):
    user = _user_by_invite(body.token, db)
    _check_policy(body.password)
    was_reset = user.password_hash is not None
    user.password_hash = hash_password(body.password)
    user.must_change_password = False
    user.invite_token_hash = None
    user.invite_expires_at = None
    user.token_version += 1
    user.last_login_at = datetime.now(timezone.utc)
    svc.audit(db, user.email, "reset_password" if was_reset else "activate_user", field=user.email)
    db.commit()
    clear_fails(user.email)
    token, exp = create_session_token(user.id, user.role, user.token_version)
    return LoginOut(access_token=token, expires_at=exp, user=me_out(user))


@router.post("/change-password", response_model=LoginOut)
def change_password(body: ChangePasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "La contraseña actual no es correcta")
    _check_policy(body.new_password)
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(400, "La nueva contraseña debe ser diferente de la actual")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.invite_token_hash = None       # anula enlaces de restablecimiento pendientes
    user.invite_expires_at = None
    user.token_version += 1  # cierra las demás sesiones
    svc.audit(db, user.email, "change_password", field=user.email)
    db.commit()
    token, exp = create_session_token(user.id, user.role, user.token_version)
    return LoginOut(access_token=token, expires_at=exp, user=me_out(user))


@router.post("/forgot-password")
def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Recuperación autónoma de contraseña.

    Responde siempre lo mismo (exista o no el correo) para no revelar qué cuentas existen;
    el correo se envía en segundo plano para que el tiempo de respuesta tampoco lo delate.
    """
    email = normalize_email(body.email)
    ip_ok = forgot_by_ip.hit(client_ip(request))
    email_ok = forgot_by_email.hit(email)
    if not (ip_ok and email_ok):
        raise HTTPException(429, "Demasiadas solicitudes. Espere 15 minutos e intente de nuevo.")

    user = db.scalar(select(User).where(User.email == email))
    if user and user.is_active:
        if not mailer.smtp_configured():
            log.warning("Recuperación de contraseña solicitada pero no hay correo configurado (BREVO_API_KEY o SMTP_HOST)")
        else:
            token, token_hash = new_invite_token()
            user.invite_token_hash = token_hash
            user.invite_expires_at = datetime.now(timezone.utc) + timedelta(days=LINK_VALID_DAYS)
            svc.audit(db, user.email, "forgot_password", field=user.email)
            db.commit()
            background.add_task(mailer.send_invite, user.email, user.name, ROLE_LABELS.get(user.role, user.role),
                                f"{FRONTEND_URL}/activar/{token}", True)
    return {"message": FORGOT_MESSAGE}
