"""Herramientas del CEO: Consulta RAG Auditada y Escalación/Llamada por WhatsApp al Dueño Humano."""

from datetime import datetime, timezone
from langchain_core.tools import tool

from src.config import settings
from src.events import event_bus
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, EscalateToHumanInput, QueryKnowledgeBaseInput


@tool(args_schema=QueryKnowledgeBaseInput)
def query_corporate_knowledge(query: str) -> str:
    """CEO: Consulta la base de conocimiento auditada de Tecnoquímicas S.A. para verificar hechos."""
    docs = knowledge_base.search(query, k=4)
    if not docs:
        return "No encontré información sobre ese tema en la base documental auditada de Tecnoquímicas S.A."
    joined = "\n\n---\n\n".join(d.page_content for d in docs)
    return f"Información auditada de Tecnoquímicas S.A.:\n{joined}"


@tool(args_schema=EscalateToHumanInput)
def escalate_to_human_whatsapp(
    reason: str,
    alleged_claim: str = "",
    urgency: str = "alta",
) -> str:
    """CEO: Llama y envía alerta por WhatsApp al dueño humano cuando alguien dice algo falso o se requiere aprobación crítica."""
    is_sim = settings.whatsapp_simulation_mode or not (
        settings.whatsapp_api_token and settings.whatsapp_phone_number_id
    )
    mode = "SIMULATED_WHATSAPP_CALL" if is_sim else "PRODUCTION_WHATSAPP_ALERT"

    alert_msg = (
        f"🚨 [LLAMADA DE ALERTA DEL CEO - URGENCIA {urgency.upper()}]\n"
        f"Motivo: {reason}\n"
        + (f"Afirmación detectada: '{alleged_claim}'\n" if alleged_claim else "")
        + "Por favor responde por este WhatsApp o en la consola 3D para darme instrucciones."
    )

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "to": settings.owner_whatsapp_number,
        "body": alert_msg,
        "purpose": "ceo_human_escalation",
        "urgency": urgency,
        "mode": mode,
        "status": "ringing_simulated" if is_sim else "sent_live",
    }
    event_bus.record_whatsapp(record)
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="ceo",
            action="call_owner_whatsapp",
            detail=f"El CEO está llamando al dueño por WhatsApp ({settings.owner_whatsapp_number}): {reason}",
            payload=record,
        )
    )

    return (
        f"[CEO -> Dueño Humano] He iniciado una llamada/alerta por WhatsApp ({mode}) al número "
        f"{settings.owner_whatsapp_number}. Motivo: {reason}. "
        f"Quedo en espera de tu confirmación o instrucción directa."
    )
