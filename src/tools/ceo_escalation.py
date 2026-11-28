"""Herramientas del CEO: consulta RAG auditada y escalación al dueño humano.

Cada herramienta tiene un esquema Pydantic estricto (`args_schema`): el LLM está
obligado a producir un JSON válido con esos campos para poder invocarla.
"""

from datetime import datetime, timezone

from langchain_core.tools import tool

from src.channels.delivery import notify_owner, owner_channels
from src.events import event_bus
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, EscalateToHumanInput, QueryKnowledgeBaseInput


@tool(args_schema=QueryKnowledgeBaseInput)
def query_corporate_knowledge(query: str) -> str:
    """Busca en la base documental AUDITADA de Tecnoquímicas S.A. (TQ): historia, plantas y sedes,
    marcas y portafolio, canales de atención, FAQs, talento y sostenibilidad. Úsala SIEMPRE antes de
    afirmar cualquier dato de la empresa. Devuelve fragmentos con su fuente (URL)."""
    try:
        docs = knowledge_base.search(query, k=4)
    except Exception as exc:  # noqa: BLE001 — p. ej. cuota de embeddings agotada
        return (
            f"ERROR_HERRAMIENTA: la base documental no respondió ({type(exc).__name__}). "
            "Dile al usuario con amabilidad que en este momento no pudiste verificar el dato "
            "y ofrécele la línea gratuita 018000 523339."
        )
    if not docs:
        return "SIN_RESULTADOS: no hay información sobre ese tema en la base auditada de Tecnoquímicas S.A."
    blocks = [
        f"[Fuente {i}: {d.metadata.get('section', 'TQ')} — {d.metadata.get('source', '')}]\n{d.page_content}"
        for i, d in enumerate(docs, 1)
    ]
    return "Fragmentos auditados de Tecnoquímicas S.A.:\n\n" + "\n\n---\n\n".join(blocks)


@tool(args_schema=EscalateToHumanInput)
def escalate_to_human_whatsapp(reason: str, alleged_claim: str = "", urgency: str = "alta") -> str:
    """Alerta de inmediato al DUEÑO humano por WhatsApp/Telegram. Úsala cuando alguien afirme algo
    falso o grave sobre TQ (quiebra, cierre, sanciones, falta de registro Invima), haya una queja seria,
    una emergencia de salud con un producto, o una decisión que el bot no debe tomar solo."""
    alert_msg = (
        f"🚨 *ALERTA DEL CEO VIRTUAL — urgencia {urgency.upper()}*\n"
        f"Motivo: {reason}\n"
        + (f"Lo que dijeron: \"{alleged_claim}\"\n" if alleged_claim else "")
        + "Responde a este chat si quieres darme una instrucción."
    )
    deliveries = notify_owner(alert_msg) if owner_channels() else []
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "body": alert_msg,
        "purpose": "ceo_human_escalation",
        "urgency": urgency,
        "deliveries": deliveries,
    }
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="ceo",
            action="call_owner_whatsapp",
            detail=f"El CEO alerta al dueño ({urgency}): {reason}",
            payload=record,
        )
    )
    delivered = [d["channel"] for d in deliveries if d.get("status") in ("sent_live", "sent_simulated")]
    if not delivered:
        return (
            "ALERTA_REGISTRADA: no hay canal del dueño configurado, pero la alerta quedó en la bitácora. "
            "Informa al usuario que el caso fue escalado al equipo directivo."
        )
    return (
        f"ALERTA_ENVIADA al dueño por {', '.join(delivered)}. "
        "Informa al usuario que el caso fue escalado a la dirección y que la información oficial "
        "de TQ es la de la base auditada."
    )
