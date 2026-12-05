"""Inicio de sesión, perfil, activación de cuenta y cambio de contraseña."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import services as svc
from ..auth import check_locked, clear_fails, current_user, register_fail, role_permissions
from ..db import get_db
from ..models import User
from ..schemas import ActivateIn, ChangePasswordIn, InviteInfo, LoginIn, LoginOut, MeOut
from ..security import (
    burn_time, create_session_token, hash_invite_token, hash_password, normalize_email, password_problems,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def me_out(u: User) -> MeOut:
    return MeOut(id=u.id, email=u.email, name=u.name, role=u.role, permissions=role_permissions(u.role))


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


def _user_by_invite(token: str, db: Session) -> User:
    user = db.scalar(select(User).where(User.invite_token_hash == hash_invite_token(token)))
    exp = user.invite_expires_at if user else None
    if exp is not None and exp.tzinfo is None:  # SQLite devuelve fechas sin zona
        exp = exp.replace(tzinfo=timezone.utc)
    if not user or not user.is_active or not exp or exp < datetime.now(timezone.utc):
        raise HTTPException(404, "El enlace de activación no es válido o ya venció. Solicite uno nuevo al administrador.")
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
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # cierra las demás sesiones
    svc.audit(db, user.email, "change_password", field=user.email)
    db.commit()
    token, exp = create_session_token(user.id, user.role, user.token_version)
    return LoginOut(access_token=token, expires_at=exp, user=me_out(user))
