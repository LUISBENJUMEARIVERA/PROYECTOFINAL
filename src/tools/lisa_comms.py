"""Herramientas de Lisa (Comunicaciones): WhatsApp y correo electrónico.

Ambas son acciones EXTERNAS en nombre de la empresa, por eso están protegidas por
`HumanInTheLoopMiddleware`: el agente se pausa y el dueño debe aprobar el envío
desde su WhatsApp/Telegram (o la consola) antes de que la herramienta se ejecute.
"""

import smtplib
from email.message import EmailMessage

from langchain_core.tools import tool

from src.channels import whatsapp
from src.config import settings
from src.events import event_bus
from src.schemas import AgentVisualEvent, SendEmailInput, SendWhatsAppInput


def _walk(action: str, detail: str, payload: dict | None = None) -> None:
    event_bus.emit_sync(AgentVisualEvent(agent="lisa", action=action, detail=detail, payload=payload or {}))


@tool(args_schema=SendWhatsAppInput)
def send_whatsapp_message(recipient_phone: str, message_body: str, purpose: str = "comunicacion_corporativa") -> str:
    """Lisa: envía un mensaje de WhatsApp a un TERCERO (cliente, proveedor, distribuidor) en nombre de TQ.
    Requiere aprobación del dueño. No la uses para responderle al usuario actual: eso ya ocurre solo."""
    event_bus.record_reasoning("lisa", "PLANIFICACIÓN", f"WhatsApp a {recipient_phone} ({purpose}).")
    _walk("walk_to_ceo", "Lisa camina hacia el CEO para confirmar el envío de WhatsApp.")

    record = whatsapp.send_text(recipient_phone, message_body)
    record["purpose"] = purpose
    event_bus.record_whatsapp(record)

    if record["status"] == "error":
        _walk("walk_to_cubicle", "Lisa regresa a su cubículo tras un fallo en WhatsApp API.")
        return (
            f"ERROR_HERRAMIENTA: Meta rechazó el envío ({record.get('error', 'sin detalle')[:160]}). "
            "Discúlpate con el usuario, explica que el mensaje no salió y ofrece reintentar o enviarlo por correo."
        )

    _walk("send_whatsapp", f"Lisa envió WhatsApp ({record['mode']}) a {recipient_phone}.", record)
    _walk("walk_to_cubicle", "Lisa regresa a su cubículo de Comunicaciones.")
    if record["mode"] == "SIMULATED":
        return f"WHATSAPP_SIMULADO a {recipient_phone}: registrado, pero NO se envió de verdad (modo simulación). Díselo al usuario."
    return f"WHATSAPP_ENVIADO de verdad a {recipient_phone}: \"{message_body[:200]}\""


@tool(args_schema=SendEmailInput)
def send_email_message(recipient_email: str, subject: str, body: str) -> str:
    """Lisa: envía un correo electrónico corporativo a un tercero en nombre de TQ. Requiere aprobación
    del dueño. Redacta un asunto claro y un cuerpo profesional firmado por 'Dirección Ejecutiva TQ'."""
    _walk("walk_to_ceo", "Lisa camina hasta el escritorio del CEO para despachar el correo.")
    live = (not settings.email_simulation_mode) and bool(
        settings.smtp_host and settings.smtp_user and settings.smtp_password
    )
    record = {
        "to": recipient_email,
        "subject": subject,
        "body": body,
        "mode": "PRODUCTION_SMTP" if live else "SIMULATED",
        "status": "sent_simulated",
    }
    if live:
        try:
            msg = EmailMessage()
            msg["Subject"], msg["From"], msg["To"] = subject, settings.smtp_user, recipient_email
            msg.set_content(body)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                server.starttls()
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            record["status"] = "sent_live"
        except Exception as exc:  # noqa: BLE001
            record["status"] = "error"
            record["error"] = str(exc)
            event_bus.record_email(record)
            _walk("walk_to_cubicle", "Lisa regresa a su cubículo tras un fallo SMTP.")
            return (
                f"ERROR_HERRAMIENTA: el servidor de correo falló ({type(exc).__name__}). "
                "Discúlpate y ofrece reintentar más tarde o enviar el mensaje por WhatsApp."
            )

    event_bus.record_email(record)
    _walk("send_email", f"Lisa envió correo ({record['mode']}) a {recipient_email} | {subject}", record)
    _walk("walk_to_cubicle", "Lisa regresa a su cubículo de Comunicaciones.")
    if record["mode"] == "SIMULATED":
        return (
            f"CORREO_SIMULADO a {recipient_email} con asunto \"{subject}\": quedó registrado en la bitácora, "
            "pero NO salió un correo real porque el servidor SMTP no está configurado. Díselo al usuario con claridad."
        )
    return f"CORREO_ENVIADO de verdad por SMTP a {recipient_email} con asunto \"{subject}\"."
