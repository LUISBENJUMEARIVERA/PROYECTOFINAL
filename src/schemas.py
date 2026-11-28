"""Esquemas Pydantic estrictos para Structured Tool Calling y API REST."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


# ==============================================================================
# 1. ESQUEMAS DE HERRAMIENTAS (FUNCTION CALLING ESTRICTO)
# ==============================================================================

class QueryKnowledgeBaseInput(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        description="Pregunta o términos clave para consultar en la base de conocimiento auditada de Tecnoquímicas S.A.",
    )


class SendWhatsAppInput(BaseModel):
    recipient_phone: str = Field(
        ...,
        pattern=r"^\+?\d{8,15}$",
        description="Número de teléfono destino con código de país, solo dígitos (ej. +573001234567).",
    )
    message_body: str = Field(
        ...,
        min_length=2,
        description="Contenido claro y profesional del mensaje de WhatsApp a enviar.",
    )
    purpose: str = Field(
        default="comunicacion_corporativa",
        description="Propósito del mensaje (ej. seguimiento, respuesta_cliente, alerta).",
    )


class SendEmailInput(BaseModel):
    recipient_email: str = Field(
        ...,
        pattern=r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$",
        description="Dirección de correo electrónico del destinatario (ej. compras@cliente.com).",
    )
    subject: str = Field(
        ...,
        min_length=2,
        description="Asunto del correo electrónico.",
    )
    body: str = Field(
        ...,
        min_length=5,
        description="Cuerpo completo del correo electrónico.",
    )


class ScrapeCompetitorInput(BaseModel):
    competitor_name: str = Field(
        ...,
        description="Nombre de la empresa competidora (ej. Genfar, Lafrancol, Abbott, Tecnoquímicas).",
    )
    target_url: str = Field(
        ...,
        description="URL pública del sitio web del competidor para realizar web scraping.",
    )
    focus_topic: str = Field(
        default="portafolio y precios",
        description="Tema específico a extraer (ej. medicamentos, expansión, certificaciones).",
    )


class CompetitorReportInput(BaseModel):
    competitor_name: str = Field(..., description="Nombre del competidor analizado.")
    raw_findings: str = Field(..., description="Hallazgos crudos obtenidos del web scraping.")
    tq_comparison_points: str = Field(
        default="Portafolio, cobertura regional y certificaciones Invima/FDA",
        description="Ejes de comparación frente a Tecnoquímicas S.A.",
    )


class EscalateToHumanInput(BaseModel):
    reason: str = Field(
        ...,
        description="Motivo exacto por el cual el CEO necesita contactar al dueño humano (ej. afirmación falsa detectada, decisión estratégica crítica).",
    )
    alleged_claim: str = Field(
        default="",
        description="Lo que el usuario o interlocutor afirmó y que contradice la base auditada o requiere validación.",
    )
    urgency: Literal["media", "alta", "critica"] = Field(
        default="alta",
        description="Nivel de urgencia de la llamada/mensaje por WhatsApp al dueño.",
    )


class HireAgentInput(BaseModel):
    name: str = Field(..., description="Nombre único del nuevo agente especializado.")
    role: str = Field(..., description="Rol o especialidad del agente (ej. Diseñador de Interiores 3D, Agente de Construcción).")
    department: str = Field(default="Operaciones Especiales", description="Departamento o área asignada.")
    system_prompt: str = Field(..., description="Prompt inicial que define las funciones y reglas del agente.")
    tools: list[str] = Field(
        default_factory=list,
        description="Herramientas habilitadas para el agente (ej. canva, gmail, calendar, scene_3d, construction, whatsapp).",
    )
    floor: int = Field(default=1, ge=1, description="Piso donde se ubicará su cubículo.")


class HireDepartmentInput(BaseModel):
    department_name: str = Field(..., description="Nombre del departamento completo a contratar (ej. Community Management).")
    create_new_floor: bool = Field(default=True, description="Si debe construir un nuevo piso con ascensor animado.")
    members: list[dict] = Field(
        default_factory=list,
        description="Lista opcional de miembros con name, role, system_prompt y tools.",
    )


class UpdateEnvironmentInput(BaseModel):
    floor_style: Literal["cyber_grid", "porcelanato", "marmol", "madera"] = Field(
        default="porcelanato",
        description="Material visual del piso de la oficina 3D.",
    )
    ambient_accent: str = Field(default="#00E5BC", description="Color hexadecimal de acento luminoso.")
    wall_style: Literal["glass", "minimal", "neon"] = Field(default="glass")


class AddFloorInput(BaseModel):
    floor_name: str = Field(default="Piso 2 — Nuevo Departamento", description="Nombre del nuevo piso a construir.")


class InstagramPostInput(BaseModel):
    headline: str = Field(..., min_length=3, max_length=90, description="Titular corto para la imagen del post (máx. ~12 palabras).")
    caption: str = Field(..., min_length=10, max_length=1900, description="Texto del post con emojis moderados y 3–5 hashtags.")
    image_url: str = Field(
        default="",
        pattern=r"^(https://\S+)?$",
        description="URL pública HTTPS de una imagen JPG. Déjalo vacío para que Lisa diseñe una tarjeta con el titular.",
    )


class OfficeAgentInput(BaseModel):
    agent_name: Literal["lisa", "michael", "daniel"] = Field(
        ...,
        description="Agente de la oficina: lisa (comunicaciones), michael (competencia) o daniel (contrataciones).",
    )


# ==============================================================================
# 2. ESQUEMAS DE API REST Y EVENTOS 3D EN TIEMPO REAL
# ==============================================================================

class AgentVisualEvent(BaseModel):
    agent: str
    action: Literal[
        "thinking_start",
        "thinking_end",
        "walk_to_ceo",
        "deliver_report",
        "walk_to_cubicle",
        "send_whatsapp",
        "send_email",
        "scrape_web",
        "call_owner_whatsapp",
        "spawn_agent",
        "add_floor_elevator",
        "update_environment",
        "stay_at_ceo",
        "ceo_walk_to_cubicle",
        "open_agent_screen",
        "trace",
        "hitl_request",
        "hitl_resolved",
        "capture_snapshot",
    ]
    detail: str = ""
    payload: dict = Field(default_factory=dict)


class ChatRequest(BaseModel):
    user_id: str = Field(
        default="ceo-local-user",
        description="Identificador único de sesión (número de WhatsApp, usuario web o ID de OpenClaw).",
    )
    message: str = Field(..., min_length=1, description="Instrucción o mensaje para el CEO.")
    channel: Literal["web_3d", "whatsapp", "openclaw", "api"] = Field(default="web_3d")


class ToolCallTrace(BaseModel):
    """Una llamada a herramienta decidida por el LLM (Function Calling) y su resultado."""

    name: str
    args: dict = Field(default_factory=dict)
    result_preview: str = ""
    status: Literal["ok", "error", "pending_approval", "rejected"] = "ok"


class ChatResponse(BaseModel):
    user_id: str
    channel: str
    reply: str
    thinking_mode_used: bool = True
    delegated_agents: list[str] = Field(default_factory=list)
    events: list[AgentVisualEvent] = Field(default_factory=list)
    hitl_required: bool = False
    hitl_reason: Optional[str] = None
    hitl_code: Optional[str] = None
    whatsapp_call_triggered: bool = False
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    model: str = ""
    engine: Literal["langchain_agent", "degraded_fallback"] = "langchain_agent"
    latency_ms: int = 0


class HITLDecisionRequest(BaseModel):
    user_id: str = Field(
        default="",
        description="ID de sesión (thread) donde ocurrió la pausa HITL. Opcional si se envía `code`.",
    )
    code: str = Field(default="", description="Código corto de la aprobación (ej. A7K2).")
    decision: Literal["approve", "reject", "respond"] = Field(default="approve")
    human_message: str = Field(
        default="",
        description="Comentario del dueño humano (motivo del rechazo o indicación adicional).",
    )


class OpenClawCommandRequest(BaseModel):
    session_id: str = Field(default="openclaw-cli")
    command: str = Field(..., min_length=1)
    target_agent: Literal["ceo", "lisa", "michael"] = Field(default="ceo")
