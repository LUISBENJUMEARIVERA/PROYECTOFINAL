"""Entrega de mensajes por el canal correcto y avisos al dueño humano."""

from src.channels import telegram, whatsapp
from src.config import settings
from src.events import event_bus


def deliver(channel: str, user_id: str, text: str) -> dict:
    """Envía `text` al usuario por el canal por donde escribió."""
    if channel == "whatsapp":
        record = whatsapp.send_text(user_id, text)
        event_bus.record_whatsapp({**record, "purpose": "respuesta_bot"})
        return record
    if channel == "telegram":
        return telegram.send_message(user_id, text)
    # web_3d / api / openclaw: la respuesta viaja en el JSON de /chat.
    return {"to": user_id, "body": text, "status": "returned_in_http_response"}


def owner_channels() -> list[str]:
    """Canales por los que hoy se puede contactar al dueño."""
    chans = []
    if settings.owner_whatsapp_number:
        chans.append("whatsapp")
    if settings.owner_telegram_chat_id:
        chans.append("telegram")
    return chans


def is_owner(channel: str, user_id: str) -> bool:
    if channel == "whatsapp" and settings.owner_whatsapp_number:
        return whatsapp.normalize_phone(user_id) == whatsapp.normalize_phone(settings.owner_whatsapp_number)
    if channel == "telegram" and settings.owner_telegram_chat_id:
        return str(user_id) == str(settings.owner_telegram_chat_id)
    return False


def notify_owner(text: str) -> list[dict]:
    """Avisa al dueño por todos sus canales configurados (WhatsApp y/o Telegram)."""
    results = []
    if settings.owner_whatsapp_number:
        rec = whatsapp.send_text(settings.owner_whatsapp_number, text)
        event_bus.record_whatsapp({**rec, "purpose": "aviso_dueno"})
        results.append({"channel": "whatsapp", **rec})
    if settings.owner_telegram_chat_id:
        results.append({"channel": "telegram", **telegram.send_message(settings.owner_telegram_chat_id, text)})
    return results
