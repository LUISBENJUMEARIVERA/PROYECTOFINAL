"""Entrada de mensajes desde los canales reales (Vía 2: servidor de integración propio, sin N8N).

WhatsApp Cloud API
  GET  /webhook/whatsapp   verificación del webhook (hub.challenge)
  POST /webhook/whatsapp   mensajes entrantes. Responde 200 a Meta de inmediato y procesa
                           en segundo plano: si tardáramos más de ~10 s, Meta reintenta y
                           el usuario recibiría respuestas duplicadas. Además se deduplica
                           por `message.id` y se valida la firma `X-Hub-Signature-256`.
Telegram
  Long polling en un hilo de fondo (ver `src/channels/telegram.py`).

Ambos canales comparten la misma lógica (`process_inbound`) y el mismo agente; la memoria
es por canal + usuario (thread_id = "whatsapp:+57…" / "telegram:123…").
"""

import json
import re
import threading
import time
from collections import OrderedDict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from src.agents.approvals import approvals, parse_owner_decision
from src.agents.ceo_orchestrator import ceo_orchestrator
from src.channels import telegram, whatsapp
from src.channels.delivery import deliver, is_owner
from src.config import settings
from src.observability import log_info, log_outbound, log_warn

router = APIRouter(tags=["Canales de mensajería"])

WELCOME = (
    "👋 Hola, soy el *CEO virtual de Tecnoquímicas S.A.* (TQ).\n"
    "Pregúntame por nuestras marcas, plantas, cómo ser distribuidor o canales de atención. "
    "También puedo pedirle a mi equipo que envíe correos o analice a la competencia.\n\n"
    "Escribe /nuevo para empezar una conversación desde cero."
)


class _SeenIds:
    """Deduplicación de webhooks: Meta puede entregar el mismo mensaje más de una vez."""

    def __init__(self, maxlen: int = 2000) -> None:
        self._ids: OrderedDict[str, float] = OrderedDict()
        self.maxlen = maxlen

    def seen(self, msg_id: str) -> bool:
        if msg_id in self._ids:
            return True
        self._ids[msg_id] = time.time()
        while len(self._ids) > self.maxlen:
            self._ids.popitem(last=False)
        return False


_seen = _SeenIds()


def process_inbound(channel: str, user_id: str, text: str, user_name: str = "") -> str:
    """Lógica común a todos los canales. Devuelve el texto que se le envió al usuario."""
    text = (text or "").strip()
    if not text:
        reply = "Por ahora solo puedo leer mensajes de texto. ¿Me escribes tu consulta, por favor? 🙂"
        deliver(channel, user_id, reply)
        return reply

    # 1) Comandos del chat
    cmd = text.split()[0].lower()
    if cmd in ("/start", "hola_bot"):
        deliver(channel, user_id, WELCOME)
        return WELCOME
    if cmd == "/id":
        reply = f"Tu ID de chat es: {user_id}\n(Ponlo en OWNER_TELEGRAM_CHAT_ID del .env para recibir aprobaciones.)"
        deliver(channel, user_id, reply)
        return reply
    if cmd in ("/nuevo", "/reset"):
        try:
            ceo_orchestrator.checkpointer.delete_thread(f"{channel}:{user_id}")
        except Exception:  # noqa: BLE001
            pass
        reply = "🧹 Listo, empecemos de cero. ¿En qué te ayudo?"
        deliver(channel, user_id, reply)
        return reply

    # 2a) El dueño autoriza construir una capacidad nueva (auto-extensión)
    m = re.match(r"^\s*crear\s+([A-F0-9]{6})\b", text, re.IGNORECASE)
    if m and is_owner(channel, user_id):
        req_id = m.group(1).upper()
        threading.Thread(target=_build_and_retry, args=(req_id, channel, user_id), daemon=True).start()
        reply = f"🛠️ Construyendo la capacidad {req_id}… te aviso en 1–2 minutos."
        deliver(channel, user_id, reply)
        return reply

    # 2b) El dueño respondiendo una aprobación Human-in-the-Loop
    if is_owner(channel, user_id) and len(approvals):
        parsed = parse_owner_decision(text, approvals.codes())
        if parsed:
            decision, code, comment = parsed
            if code or approvals.only_code():
                resp = ceo_orchestrator.resolve_hitl(code=code or "", decision=decision, human_message=comment)
                ack = f"✅ Decisión registrada ({'aprobado' if decision == 'approve' else 'rechazado'}). Ya le respondí al usuario."
                if resp.reply.startswith("No hay ninguna"):
                    ack = resp.reply
                deliver(channel, user_id, ack)
                return ack
            reply = f"Hay {len(approvals)} aprobaciones pendientes. Indica el código: *SI CÓDIGO* o *NO CÓDIGO motivo*."
            deliver(channel, user_id, reply)
            return reply

    # 3) Conversación normal con el agente
    resp = ceo_orchestrator.handle_message(user_id=user_id, message=text, channel=channel, user_name=user_name)
    record = deliver(channel, user_id, resp.reply)
    if record.get("status") == "error":
        log_warn(f"No se pudo entregar la respuesta por {channel}: {record.get('error')}")
    log_outbound(channel, user_id, resp.reply, resp.latency_ms)
    return resp.reply


def _build_and_retry(req_id: str, owner_channel: str, owner_id: str) -> None:
    """Construye la herramienta, la carga en caliente y vuelve a atender la petición original."""
    from src.agents.self_extend import build_capability, get_request
    from src.observability import log_hitl

    log_hitl(f"Auto-extensión {req_id}: el dueño autorizó construir la capacidad")
    ok, msg, tools = build_capability(req_id, {t.name for t in ceo_orchestrator._agent_tools()})
    if not ok:
        log_warn(f"Auto-extensión {req_id} falló: {msg}")
        deliver(owner_channel, owner_id, f"❌ No se cargó la capacidad {req_id}: {msg}")
        return
    ceo_orchestrator.add_tools(tools)
    names = ", ".join(t.name for t in tools)
    log_info(f"Auto-extensión {req_id}: {msg}. Agente recargado en caliente.")
    deliver(owner_channel, owner_id, f"✅ {msg}.\nYa está activa ({names}). Vuelvo a atender la petición original…")

    req = get_request(req_id) or {}
    if req.get("channel") and req.get("user_id"):
        resp = ceo_orchestrator.handle_message(
            user_id=req["user_id"],
            channel=req["channel"],
            message=f"(Ya aprendiste una nueva habilidad: {names}.) Atiende ahora mi solicitud anterior: {req['user_need']}",
        )
        text = f"🆕 ¡Acabo de aprender una nueva habilidad para ayudarte!\n\n{resp.reply}"
        deliver(req["channel"], req["user_id"], text)
        log_outbound(req["channel"], req["user_id"], text, resp.latency_ms)


# ----------------------------------------------------------------- WhatsApp
@router.get("/webhook/whatsapp")
async def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
):
    """Meta llama a este endpoint una vez, al configurar el webhook en el panel de desarrolladores."""
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        log_info("Webhook de WhatsApp verificado por Meta ✔")
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Token de verificación de WhatsApp inválido.")


def _handle_whatsapp_message(sender: str, text: str, name: str, message_id: str, audio_id: str = "") -> None:
    whatsapp.mark_read_and_typing(message_id)
    user = f"+{sender}" if not sender.startswith("+") else sender
    try:
        if audio_id:  # nota de voz → Gemini la transcribe → el agente responde en texto Y en voz
            from src.channels import voice

            audio, mime = whatsapp.download_media(audio_id)
            text = voice.transcribe(audio, mime)
            log_info(f"🎤 Nota de voz de {user[-4:]} transcrita por Gemini: \"{text[:120]}\"")
            if not text:
                whatsapp.send_text(sender, "No logré entender el audio. ¿Me lo repites o me escribes, por favor? 🙏")
                return
            reply = process_inbound("whatsapp", user, text, name)
            whatsapp.mark_read_and_typing(message_id)
            rec = whatsapp.send_audio(sender, voice.synthesize(reply))
            if rec["status"] == "error":
                log_warn(f"No se pudo enviar la nota de voz: {rec.get('error')}")
            return
        process_inbound("whatsapp", user, text, name)
    except Exception as exc:  # noqa: BLE001 — nunca dejar al usuario sin respuesta
        log_warn(f"Error procesando WhatsApp: {type(exc).__name__}: {exc}")
        whatsapp.send_text(sender, "Tuve un inconveniente técnico procesando tu mensaje. ¿Me lo repites en un momento, por favor?")


@router.post("/webhook/whatsapp")
async def receive_whatsapp_webhook(request: Request, background: BackgroundTasks):
    raw = await request.body()
    if not whatsapp.verify_signature(raw, request.headers.get("X-Hub-Signature-256")):
        log_warn("Webhook de WhatsApp con firma inválida: rechazado.")
        raise HTTPException(status_code=401, detail="Firma inválida")
    payload = json.loads(raw or b"{}")

    queued = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):  # los "statuses" (entregado/leído) se ignoran
                msg_id = msg.get("id", "")
                if msg_id and _seen.seen(msg_id):
                    continue
                sender = msg.get("from", "")
                if msg.get("type") == "audio":  # nota de voz
                    background.add_task(
                        _handle_whatsapp_message, sender, "", names.get(sender, ""), msg_id, msg["audio"]["id"]
                    )
                    queued += 1
                    continue
                if msg.get("type") == "text":
                    text = msg.get("text", {}).get("body", "")
                elif msg.get("type") == "button":
                    text = msg.get("button", {}).get("text", "")
                elif msg.get("type") == "interactive":
                    inter = msg.get("interactive", {})
                    text = (inter.get("button_reply") or inter.get("list_reply") or {}).get("title", "")
                else:
                    text = ""  # audio, imagen, sticker… → respuesta amable
                background.add_task(_handle_whatsapp_message, sender, text, names.get(sender, ""), msg_id)
                queued += 1
    return {"status": "ok", "queued": queued}


class WhatsAppSimInbound(BaseModel):
    from_phone: str = Field(default="+573000000001")
    message: str = Field(..., min_length=1)
    is_owner_reply: bool = Field(default=False)


@router.post("/api/whatsapp/simulate")
def simulate_whatsapp_inbound(req: WhatsAppSimInbound):
    """Simula un WhatsApp entrante sin Meta (pruebas locales y respaldo en la demo)."""
    phone = settings.owner_whatsapp_number if req.is_owner_reply and settings.owner_whatsapp_number else req.from_phone
    reply = process_inbound("whatsapp", phone, req.message)
    return {"user_id": phone, "channel": "whatsapp", "reply": reply}


# ------------------------------------------------------------------ Telegram
def _handle_telegram(chat_id: str, text: str, name: str) -> None:
    telegram.send_typing(chat_id)
    process_inbound("telegram", chat_id, text, name)


telegram_poller = telegram.TelegramPoller(_handle_telegram)
