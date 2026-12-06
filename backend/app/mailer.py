"""Envío de correos (invitación, restablecimiento y bienvenida con contraseña temporal) por SMTP.

Si SMTP no está configurado no se envía nada: el panel muestra el enlace o la contraseña para copiarlos.
"""
import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from .config import FRONTEND_URL, SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_SECURITY, SMTP_USER

log = logging.getLogger("parqueaderos.mail")

APP_NAME = "Gestión de Parqueaderos"
DEPENDENCIA = "Subdirección Administrativa"
MINISTERIO = "Ministerio de Tecnologías de la Información y las Comunicaciones"
POLICY = "La contraseña debe tener mínimo 8 caracteres, una mayúscula, un número y un carácter especial."
FONT = "'Nunito Sans', Verdana, Arial, sans-serif"
_P = 'style="margin:0 0 14px;"'
_NOTE = 'style="margin:0 0 6px;color:#585756;font-size:13px;"'


def smtp_configured() -> bool:
    return bool(SMTP_HOST and SMTP_FROM)


def _vigencia(hours: int) -> str:
    return "1 hora" if hours == 1 else f"{hours} horas"


def _page(name: str | None, body: str, cta: str, link: str, note: str) -> str:
    """Plantilla institucional de 600 px (GOV.CO, cabecera TIC, pie del Ministerio)."""
    e = html.escape
    saludo = f"Hola, {e(name)}:" if name else "Hola:"
    logo = f"{FRONTEND_URL}/logo-tic-blanco.png"
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<link href="https://fonts.googleapis.com/css2?family=Nunito+Sans:wght@400;600;700&display=swap" rel="stylesheet">
</head>
<body style="margin:0;padding:0;background:#f1f3f6;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f3f6;padding:24px 0;">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px;max-width:600px;background:#ffffff;font-family:{FONT};">
  <tr><td style="background:#002552;padding:8px 24px;border-bottom:1px solid #003189;">
    <a href="https://www.gov.co" style="color:#ffffff;font-weight:800;font-size:13px;text-decoration:none;font-family:{FONT};">GOV.CO</a>
  </td></tr>
  <tr><td style="background:#002552;padding:14px 24px;border-bottom:4px solid #E8A045;">
    <table role="presentation" cellpadding="0" cellspacing="0"><tr>
      <td style="padding-right:16px;"><img src="{logo}" alt="TIC" width="33" height="60" style="display:block;border:0;"></td>
      <td style="width:1px;background:#ffffff;" width="1"></td>
      <td style="padding-left:16px;color:#ffffff;font-family:{FONT};">
        <div style="font-size:18px;font-weight:700;">{APP_NAME}</div>
        <div style="font-size:13px;font-weight:600;opacity:.85;">{DEPENDENCIA}</div>
      </td>
    </tr></table>
  </td></tr>
  <tr><td style="padding:32px 32px 8px;color:#333333;font-size:15px;line-height:1.55;font-family:{FONT};">
    <p {_P}>{saludo}</p>
    {body}
    <table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:#002552;border-radius:8px;">
      <a href="{e(link)}" style="display:inline-block;padding:12px 26px;color:#ffffff;font-weight:700;font-size:15px;text-decoration:none;font-family:{FONT};">{cta}</a>
    </td></tr></table>
    <p style="margin:22px 0 6px;color:#585756;font-size:13px;">Si el botón no funciona, copie este enlace en su navegador:</p>
    <p style="margin:0 0 18px;font-size:12px;word-break:break-all;"><a href="{e(link)}" style="color:#002552;">{e(link)}</a></p>
    {note}
    <p style="margin:0 0 24px;color:#585756;font-size:13px;">Si usted no esperaba este correo, ignórelo.</p>
  </td></tr>
  <tr><td style="background:#002552;padding:20px 24px;color:#ffffff;font-size:12px;line-height:1.6;font-family:{FONT};">
    <div style="font-weight:700;font-size:13px;">{MINISTERIO}</div>
    <div>Edificio Murillo Toro, Cra. 8a entre calles 12A y 12B, Bogotá D.C., Colombia - Código Postal 111711</div>
    <div>Conmutador: +57 (601) 344 34 60 · Línea Gratuita: 01-800-0914014 · Correo: minticresponde@mintic.gov.co</div>
    <div>Horario de Atención: Lunes a viernes de 8:30 a.m. - 4:30 p.m. Jornada Continua</div>
  </td></tr>
  <tr><td style="background:#001a3b;padding:8px 24px;"><a href="https://www.gov.co" style="color:#ffffff;font-weight:800;font-size:12px;text-decoration:none;font-family:{FONT};">GOV.CO</a></td></tr>
</table>
</td></tr></table>
</body></html>"""


# --- Invitación / restablecimiento por enlace -----------------------------------
def _html(name: str | None, role_label: str, link: str, reset: bool, hours: int) -> str:
    e = html.escape
    if reset:
        intro = "Se solicitó restablecer su contraseña de acceso al aplicativo"
        cta = "Crear nueva contraseña"
    else:
        intro = f"Ha sido invitado(a), con el rol <b>{e(role_label)}</b>, al aplicativo"
        cta = "Activar mi cuenta"
    body = (f"<p {_P}>{intro} <b>{APP_NAME}</b> de la {DEPENDENCIA}.</p>\n"
            f'    <p style="margin:0 0 22px;">Para continuar, cree su contraseña con el siguiente botón. '
            f"El enlace es personal y vence en {_vigencia(hours)}.</p>")
    return _page(name, body, cta, link, f"<p {_NOTE}>{POLICY}</p>")


def _text(name: str | None, role_label: str, link: str, reset: bool, hours: int) -> str:
    saludo = f"Hola, {name}:" if name else "Hola:"
    what = ("Se solicitó restablecer su contraseña" if reset
            else f"Ha sido invitado(a) con el rol {role_label}")
    return (f"{saludo}\n\n{what} en el aplicativo {APP_NAME} de la {DEPENDENCIA}.\n\n"
            f"Cree su contraseña en este enlace (vence en {_vigencia(hours)}):\n{link}\n\n"
            f"{POLICY}\nSi no esperaba este correo, ignórelo.\n\n{MINISTERIO}\n")


# --- Bienvenida con contraseña temporal ----------------------------------------
def _welcome_html(name: str | None, role_label: str, email: str, temp_password: str, login_url: str,
                  regenerated: bool) -> str:
    e = html.escape
    intro = ("Se generó una nueva contraseña temporal para su acceso al aplicativo" if regenerated
             else f"Se creó su cuenta, con el rol <b>{e(role_label)}</b>, en el aplicativo")
    mono = "font-family:Consolas,'Courier New',monospace;font-size:16px;font-weight:700;color:#002552;"
    body = (f"<p {_P}>{intro} <b>{APP_NAME}</b> de la {DEPENDENCIA}. Ingrese con estos datos:</p>\n"
            '    <table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
            'style="margin:0 0 22px;background:#fdf4e8;border-left:4px solid #E8A045;">'
            '<tr><td style="padding:14px 18px;font-size:14px;line-height:1.9;">'
            f'Usuario: <span style="{mono}">{e(email)}</span><br>'
            f'Contraseña temporal: <span style="{mono}">{e(temp_password)}</span></td></tr></table>')
    note = (f"<p {_NOTE}>Por seguridad, cámbiela por una contraseña personal en <b>Mi cuenta</b> "
            f"después de ingresar. {POLICY}</p>")
    return _page(name, body, "Ingresar al aplicativo", login_url, note)


def _welcome_text(name: str | None, role_label: str, email: str, temp_password: str, login_url: str,
                  regenerated: bool) -> str:
    saludo = f"Hola, {name}:" if name else "Hola:"
    what = ("Se generó una nueva contraseña temporal para su acceso" if regenerated
            else f"Se creó su cuenta con el rol {role_label}")
    return (f"{saludo}\n\n{what} en el aplicativo {APP_NAME} de la {DEPENDENCIA}.\n\n"
            f"Ingrese en: {login_url}\nUsuario: {email}\nContraseña temporal: {temp_password}\n\n"
            f"Por seguridad, cámbiela por una contraseña personal en Mi cuenta después de ingresar. {POLICY}\n"
            f"Si no esperaba este correo, ignórelo.\n\n{MINISTERIO}\n")


# --- Envío -------------------------------------------------------------------
def send_invite(to: str, name: str | None, role_label: str, link: str, reset: bool, hours: int) -> bool:
    """Enlace de activación / restablecimiento. True si el correo se entregó al servidor SMTP."""
    subject = f"{'Restablecer contraseña' if reset else 'Invitación'} · {APP_NAME}"
    return _send(to, subject, _text(name, role_label, link, reset, hours), _html(name, role_label, link, reset, hours))


def send_welcome(to: str, name: str | None, role_label: str, temp_password: str, login_url: str,
                 regenerated: bool = False) -> bool:
    """Bienvenida (o nueva clave) con contraseña temporal. True si el correo se entregó al servidor SMTP."""
    subject = f"{'Nueva contraseña temporal' if regenerated else 'Bienvenida'} · {APP_NAME}"
    args = (name, role_label, to, temp_password, login_url, regenerated)
    return _send(to, subject, _welcome_text(*args), _welcome_html(*args))


def _send(to: str, subject: str, text: str, html_body: str) -> bool:
    if not smtp_configured():
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((f"{APP_NAME} - {DEPENDENCIA}", SMTP_FROM))
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    try:
        ctx = ssl.create_default_context()
        if SMTP_SECURITY == "ssl":
            server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=20)
        else:
            server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20)
        with server:
            if SMTP_SECURITY == "starttls":
                server.starttls(context=ctx)
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        log.error("No se pudo enviar el correo a %s: %s", to, exc)
        return False
