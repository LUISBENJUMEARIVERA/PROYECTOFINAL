"""Aplicación FastAPI: el agente como servicio web (productización — Ruta A, punto 2).

Endpoints principales
  POST /chat                 {user_id, message, channel} → respuesta JSON del agente
  GET/POST /webhook/whatsapp WhatsApp Cloud API (ver src/channels/router.py)
  POST /api/hitl/resolve     el dueño aprueba/rechaza un envío pausado
  GET  /api/hitl/pending     aprobaciones pendientes
  GET  /health               estado de cada componente (LLM, memoria, canales, RAG)
  GET  /                     oficina 3D
  GET  /consola              consola "tras bambalinas" (traza en vivo para la sustentación)
  WS   /ws/office            eventos en tiempo real
"""

import asyncio
import os
import re
import threading
from contextlib import asynccontextmanager

import edge_tts
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from src.agents.approvals import approvals
from src.agents.ceo_orchestrator import ceo_orchestrator
from src.analytics.conversation_logger import compute_tsne_projection
from src.channels.router import router as channels_router
from src.channels.router import telegram_poller
from src.config import ROOT_DIR, settings
from src.events import event_bus
from src.integrations.gemini_live_router import router as gemini_live_router
from src.integrations.openclaw_bridge import router as openclaw_router
from src.observability import log_info, log_warn
from src.rag.vector_store import knowledge_base
from src.schemas import ChatRequest, ChatResponse, HITLDecisionRequest
from src.state.office_state import office_state


def _status() -> dict:
    return {
        "llm": settings.llm_model if ceo_orchestrator.ready else "MODO CONTINGENCIA (sin LLM)",
        "memory": ceo_orchestrator.checkpointer_kind,
        "rag_chunks": knowledge_base.chunk_count,
        "embeddings": knowledge_base.embeddings_name,
        "whatsapp": "LIVE (Meta Cloud API)" if settings.whatsapp_live else "SIMULACIÓN",
        "whatsapp_signature_check": bool(settings.whatsapp_app_secret),
        "telegram": f"LIVE @{telegram_poller.bot_username}" if telegram_poller.bot_username else "apagado",
        "instagram": f"@{settings.instagram_account_id}" if settings.instagram_account_id else "apagado",
        "owner_channels": [c for c, v in (("whatsapp", settings.owner_whatsapp_number), ("telegram", settings.owner_telegram_chat_id)) if v],
        "pending_approvals": len(approvals),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    event_bus.bind_loop(asyncio.get_running_loop())
    telegram_poller.start()
    from src.channels.webhook_sync import start_watchdog

    watchdog = start_watchdog()  # mantiene el webhook de Meta apuntando al túnel actual
    st = _status()
    bar = "═" * 64
    log_info(bar)
    log_info("  TECNOQUÍMICAS · CEO VIRTUAL MULTI-AGENTE (Ruta A)")
    for k, v in st.items():
        log_info(f"  {k:<26}{v}")
    log_info(bar)
    if settings.whatsapp_live and not settings.whatsapp_app_secret:
        log_warn("WHATSAPP_APP_SECRET vacío: no se valida la firma de los webhooks de Meta.")
    yield
    telegram_poller.stop()
    if watchdog:
        watchdog.set()


app = FastAPI(
    title="Tecnoquímicas · CEO Virtual Multi-Agente — Módulo 3",
    description="Agente LangChain (Function Calling + RAG + Human-in-the-Loop + PostgresSaver) expuesto como API REST, "
    "integrado con WhatsApp Cloud API y Telegram.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(channels_router)
app.include_router(openclaw_router)
app.include_router(gemini_live_router)

FRONTEND = ROOT_DIR / "frontend"


@app.get("/", include_in_schema=False)
async def serve_frontend():
    return FileResponse(FRONTEND / "index.html")


@app.get("/consola", include_in_schema=False)
async def serve_console():
    return FileResponse(FRONTEND / "consola.html")


@app.get("/media/{name}", include_in_schema=False)
async def serve_media(name: str):
    """Imágenes que Lisa genera para Instagram (Meta las descarga por el túnel público)."""
    if not re.fullmatch(r"[a-f0-9]{12}\.jpg", name):
        raise HTTPException(status_code=404)
    path = settings.runtime_dir / "media" / name
    if not path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg")


class SnapshotUpload(BaseModel):
    id: str = Field(..., max_length=20)
    data_url: str = Field(..., max_length=8_000_000)


@app.post("/api/office/snapshot", include_in_schema=False)
async def upload_snapshot(req: SnapshotUpload, request: Request):
    """La pestaña de la oficina 3D sube aquí la captura pedida por la herramienta send_office_photo."""
    if any(h in request.headers for h in ("cf-connecting-ip", "x-forwarded-for")):
        raise HTTPException(status_code=403)  # solo el navegador local puede subir capturas
    from src.tools.office_photo import receive_snapshot

    return {"ok": receive_snapshot(req.id, req.data_url)}


@app.get("/health")
async def health_check():
    return {"status": "ok" if ceo_orchestrator.ready else "degraded", **_status()}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    """Endpoint principal: mensaje + identificador (teléfono/usuario) → respuesta JSON.

    El `user_id` se usa como thread_id de PostgresSaver, así cada persona tiene su propia memoria.
    Es `def` (no `async`): FastAPI lo ejecuta en un hilo y no bloquea a otros usuarios.
    """
    return ceo_orchestrator.handle_message(user_id=req.user_id, message=req.message, channel=req.channel)


@app.get("/api/hitl/pending")
async def pending_approvals():
    return approvals.as_dict()


@app.post("/api/hitl/resolve", response_model=ChatResponse)
def resolve_hitl_endpoint(req: HITLDecisionRequest):
    """Aprobación desde la consola web (alternativa a responder por WhatsApp/Telegram)."""
    thread_id = f"web_3d:{req.user_id}" if req.user_id and ":" not in req.user_id else req.user_id
    return ceo_orchestrator.resolve_hitl(
        code=req.code, decision=req.decision, human_message=req.human_message, thread_id=thread_id
    )


@app.get("/api/office/logs")
async def get_office_logs():
    return event_bus.snapshot_logs()


@app.get("/api/office/state")
async def get_office_state():
    return office_state.get_snapshot()


AGENT_VOICES = {
    "ceo": {"voice": "es-ES-AlvaroNeural", "rate": "+4%", "pitch": "-5Hz"},
    "lisa": {"voice": "es-CO-SalomeNeural", "rate": "+5%", "pitch": "+2Hz"},
    "michael": {"voice": "es-CO-GonzaloNeural", "rate": "+6%", "pitch": "+0Hz"},
    "daniel": {"voice": "es-MX-JorgeNeural", "rate": "+5%", "pitch": "+0Hz"},
}


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=800)
    agent: str = Field(default="ceo")


@app.post("/api/tts")
async def synthesize_agent_voice(req: TTSRequest):
    """Voz neuronal diferenciada por agente para la oficina 3D."""
    profile = AGENT_VOICES.get(req.agent, AGENT_VOICES["ceo"])
    try:
        comm = edge_tts.Communicate(req.text, voice=profile["voice"], rate=profile["rate"], pitch=profile["pitch"])
        audio = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        return Response(content=bytes(audio), media_type="audio/mpeg")
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": str(exc)}, status_code=503)


@app.get("/api/analytics/tsne")
def get_tsne_analytics():
    """Proyección t-SNE + clústeres de las conversaciones registradas."""
    return compute_tsne_projection()


@app.post("/api/system/shutdown", include_in_schema=False)
async def shutdown_service(request: Request):
    """Apaga el servidor desde la oficina 3D. Solo desde el propio equipo, nunca a través del túnel público."""
    proxied = any(h in request.headers for h in ("cf-connecting-ip", "x-forwarded-for", "ngrok-trace-id"))
    if proxied or (request.client and request.client.host not in ("127.0.0.1", "::1", "localhost")):
        raise HTTPException(status_code=403, detail="Solo disponible desde el equipo local.")
    threading.Timer(0.35, lambda: os._exit(0)).start()
    return {"status": "shutting_down"}


@app.websocket("/ws/office")
async def office_websocket(websocket: WebSocket):
    await event_bus.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        event_bus.disconnect(websocket)
