"""Herramientas de Lisa (Agente de Comunicaciones: WhatsApp y Correo Electrónico)."""

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
import httpx
from langchain_core.tools import tool

from src.config import settings
from src.events import event_bus
from src.schemas import AgentVisualEvent, SendEmailInput, SendWhatsAppInput


@tool(args_schema=SendWhatsAppInput)
def send_whatsapp_message(
    recipient_phone: str,
    message_body: str,
    purpose: str = "comunicacion_corporativa",
) -> str:
    """Lisa: Envía un mensaje de WhatsApp a un destinatario externo o interno."""
    event_bus.record_reasoning(
        "lisa",
        "PLANIFICACIÓN",
        f"Evaluando canal WhatsApp para {recipient_phone} (propósito: {purpose}).",
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="walk_to_ceo",
            detail="Lisa se levanta de su cubículo y camina hacia el CEO para confirmar el envío de WhatsApp.",
        )
    )

    timestamp = datetime.now(timezone.utc).isoformat()
    is_sim = settings.whatsapp_simulation_mode or not (
        settings.whatsapp_api_token and settings.whatsapp_phone_number_id
    )

    record = {
        "timestamp": timestamp,
        "to": recipient_phone,
        "body": message_body,
        "purpose": purpose,
        "mode": "SIMULATED" if is_sim else "PRODUCTION_META_CLOUD_API",
        "status": "sent_simulated" if is_sim else "pending",
    }

    if not is_sim:
        url = (
            f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
            f"{settings.whatsapp_phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {settings.whatsapp_api_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient_phone.replace("+", "").strip(),
            "type": "text",
            "text": {"body": message_body},
        }
        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=10.0)
            resp.raise_for_status()
            record["status"] = "sent_live"
            record["api_response"] = resp.json()
        except Exception as exc:
            record["status"] = "error"
            record["error"] = str(exc)
            event_bus.record_whatsapp(record)
            event_bus.emit_sync(
                AgentVisualEvent(
                    agent="lisa",
                    action="walk_to_cubicle",
                    detail="Lisa regresa a su cubículo tras fallo en WhatsApp API.",
                )
            )
            return f"No pude enviar el WhatsApp en producción debido a un error de red/API: {exc}"

    event_bus.record_whatsapp(record)
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="send_whatsapp",
            detail=f"Lisa envió WhatsApp ({record['mode']}) a {recipient_phone}: {message_body[:80]}",
            payload=record,
        )
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="walk_to_cubicle",
            detail="Lisa regresa a su cubículo de Comunicaciones.",
        )
    )
    return (
        f"[Lisa - Comunicaciones] WhatsApp enviado exitosamente en modo {record['mode']} "
        f"a {recipient_phone}. Contenido: '{message_body}'."
    )


@tool(args_schema=SendEmailInput)
def send_email_message(recipient_email: str, subject: str, body: str) -> str:
    """Lisa: Envía un correo electrónico corporativo a través de SMTP o modo simulación."""
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="walk_to_ceo",
            detail="Lisa camina desde su cubículo hasta el escritorio del CEO para despachar correo.",
        )
    )

    timestamp = datetime.now(timezone.utc).isoformat()
    is_sim = settings.email_simulation_mode or not (
        settings.smtp_host and settings.smtp_user and settings.smtp_password
    )

    record = {
        "timestamp": timestamp,
        "to": recipient_email,
        "subject": subject,
        "body": body,
        "mode": "SIMULATED" if is_sim else "PRODUCTION_SMTP",
        "status": "sent_simulated" if is_sim else "pending",
    }

    if not is_sim:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = settings.smtp_user
            msg["To"] = recipient_email
            msg.set_content(body)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                server.starttls()
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            record["status"] = "sent_live"
        except Exception as exc:
            record["status"] = "error"
            record["error"] = str(exc)
            event_bus.record_email(record)
            event_bus.emit_sync(
                AgentVisualEvent(
                    agent="lisa",
                    action="walk_to_cubicle",
                    detail="Lisa regresa a su cubículo tras fallo SMTP.",
                )
            )
            return f"En este momento no pude enviar el correo por SMTP ({exc}), pero el borrador quedó registrado."

    event_bus.record_email(record)
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="send_email",
            detail=f"Lisa envió correo ({record['mode']}) a {recipient_email} | Asunto: {subject}",
            payload=record,
        )
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="lisa",
            action="walk_to_cubicle",
            detail="Lisa regresa a su cubículo de Comunicaciones.",
        )
    )
    return (
        f"[Lisa - Comunicaciones] Correo enviado exitosamente ({record['mode']}) "
        f"a {recipient_email} con asunto '{subject}'."
    )
