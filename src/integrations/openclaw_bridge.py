"""Puente de integración bidireccional con OpenClaw Gateway y CLI."""

import asyncio
import json
import shutil
import subprocess
import httpx
from fastapi import APIRouter

from src.agents.ceo_orchestrator import ceo_orchestrator
from src.analytics.conversation_logger import log_conversation
from src.config import settings
from src.schemas import OpenClawCommandRequest

router = APIRouter(prefix="/api/openclaw", tags=["OpenClaw Bridge"])


@router.get("/status")
async def openclaw_status():
    """Verifica disponibilidad local de openclaw.exe y estado del Gateway."""
    cli_path = shutil.which("openclaw")
    gateway_reachable = False
    if settings.openclaw_enabled:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                r = await client.get(f"{settings.openclaw_gateway_url}/")
                gateway_reachable = r.status_code < 500
        except Exception:
            gateway_reachable = False

    return {
        "openclaw_enabled": settings.openclaw_enabled,
        "openclaw_cli_detected": cli_path is not None,
        "openclaw_cli_path": cli_path,
        "gateway_url": settings.openclaw_gateway_url,
        "gateway_reachable": gateway_reachable,
        "mode": "LIVE_GATEWAY" if gateway_reachable else "READY_SIMULATED_BRIDGE",
    }


@router.post("/webhook")
async def openclaw_inbound(req: OpenClawCommandRequest):
    """Endpoint para que OpenClaw envíe instrucciones al CEO, Lisa o Michael."""
    prefixed = (
        req.command
        if req.target_agent == "ceo"
        else f"[Para {req.target_agent.upper()}] {req.command}"
    )
    res = ceo_orchestrator.handle_message(
        user_id=req.session_id,
        message=prefixed,
        channel="openclaw",
    )
    log_conversation(req.session_id, "openclaw", req.command, res.reply, res.delegated_agents)
    return res


def ask_openclaw_gateway_sync(prompt: str, session_id: str = "tq-ceo-office", timeout_s: float = 12.0) -> str | None:
    """Envía un turno al Gateway local de OpenClaw si está disponible."""
    cli_path = shutil.which("openclaw")
    if not (settings.openclaw_enabled and cli_path):
        return None
    try:
        proc = subprocess.run(
            [cli_path, "agent", "--session-id", session_id, "--message", prompt, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_s,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        data = json.loads(proc.stdout)
        # OpenClaw --json puede devolver reply/text/result/payloads
        if isinstance(data, dict):
            for key in ("reply", "text", "response", "message"):
                if data.get(key):
                    return str(data[key]).strip()
            payloads = data.get("payloads") or data.get("result", {}).get("payloads")
            if isinstance(payloads, list) and payloads:
                texts = [p.get("text", "") for p in payloads if isinstance(p, dict) and p.get("text")]
                if texts:
                    return "\n".join(texts).strip()
        return None
    except Exception:
        return None
