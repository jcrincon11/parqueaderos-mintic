"""Correos del sistema con una única plantilla institucional.

Transporte: API HTTPS de Brevo si existe `BREVO_API_KEY` (Render gratuito bloquea los puertos
SMTP salientes); si no, SMTP clásico. Tipos: invitación / restablecimiento (enlace), bienvenida
con contraseña temporal y notificaciones de envío de las macro-áreas. Si no hay transporte
configurado no se envía nada: el panel muestra el enlace o la contraseña para copiarlos.
"""
import html
import json
import logging
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr

from .config import (BREVO_API_KEY, BREVO_API_URL, FRONTEND_URL, SMTP_FROM, SMTP_HOST, SMTP_PASSWORD,
                     SMTP_PORT, SMTP_SECURITY, SMTP_USER)

log = logging.getLogger("parqueaderos.mail")

APP_NAME = "Gestión de Parqueaderos"
DEPENDENCIA = "Subdirección Administrativa"
MINISTERIO = "Ministerio de Tecnologías de la Información y las Comunicaciones"
POLICY = "La contraseña debe tener mínimo 8 caracteres, una mayúscula, un número y un carácter especial."
FONT = "'Nunito Sans', Verdana, Arial, sans-serif"
GOV = "#002552"
_P = 'style="margin:0 0 14px;"'
_NOTE = 'style="margin:0 0 6px;color:#585756;font-size:13px;"'
PANEL_URL = f"{FRONTEND_URL}/admin"


def smtp_configured() -> bool:
    """Hay un transporte de correo disponible (API de Brevo o SMTP)."""
    return bool(BREVO_API_KEY) or bool(SMTP_HOST and SMTP_FROM)


def _page(name: str | None, body: str, cta: str, link: str, note: str = "") -> str:
    """Plantilla institucional de 600 px.

    GOV.CO → cabecera blanca con el logotipo TIC a color + separador + aplicativo →
    contenido → franja diagonal (amarillo bandera / azul institucional, PNG para Outlook y Gmail) →
    pie del Ministerio.
    """
    e = html.escape
    saludo = f"Hola, {e(name)}:" if name else "Hola:"
    logo = f"{FRONTEND_URL}/logo-tic-color.png"
    franja = f"{FRONTEND_URL}/mail-franja.png"
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<link href="https://fonts.googleapis.com/css2?family=Nunito+Sans:wght@400;600;700&display=swap" rel="stylesheet">
</head>
<body style="margin:0;padding:0;background:#f1f3f6;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f3f6;padding:24px 0;">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px;max-width:600px;background:#ffffff;font-family:{FONT};">
  <tr><td style="background:{GOV};padding:8px 24px;border-bottom:1px solid #003189;">
    <a href="https://www.gov.co" style="color:#ffffff;font-weight:800;font-size:13px;text-decoration:none;font-family:{FONT};">GOV.CO</a>
  </td></tr>
  <tr><td style="background:#ffffff;padding:18px 28px;border-bottom:1px solid #e3e7ee;">
    <table role="presentation" cellpadding="0" cellspacing="0"><tr>
      <td style="padding-right:16px;"><img src="{logo}" alt="TIC" width="33" height="60" style="display:block;border:0;"></td>
      <td style="width:1px;background:{GOV};" width="1"></td>
      <td style="padding-left:16px;color:{GOV};font-family:{FONT};">
        <div style="font-size:18px;font-weight:700;">{APP_NAME}</div>
        <div style="font-size:13px;font-weight:600;color:#585756;">{DEPENDENCIA}</div>
      </td>
    </tr></table>
  </td></tr>
  <tr><td style="padding:30px 32px 8px;color:#333333;font-size:15px;line-height:1.55;font-family:{FONT};">
    <p {_P}>{saludo}</p>
    {body}
    <table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:{GOV};border-radius:8px;">
      <a href="{e(link)}" style="display:inline-block;padding:12px 26px;color:#ffffff;font-weight:700;font-size:15px;text-decoration:none;font-family:{FONT};">{cta}</a>
    </td></tr></table>
    <p style="margin:22px 0 6px;color:#585756;font-size:13px;">Si el botón no funciona, copie este enlace en su navegador:</p>
    <p style="margin:0 0 18px;font-size:12px;word-break:break-all;"><a href="{e(link)}" style="color:{GOV};">{e(link)}</a></p>
    {note}
    <p style="margin:0 0 26px;color:#585756;font-size:13px;">Si usted no esperaba este correo, ignórelo.</p>
  </td></tr>
  <tr><td style="padding:0;line-height:0;font-size:0;background:#ffffff;">
    <img src="{franja}" alt="" width="600" height="28" style="display:block;width:600px;height:28px;border:0;">
  </td></tr>
  <tr><td style="background:{GOV};padding:16px 24px 20px;color:#ffffff;font-size:12px;line-height:1.6;font-family:{FONT};">
    <div style="font-weight:700;font-size:13px;">{MINISTERIO}</div>
    <div>Edificio Murillo Toro, Cra. 8a entre calles 12A y 12B, Bogotá D.C., Colombia - Código Postal 111711</div>
    <div>Conmutador: +57 (601) 344 34 60 · Línea Gratuita: 01-800-0914014 · Correo: minticresponde@mintic.gov.co</div>
    <div>Horario de Atención: Lunes a viernes de 8:30 a.m. - 4:30 p.m. Jornada Continua</div>
  </td></tr>
  <tr><td style="background:#001a3b;padding:8px 24px;"><a href="https://www.gov.co" style="color:#ffffff;font-weight:800;font-size:12px;text-decoration:none;font-family:{FONT};">GOV.CO</a></td></tr>
</table>
</td></tr></table>
</body></html>"""


def _footer_text() -> str:
    return f"\nSi no esperaba este correo, ignórelo.\n\n{MINISTERIO}\n"


# --- Invitación / restablecimiento por enlace -----------------------------------
def _html(name: str | None, role_label: str, link: str, reset: bool) -> str:
    e = html.escape
    if reset:
        intro = "Se solicitó restablecer su contraseña de acceso al aplicativo"
        cta = "Crear nueva contraseña"
    else:
        intro = f"Ha sido invitado(a), con el rol <b>{e(role_label)}</b>, al aplicativo"
        cta = "Activar mi cuenta"
    body = (f"<p {_P}>{intro} <b>{APP_NAME}</b> de la {DEPENDENCIA}.</p>\n"
            '    <p style="margin:0 0 22px;">Para continuar, cree su contraseña con el siguiente botón. '
            "El enlace es personal y funciona una sola vez.</p>")
    return _page(name, body, cta, link, f"<p {_NOTE}>{POLICY}</p>")


def _text(name: str | None, role_label: str, link: str, reset: bool) -> str:
    saludo = f"Hola, {name}:" if name else "Hola:"
    what = ("Se solicitó restablecer su contraseña" if reset
            else f"Ha sido invitado(a) con el rol {role_label}")
    return (f"{saludo}\n\n{what} en el aplicativo {APP_NAME} de la {DEPENDENCIA}.\n\n"
            f"Cree su contraseña en este enlace personal (funciona una sola vez):\n{link}\n\n"
            f"{POLICY}\n{_footer_text()}")


# --- Bienvenida con contraseña temporal ----------------------------------------
def _welcome_html(name: str | None, role_label: str, email: str, temp_password: str, login_url: str,
                  regenerated: bool) -> str:
    e = html.escape
    intro = ("Se generó una nueva contraseña temporal para su acceso al aplicativo" if regenerated
             else f"Se creó su cuenta, con el rol <b>{e(role_label)}</b>, en el aplicativo")
    mono = f"font-family:Consolas,'Courier New',monospace;font-size:16px;font-weight:700;color:{GOV};"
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
            f"{_footer_text()}")


# --- Notificaciones de envío de las macro-áreas ----------------------------------
def _summary_table(rows: list[tuple[str, str]]) -> str:
    e = html.escape
    trs = "".join(
        f'<tr><td style="padding:6px 12px;color:#585756;font-size:13px;border-bottom:1px solid #eef1f5;">{e(k)}</td>'
        f'<td style="padding:6px 12px;font-size:14px;font-weight:700;color:{GOV};border-bottom:1px solid #eef1f5;">{e(v)}</td></tr>'
        for k, v in rows)
    return ('<table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
            f'style="margin:0 0 22px;background:#f7f9fc;border-left:4px solid #E8A045;">{trs}</table>')


def area_submitted_content(area: str, period: str, when: str, filled: int, empty: int,
                           resend: bool) -> tuple[str, str, str]:
    """(asunto, html del cuerpo, texto) del aviso a los administradores."""
    e = html.escape
    accion = "actualizó" if resend else "subió"
    subject = f"{area} {accion} sus plazas · {period}"
    total = filled + empty
    rows = [("Macro-área / Dependencia", area), ("Periodo", period), ("Fecha y hora", when),
            ("Plazas diligenciadas", f"{filled} de {total}"), ("Plazas sin diligenciar", str(empty))]
    body = (f"<p {_P}>La macro-área <b>{e(area)}</b> {accion} su reporte de plazas del periodo "
            f"<b>{e(period)}</b> en el aplicativo {APP_NAME}.</p>\n    " + _summary_table(rows))
    text = (f"La macro-área {area} {accion} su reporte de plazas del periodo {period}.\n\n"
            + "\n".join(f"{k}: {v}" for k, v in rows) + f"\n\nPanel: {PANEL_URL}\n")
    return subject, body, text


def all_submitted_content(period: str, areas: list[tuple[str, str, int, int]]) -> tuple[str, str, str]:
    """Cierre: todas las macro-áreas enviaron. areas = (nombre, fecha, diligenciadas, vacías)."""
    e = html.escape
    subject = f"100 % de las dependencias cargaron sus plazas · {period}"
    filled = sum(a[2] for a in areas)
    total = sum(a[2] + a[3] for a in areas)
    rows = "".join(
        f'<tr><td style="padding:6px 10px;font-size:13px;border-bottom:1px solid #eef1f5;">{e(n)}</td>'
        f'<td style="padding:6px 10px;font-size:13px;color:#585756;border-bottom:1px solid #eef1f5;white-space:nowrap;">{e(w)}</td>'
        f'<td style="padding:6px 10px;font-size:13px;font-weight:700;color:{GOV};border-bottom:1px solid #eef1f5;text-align:right;">{f}/{f + v}</td></tr>'
        for n, w, f, v in areas)
    body = (f"<p {_P}>Las <b>{len(areas)} macro-áreas</b> ya cargaron sus plazas del periodo <b>{e(period)}</b>: "
            f"{filled} de {total} plazas quedaron diligenciadas.</p>\n"
            '    <table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
            f'style="margin:0 0 22px;background:#f7f9fc;border-left:4px solid #E8A045;">'
            f'<tr><th align="left" style="padding:8px 10px;font-size:12px;color:#585756;">Macro-área</th>'
            f'<th align="left" style="padding:8px 10px;font-size:12px;color:#585756;">Envío</th>'
            f'<th align="right" style="padding:8px 10px;font-size:12px;color:#585756;">Diligenciadas</th></tr>{rows}</table>')
    text = (f"Las {len(areas)} macro-áreas ya cargaron sus plazas del periodo {period} "
            f"({filled} de {total} plazas diligenciadas).\n\n"
            + "\n".join(f"- {n}: {w} · {f}/{f + v}" for n, w, f, v in areas) + f"\n\nPanel: {PANEL_URL}\n")
    return subject, body, text


# --- Envío -------------------------------------------------------------------
def send_invite(to: str, name: str | None, role_label: str, link: str, reset: bool) -> bool:
    """Enlace de activación / restablecimiento. True si el correo se entregó al servidor SMTP."""
    subject = f"{'Restablecer contraseña' if reset else 'Invitación'} · {APP_NAME}"
    return _send(to, subject, _text(name, role_label, link, reset), _html(name, role_label, link, reset))


def send_welcome(to: str, name: str | None, role_label: str, temp_password: str, login_url: str,
                 regenerated: bool = False) -> bool:
    """Bienvenida (o nueva clave) con contraseña temporal. True si el correo se entregó al servidor SMTP."""
    subject = f"{'Nueva contraseña temporal' if regenerated else 'Bienvenida'} · {APP_NAME}"
    args = (name, role_label, to, temp_password, login_url, regenerated)
    return _send(to, subject, _welcome_text(*args), _welcome_html(*args))


def send_notice(recipients: list[tuple[str, str | None]], content: tuple[str, str, str]) -> int:
    """Notificación del sistema a varios usuarios (uno por correo). Devuelve cuántos se entregaron."""
    if not smtp_configured():
        log.warning("Notificación «%s» no enviada: SMTP no está configurado", content[0])
        return 0
    subject, body, text = content
    sent = 0
    for email, name in recipients:
        saludo = f"Hola, {name}:" if name else "Hola:"
        sent += _send(email, f"{subject} · {APP_NAME}", f"{saludo}\n\n{text}{_footer_text()}",
                      _page(name, body, "Abrir el panel", PANEL_URL))
    return sent


SENDER_NAME = f"{APP_NAME} - {DEPENDENCIA}"


def _send(to: str, subject: str, text: str, html_body: str) -> bool:
    if BREVO_API_KEY:
        return _send_brevo(to, subject, text, html_body)
    if not smtp_configured():
        return False
    return _send_smtp(to, subject, text, html_body)


def _send_brevo(to: str, subject: str, text: str, html_body: str) -> bool:
    """POST https://api.brevo.com/v3/smtp/email (puerto 443). True si Brevo aceptó el correo."""
    if not SMTP_FROM:
        log.error("No se pudo enviar el correo a %s: falta SMTP_FROM (remitente verificado en Brevo)", to)
        return False
    payload = {
        "sender": {"name": SENDER_NAME, "email": SMTP_FROM},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html_body,
        "textContent": text,
    }
    req = urllib.request.Request(
        BREVO_API_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"api-key": BREVO_API_KEY, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            if 200 <= status < 300:
                return True
            log.error("Brevo rechazó el correo a %s: HTTP %s", to, status)
            return False
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", "replace")[:500]
        except Exception:  # noqa: BLE001
            detail = ""
        log.error("Brevo rechazó el correo a %s: HTTP %s %s", to, exc.code, detail)
        return False
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.error("No se pudo contactar la API de Brevo para %s: %s", to, exc)
        return False


def _send_smtp(to: str, subject: str, text: str, html_body: str) -> bool:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((SENDER_NAME, SMTP_FROM))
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
