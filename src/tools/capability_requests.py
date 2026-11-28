"""Herramienta: solicitar una capacidad nueva al equipo de desarrollo.

Cuando un usuario pide algo que ninguna herramienta puede hacer (p. ej. "agenda una cita en mi
calendario" o "genera la factura"), el agente NO improvisa ni inventa: registra una solicitud
de desarrollo y avisa al dueño por Telegram/WhatsApp. El dueño la lleva a su asistente de
programación (Claude Code), que implementa la nueva herramienta. Es el ciclo de mejora continua
humano–IA: el sistema detecta sus propios vacíos, igual que el análisis t-SNE.
"""

import json
import uuid
from datetime import datetime, timezone

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.channels.delivery import notify_owner, owner_channels
from src.config import settings
from src.events import event_bus
from src.schemas import AgentVisualEvent
from src.events import current_requester

REQUESTS_PATH = settings.runtime_dir / "capability_requests.jsonl"


class CapabilityRequestInput(BaseModel):
    capability: str = Field(..., min_length=5, max_length=200, description="Qué herramienta o función nueva haría falta.")
    user_need: str = Field(..., min_length=5, max_length=500, description="Qué pidió exactamente el usuario y para qué.")
    priority: str = Field(default="media", pattern="^(baja|media|alta)$", description="baja, media o alta.")


@tool(args_schema=CapabilityRequestInput)
def request_new_capability(capability: str, user_need: str, priority: str = "media") -> str:
    """Úsala cuando el usuario pida algo que NINGUNA de tus herramientas puede hacer (agendar en un
    calendario, consultar inventario o precios en vivo, generar facturas, etc.). Registra una solicitud
    de desarrollo y avisa al equipo. Nunca finjas haber hecho la tarea."""
    req_id = uuid.uuid4().hex[:6].upper()
    record = {
        "id": req_id,
        "ts": datetime.now(timezone.utc).isoformat(),
        "capability": capability,
        "user_need": user_need,
        "priority": priority,
        "status": "pendiente",
        **(current_requester.get() or {}),  # canal y usuario que lo pidió, para responderle después
    }
    REQUESTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REQUESTS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    event_bus.emit_sync(
        AgentVisualEvent(agent="daniel", action="walk_to_ceo", detail=f"Daniel registra la solicitud de desarrollo {req_id}.")
    )
    if owner_channels():
        notify_owner(
            f"🛠️ *Solicitud de nueva capacidad* — {req_id} (prioridad {priority})\n"
            f"Qué falta: {capability}\nQué pidió el usuario: {user_need}\n\n"
            f"Responde *CREAR {req_id}* y la IA constructora escribirá, inspeccionará y cargará la herramienta en caliente."
        )
    return (
        f"SOLICITUD_REGISTRADA {req_id}: la tarea NO se realizó porque aún no existe esa capacidad. "
        "Explícale al usuario con honestidad que todavía no puedes hacerlo, que ya quedó registrada para el "
        "equipo de desarrollo y ofrécele lo que sí puedes hacer ahora."
    )
