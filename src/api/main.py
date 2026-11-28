"""Aplicación principal FastAPI: API REST (/chat), WebSocket 3D (/ws/office), WhatsApp y OpenClaw."""

import os
import threading
from pathlib import Path
import edge_tts
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from src.agents.ceo_orchestrator import ceo_orchestrator
from src.analytics.conversation_logger import compute_tsne_projection, log_conversation
from src.config import ROOT_DIR, settings
from src.events import event_bus
from src.integrations.gemini_live_router import router as gemini_live_router
from src.integrations.openclaw_bridge import router as openclaw_router
from src.integrations.whatsapp_router import router as whatsapp_router
from src.rag.vector_store import knowledge_base
from src.schemas import ChatRequest, ChatResponse, HITLDecisionRequest
from src.state.office_state import office_state

app = FastAPI(
    title="Tecnoquímicas CEO Multi-Agent OS — Módulo 3",
    description="API REST productizada con LangChain, WhatsApp Webhook, OpenClaw Bridge y Oficina 3D.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(whatsapp_router)
app.include_router(openclaw_router)
app.include_router(gemini_live_router)

FRONTEND_INDEX = ROOT_DIR / "frontend" / "index.html"


@app.get("/", include_in_schema=False)
async def serve_frontend():
    if FRONTEND_INDEX.exists():
        return FileResponse(FRONTEND_INDEX)
    return JSONResponse({"message": "Frontend 3D no encontrado en frontend/index.html"}, status_code=404)


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "rag_chunks": knowledge_base.chunk_count,
        "llm_model": settings.llm_model,
        "whatsapp_mode": "SIMULATION" if settings.whatsapp_simulation_mode else "PRODUCTION",
        "email_mode": "SIMULATION" if settings.email_simulation_mode else "PRODUCTION",
        "openclaw_enabled": settings.openclaw_enabled,
    }


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    """Endpoint principal Ruta A: recibe mensaje e identificador de usuario/teléfono."""
    res = ceo_orchestrator.handle_message(
        user_id=req.user_id,
        message=req.message,
        channel=req.channel,
    )
    log_conversation(req.user_id, req.channel, req.message, res.reply, res.delegated_agents)
    return res


@app.post("/api/hitl/resolve", response_model=ChatResponse)
async def resolve_hitl_endpoint(req: HITLDecisionRequest):
    """Resuelve una interrupción Human-in-the-Loop (respuesta del dueño por WhatsApp o UI)."""
    return ceo_orchestrator.resolve_hitl(
        user_id=req.user_id,
        decision=req.decision,
        human_message=req.human_message,
    )


@app.get("/api/office/logs")
async def get_office_logs():
    """Devuelve bitácora de WhatsApps, correos, informes de Michael y alertas HITL."""
    return event_bus.snapshot_logs()


@app.get("/api/office/state")
async def get_office_state():
    """Devuelve el estado persistente de la oficina 3D (pisos, material de piso y agentes contratados)."""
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
    """Sintetiza voz neuronal diferenciada por agente (CEO JARVIS, Lisa mujer, Michael hombre)."""
    profile = AGENT_VOICES.get(req.agent, AGENT_VOICES["ceo"])
    try:
        comm = edge_tts.Communicate(
            req.text,
            voice=profile["voice"],
            rate=profile["rate"],
            pitch=profile["pitch"],
        )
        audio_chunks = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio_chunks.extend(chunk["data"])
        return Response(content=bytes(audio_chunks), media_type="audio/mpeg")
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)


@app.get("/api/analytics/tsne")
async def get_tsne_analytics():
    """Proyección t-SNE en tiempo real de las conversaciones registradas."""
    return compute_tsne_projection()


@app.post("/api/system/shutdown")
async def shutdown_service():
    """Apaga limpiamente el servidor FastAPI/Uvicorn desde la interfaz 3D."""
    threading.Timer(0.35, lambda: os._exit(0)).start()
    return {"status": "shutting_down", "message": "Servicio apagado correctamente."}


@app.websocket("/ws/office")
async def office_websocket(websocket: WebSocket):
    """Stream en tiempo real para animar la oficina 3D (pensamiento, caminatas, reportes, llamadas)."""
    await event_bus.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        event_bus.disconnect(websocket)
