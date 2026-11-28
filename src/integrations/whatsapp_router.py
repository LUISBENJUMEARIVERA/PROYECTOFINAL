"""Router FastAPI para WhatsApp Cloud API (Webhook + Simulador Local)."""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from src.agents.ceo_orchestrator import ceo_orchestrator
from src.analytics.conversation_logger import log_conversation
from src.config import settings
from src.events import event_bus

router = APIRouter(tags=["WhatsApp Integration"])


class WhatsAppSimInbound(BaseModel):
    from_phone: str = Field(default="+573000000000")
    message: str = Field(..., min_length=1)
    is_owner_reply: bool = Field(default=False)


@router.get("/webhook/whatsapp")
async def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
):
    """Verificación estándar de Webhook de Meta WhatsApp Cloud API."""
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Token de verificación de WhatsApp inválido.")


@router.post("/webhook/whatsapp")
async def receive_whatsapp_webhook(request: Request):
    """Recepción de mensajes reales desde Meta WhatsApp Cloud API."""
    payload = await request.json()
    entries = payload.get("entry", [])
    responses = []

    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                sender = msg.get("from", "unknown")
                text_body = msg.get("text", {}).get("body", "")
                if not text_body:
                    continue
                if event_bus.get_pending_hitl(sender) or sender.replace("+", "") == settings.owner_whatsapp_number.replace("+", ""):
                    if event_bus.get_pending_hitl(sender):
                        res = ceo_orchestrator.resolve_hitl(sender, "respond", text_body)
                        responses.append(res.model_dump())
                        continue
                res = ceo_orchestrator.handle_message(user_id=sender, message=text_body, channel="whatsapp")
                log_conversation(sender, "whatsapp", text_body, res.reply, res.delegated_agents)
                responses.append(res.model_dump())

    return {"status": "ok", "processed": len(responses), "responses": responses}


@router.post("/api/whatsapp/simulate")
async def simulate_whatsapp_inbound(req: WhatsAppSimInbound):
    """Simulador local de WhatsApp para pruebas sin API keys de Meta."""
    if req.is_owner_reply or event_bus.get_pending_hitl(req.from_phone) or event_bus.get_pending_hitl("ceo-local-user"):
        target_id = req.from_phone if event_bus.get_pending_hitl(req.from_phone) else "ceo-local-user"
        if event_bus.get_pending_hitl(target_id):
            res = ceo_orchestrator.resolve_hitl(target_id, "respond", req.message)
            return res

    res = ceo_orchestrator.handle_message(user_id=req.from_phone, message=req.message, channel="whatsapp")
    log_conversation(req.from_phone, "whatsapp", req.message, res.reply, res.delegated_agents)
    return res
