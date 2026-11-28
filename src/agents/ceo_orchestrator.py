"""Orquestador del CEO virtual de Tecnoquímicas S.A. — Ruta A (LangChain 1.x).

Evolución frente al Módulo 2: allí un "enrutador" decidía la herramienta según texto
libre / palabras clave. Aquí el LLM decide con **Function Calling**: cada herramienta
expone un esquema Pydantic (JSON Schema) y el modelo debe devolver un JSON válido que
la invoque con los parámetros correctos.

Componentes exigidos por la rúbrica y dónde están:
  * `init_chat_model`              → `_build_model()`
  * `create_agent`                 → `CEOOrchestrator._build_agent()`
  * `HumanInTheLoopMiddleware`     → pausa antes de enviar WhatsApp/correo a terceros
  * `dynamic_prompt`               → `ceo_dynamic_prompt()` inyecta el contexto RAG
  * `RecursiveCharacterTextSplitter` + `langchain_core.vectorstores` → `src/rag/vector_store.py`
  * `PostgresSaver`                → `build_checkpointer()`; memoria por número/usuario (thread_id)
  * Esquemas Pydantic              → `src/schemas.py` (args_schema de cada herramienta)
  * Gestión de errores             → herramientas devuelven `ERROR_HERRAMIENTA` + reintentos y
                                     modelo de respaldo con middlewares; modo contingencia sin LLM.
"""

import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelFallbackMiddleware,
    ModelRequest,
    ModelRetryMiddleware,
    SummarizationMiddleware,
    ToolCallLimitMiddleware,
    dynamic_prompt,
)
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from src.agents.approvals import PendingApproval, approvals
from src.analytics.conversation_logger import log_turn
from src.channels.delivery import deliver, notify_owner, owner_channels
from src.config import settings
from src.events import current_requester, event_bus
from src.observability import (
    log_hitl,
    log_inbound,
    log_info,
    log_llm_answer,
    log_llm_decision,
    log_outbound,
    log_tool_result,
    log_warn,
)
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, ChatResponse, ToolCallTrace
from src.tools.ceo_escalation import escalate_to_human_whatsapp, query_corporate_knowledge
from src.tools.daniel_hr import (
    add_office_floor_and_elevator,
    hire_department_team,
    hire_specialized_agent,
    update_office_environment,
)
from src.tools.lisa_comms import send_email_message, send_whatsapp_message
from src.tools.lisa_social import publish_instagram_post
from src.tools.capability_requests import request_new_capability
from src.tools.office_photo import send_office_photo
from src.tools.creative_studio import create_marketing_image, create_promo_video
from src.tools.michael_scraper import generate_competitor_report, scrape_competitor_website
from src.tools.office_tools import send_agents_to_work, show_agent_screen, summon_agent_to_ceo

# Herramientas expuestas al LLM. Cada una tiene un args_schema Pydantic estricto.
CEO_TOOLS = [
    query_corporate_knowledge,
    escalate_to_human_whatsapp,
    send_whatsapp_message,
    send_email_message,
    publish_instagram_post,
    create_marketing_image,
    create_promo_video,
    scrape_competitor_website,
    generate_competitor_report,
    summon_agent_to_ceo,
    send_agents_to_work,
    show_agent_screen,
    send_office_photo,
    hire_specialized_agent,
    hire_department_team,
    update_office_environment,
    add_office_floor_and_elevator,
    request_new_capability,
]

# Acciones externas en nombre de la empresa → requieren aprobación humana.
HITL_TOOLS = {
    "send_whatsapp_message": "Lisa quiere enviar un WhatsApp a un tercero en nombre de TQ.",
    "send_email_message": "Lisa quiere enviar un correo a un tercero en nombre de TQ.",
    "publish_instagram_post": "Lisa quiere publicar un post PÚBLICO en Instagram.",
}

# Qué agente de la oficina representa cada herramienta (para la animación 3D).
TOOL_OWNER = {
    "send_whatsapp_message": "lisa",
    "send_email_message": "lisa",
    "publish_instagram_post": "lisa",
    "create_marketing_image": "lisa",
    "create_promo_video": "lisa",
    "scrape_competitor_website": "michael",
    "generate_competitor_report": "michael",
    "hire_specialized_agent": "daniel",
    "hire_department_team": "daniel",
    "add_office_floor_and_elevator": "daniel",
}

CHANNEL_STYLE = {
    "whatsapp": "Estás respondiendo por WhatsApp: máximo ~120 palabras, párrafos cortos, *negrita* con un "
    "asterisco, viñetas con •. Sin tablas ni encabezados #.",
    "telegram": "Estás respondiendo por Telegram: máximo ~120 palabras, *negrita* con un asterisco, viñetas con •. "
    "Sin tablas ni encabezados #.",
    "web_3d": "Estás en la consola de la oficina 3D: tu respuesta también se leerá en voz alta, así que sé breve "
    "(2–4 oraciones) y natural.",
}

SYSTEM_RULES = """Eres el CEO virtual de Tecnoquímicas S.A. (TQ), farmacéutica colombiana con casa matriz en Cali, Valle del Cauca.
Atiendes a clientes, distribuidores, aliados y directivos, y diriges a tu equipo de agentes:
• Lisa (Comunicaciones): send_whatsapp_message, send_email_message, publish_instagram_post — envíos a TERCEROS y posts
  públicos, requieren aprobación del dueño. Además diseña imágenes (create_marketing_image) y produce reels
  (create_promo_video) con IA; ambos le llegan al usuario por su chat.
• Michael (Inteligencia competitiva): scrape_competitor_website → generate_competitor_report.
• Daniel (Contrataciones y oficina 3D): hire_specialized_agent, hire_department_team, update_office_environment, add_office_floor_and_elevator.

REGLAS (obligatorias):
1. Para CUALQUIER dato de TQ (marcas, plantas, sedes, historia, FAQs, contacto) llama primero a query_corporate_knowledge.
   Responde SOLO con lo que digan los fragmentos. Si no está, dilo con honestidad ("No tengo ese dato verificado")
   y ofrece la línea gratuita 018000 523339. Nunca inventes cifras, precios, fechas ni nombres.
2. Si alguien afirma algo falso o grave de TQ (quiebra, cierre, sanciones, falta de Invima, producto peligroso),
   verifica con query_corporate_knowledge y llama a escalate_to_human_whatsapp. Contradice SOLO con hechos que estén
   literalmente en los fragmentos; si un punto concreto (p. ej. registros Invima) no aparece, NO lo afirmes: di que
   no tienes ese dato verificado y que la dirección ya fue alertada para confirmarlo.
   NO escales quejas comerciales leves (demoras, mala atención de un vendedor) ni preguntas que la base ya responde:
   en esos casos discúlpate, da el canal oficial (018000 523339 / serviciosalconsumidor@tqgrupo.com) y ofrece ayuda.
   Escala solo lo grave: rumores legales o financieros, riesgos de salud con un producto, amenazas o prensa.
3. Si una herramienta devuelve ERROR_HERRAMIENTA o SIN_RESULTADOS, discúlpate con amabilidad, explica qué no
   pudiste hacer y ofrece una alternativa (ej. "En este momento no pude verificar eso, pero puedo ayudarte con…").
4. No uses send_whatsapp_message para responderle a la persona con la que hablas: tu respuesta ya le llega sola.
5. Si el usuario pide enviar algo y faltan datos (destinatario, contenido), pregúntalos antes de llamar la herramienta.
6. Si piden una tarea legítima de negocio que ninguna herramienta cubre (agendar citas, inventario o precios en vivo,
   facturas…), NO la finjas: llama a request_new_capability y explica con honestidad que quedó registrada.
7. Temas ajenos a TQ: responde en una frase amable y redirige a cómo puedes ayudar con TQ. No des consejo médico:
   recomienda consultar a un profesional de la salud.
8. Responde siempre en español, con tono ejecutivo, cálido y conciso. Recuerda lo que el usuario dijo antes en
   esta conversación (nombre, empresa, pedido) y úsalo."""


@dataclass
class CEOContext:
    """Contexto de ejecución inmutable por invocación (llega a los middlewares vía runtime.context)."""

    channel: str = "web_3d"
    user_name: str = ""


@dynamic_prompt
def ceo_dynamic_prompt(request: ModelRequest) -> str:
    """Construye el system prompt en cada llamada al modelo con contexto RAG del último mensaje."""
    ctx: CEOContext | None = getattr(request.runtime, "context", None)
    channel = ctx.channel if ctx else "web_3d"
    user_name = ctx.user_name if ctx else ""

    last_human = next((m for m in reversed(request.messages) if isinstance(m, HumanMessage)), None)
    query = str(last_human.content) if last_human else ""
    try:
        docs = knowledge_base.search(query, k=3) if query else []
    except Exception:  # noqa: BLE001
        docs = []
    rag = "\n".join(
        f"- ({d.metadata.get('section', 'TQ')}) {d.page_content[:350]}" for d in docs
    ) or "- (sin fragmentos para este mensaje)"

    now = datetime.now(ZoneInfo("America/Bogota")).strftime("%A %d/%m/%Y %H:%M")
    who = f"La persona se llama {user_name}. " if user_name else ""
    return (
        f"{SYSTEM_RULES}\n\nFecha y hora en Cali: {now}. Canal: {channel}. {who}\n"
        f"{CHANNEL_STYLE.get(channel, CHANNEL_STYLE['whatsapp'])}\n\n"
        f"Contexto auditado posiblemente relevante (verifícalo con query_corporate_knowledge si lo usas):\n{rag}"
    )


def _build_model(spec: str) -> Any:
    """`init_chat_model` con las credenciales del proveedor indicado en `spec`."""
    provider = spec.split(":", 1)[0]
    # Timeout corto: si el proveedor se cuelga, es mejor pasar rápido al modelo de respaldo
    # (el análisis t-SNE mostró turnos de >30 s por esperas largas antes del fallback).
    kwargs: dict[str, Any] = {"temperature": settings.llm_temperature, "timeout": 20}
    if provider == "google_genai":
        kwargs["google_api_key"] = settings.google_key
    elif provider == "openai":
        kwargs["api_key"] = settings.openai_api_key
    elif provider == "ollama":
        kwargs.pop("timeout")
        kwargs["base_url"] = settings.ollama_base_url
    return init_chat_model(spec, **kwargs)


def build_checkpointer() -> tuple[Any, str]:
    """PostgresSaver sobre un pool de conexiones; si no hay base de datos, MemorySaver (avisa)."""
    if settings.database_url:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            pool = ConnectionPool(
                conninfo=settings.database_url,
                min_size=1,
                max_size=8,
                # Neon/Supabase suspenden conexiones inactivas: el pool las revisa antes de usarlas.
                check=ConnectionPool.check_connection,
                kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
                open=True,
                timeout=15,
            )
            saver = PostgresSaver(pool)
            saver.setup()  # crea las tablas de checkpoints si no existen
            return saver, "PostgresSaver"
        except Exception as exc:  # noqa: BLE001
            log_warn(f"PostgreSQL no disponible ({type(exc).__name__}: {exc}); uso MemorySaver.")
    else:
        log_warn("DATABASE_URL vacío: la memoria se pierde al reiniciar (MemorySaver).")
    return MemorySaver(), "MemorySaver"


def _text(msg: Any) -> str:
    """Texto plano de un mensaje (Gemini puede devolver contenido en bloques)."""
    text = getattr(msg, "text", None)  # en langchain-core 1.x es una propiedad (str)
    if isinstance(text, str) and text:
        return str(text).strip()
    content = getattr(msg, "content", "")
    if isinstance(content, list):
        return " ".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content).strip()
    return str(content).strip()


class CEOOrchestrator:
    def __init__(self) -> None:
        self.checkpointer, self.checkpointer_kind = build_checkpointer()
        self.model_name = settings.llm_model.split(":", 1)[-1]
        self._agent: Any = None
        self._thread_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        # Herramientas que el agente aprendió en sesiones anteriores (auto-extensión).
        from src.agents.self_extend import load_generated_tools

        CEO_TOOLS.extend(load_generated_tools({t.name for t in CEO_TOOLS}))
        self._build_agent()

    @staticmethod
    def _agent_tools() -> list[Any]:
        return list(CEO_TOOLS)

    def add_tools(self, tools: list[Any]) -> None:
        """Carga herramientas nuevas en caliente: reconstruye el grafo sin reiniciar el servidor.
        La memoria no se pierde porque vive en el checkpointer (PostgreSQL)."""
        CEO_TOOLS.extend(t for t in tools if t.name not in {x.name for x in CEO_TOOLS})
        self._build_agent()

    # ------------------------------------------------------------------ build
    def _build_agent(self, model_override: Any = None) -> None:
        """Crea el agente. `model_override` permite inyectar un modelo falso en las pruebas."""
        provider = settings.llm_model.split(":", 1)[0]
        if model_override is None and provider == "google_genai" and not settings.google_key:
            log_warn("Falta GOOGLE_API_KEY/GEMINI_API_KEY: el bot arranca en MODO CONTINGENCIA (sin LLM).")
            self._agent = None
            return
        try:
            model = model_override or _build_model(settings.llm_model)
            middleware: list[Any] = [
                ceo_dynamic_prompt,
                # Reintenta errores transitorios del proveedor (429, 503) con backoff exponencial.
                ModelRetryMiddleware(max_retries=1, initial_delay=1.0),
                # Evita bucles: máximo 8 herramientas por mensaje.
                ToolCallLimitMiddleware(run_limit=8),
                # Memoria de largo plazo en conversaciones extensas: resume lo antiguo y conserva lo reciente.
                SummarizationMiddleware(model=model, trigger=("messages", 40), keep=("messages", 16)),
                HumanInTheLoopMiddleware(
                    interrupt_on={
                        name: {"allowed_decisions": ["approve", "reject"], "description": desc}
                        for name, desc in HITL_TOOLS.items()
                    },
                    description_prefix="Aprobación del dueño requerida",
                ),
            ]
            if model_override is None and settings.llm_fallback_model and settings.llm_fallback_model != settings.llm_model:
                middleware.insert(1, ModelFallbackMiddleware(_build_model(settings.llm_fallback_model)))
            self._agent = create_agent(
                model=model,
                tools=CEO_TOOLS,
                middleware=middleware,
                checkpointer=self.checkpointer,
                context_schema=CEOContext,
                name="ceo_tecnoquimicas",
            )
            log_info(
                f"Agente listo: {settings.llm_model} · {len(CEO_TOOLS)} herramientas · "
                f"memoria={self.checkpointer_kind} · RAG={knowledge_base.chunk_count} fragmentos "
                f"({knowledge_base.embeddings_name})"
            )
        except Exception as exc:  # noqa: BLE001
            log_warn(f"No se pudo crear el agente ({type(exc).__name__}: {exc}). MODO CONTINGENCIA.")
            self._agent = None

    @property
    def ready(self) -> bool:
        return self._agent is not None

    # ---------------------------------------------------------------- public
    def handle_message(self, user_id: str, message: str, channel: str = "web_3d", user_name: str = "") -> ChatResponse:
        """Procesa un mensaje entrante de cualquier canal y devuelve la respuesta (no la envía)."""
        thread_id = f"{channel}:{user_id}"
        t0 = time.perf_counter()
        event_bus.reset_turn_events()
        current_requester.set({"channel": channel, "user_id": user_id})
        log_inbound(channel, user_id, message)
        self._emit("system", "thinking_start", "El CEO está analizando la instrucción…")

        if approvals.has_pending_for_thread(thread_id):
            reply = (
                "Tu solicitud anterior sigue esperando la aprobación del director. "
                "Te escribo apenas responda. 🙏"
            )
            return self._finish(thread_id, channel, user_id, message, reply, [], "hitl_waiting", t0)

        if not self.ready:
            return self._degraded(thread_id, channel, user_id, message, t0)

        with self._thread_locks[thread_id]:  # mensajes seguidos del mismo usuario se procesan en orden
            try:
                traces = self._run(
                    {"messages": [HumanMessage(message)]}, thread_id, CEOContext(channel=channel, user_name=user_name)
                )
            except Exception as exc:  # noqa: BLE001
                log_warn(f"El agente falló ({type(exc).__name__}: {str(exc)[:160]}).")
                return self._degraded(thread_id, channel, user_id, message, t0, error=exc)

        return self._after_run(thread_id, channel, user_id, message, traces, t0)

    def resolve_hitl(self, code: str = "", decision: str = "approve", human_message: str = "", thread_id: str = "") -> ChatResponse:
        """El dueño aprobó/rechazó: reanuda el grafo pausado y entrega la respuesta al usuario original."""
        pending = approvals.pop(code) if code else (approvals.pop_for_thread(thread_id) if thread_id else None)
        if pending is None:
            only = approvals.only_code()
            pending = approvals.pop(only) if only and not code else None
        if pending is None:
            return ChatResponse(user_id=thread_id or code, channel="owner", reply="No hay ninguna aprobación pendiente con ese código.")

        t0 = time.perf_counter()
        event_bus.reset_turn_events()
        approved = decision in ("approve", "respond")
        log_hitl(f"Dueño {'APROBÓ' if approved else 'RECHAZÓ'} {pending.code}: {human_message or '(sin comentario)'}")
        self._emit("ceo", "hitl_resolved", f"Decisión del dueño: {'aprobado' if approved else 'rechazado'}", {"code": pending.code})

        if approved:
            decisions = [{"type": "approve"} for _ in pending.actions]
        else:
            reason = human_message or "sin motivo"
            decisions = [
                {"type": "reject", "message": f"El dueño de TQ rechazó este envío. Motivo: {reason}. Informa al usuario con amabilidad."}
                for _ in pending.actions
            ]

        with self._thread_locks[pending.thread_id]:
            try:
                traces = self._run(
                    Command(resume={"decisions": decisions}), pending.thread_id, CEOContext(channel=pending.channel)
                )
            except Exception as exc:  # noqa: BLE001
                log_warn(f"No se pudo reanudar {pending.code}: {exc}")
                traces = []

        resp = self._after_run(pending.thread_id, pending.channel, pending.user_id, f"[decisión dueño: {decision}]", traces, t0)
        # La respuesta final va al usuario que hizo la solicitud original, por su canal.
        if pending.channel in ("whatsapp", "telegram") and not resp.hitl_required:
            deliver(pending.channel, pending.user_id, resp.reply)
            log_outbound(pending.channel, pending.user_id, resp.reply, resp.latency_ms)
        return resp

    # --------------------------------------------------------------- interno
    def _run(self, payload: Any, thread_id: str, ctx: CEOContext) -> list[ToolCallTrace]:
        """Ejecuta el grafo en streaming para registrar cada decisión del LLM en vivo."""
        config = {"configurable": {"thread_id": thread_id}}
        traces: dict[str, ToolCallTrace] = {}
        t_step = time.perf_counter()
        # Al reanudar tras el HITL, LangGraph reemite la decisión ya tomada: se rotula como reanudación.
        resuming = isinstance(payload, Command)
        for update in self._agent.stream(payload, config=config, context=ctx, stream_mode="updates"):
            for node, data in update.items():
                if node == "__interrupt__" or not isinstance(data, dict):
                    continue
                for msg in data.get("messages", []) or []:
                    if isinstance(msg, AIMessage) and msg.tool_calls:
                        for tc in msg.tool_calls:
                            if resuming:
                                log_hitl(f"Reanudando el grafo: ejecutar {tc['name']} según la decisión del dueño")
                            else:
                                log_llm_decision(self.model_name, tc["name"], tc.get("args", {}))
                            traces[tc["id"]] = ToolCallTrace(name=tc["name"], args=tc.get("args", {}), status="pending_approval" if tc["name"] in HITL_TOOLS else "ok")
                            agent = TOOL_OWNER.get(tc["name"])
                            if agent:
                                event_bus.record_reasoning(agent, "TOOL CALL", f"{tc['name']}({tc.get('args', {})})")
                        resuming = False  # decisiones posteriores sí son nuevas
                    elif isinstance(msg, AIMessage):
                        log_llm_answer(self.model_name, int((time.perf_counter() - t_step) * 1000))
                    elif isinstance(msg, ToolMessage):
                        content = _text(msg)
                        ok = not content.startswith(("ERROR_HERRAMIENTA", "Error")) and msg.status != "error"
                        rejected = "rechazó" in content and msg.tool_call_id in traces and traces[msg.tool_call_id].name in HITL_TOOLS
                        log_tool_result(msg.name or "tool", content, ok)
                        if msg.tool_call_id in traces:
                            tr = traces[msg.tool_call_id]
                            tr.result_preview = content[:300]
                            tr.status = "rejected" if rejected else ("ok" if ok else "error")
                t_step = time.perf_counter()
        return list(traces.values())

    def _after_run(self, thread_id: str, channel: str, user_id: str, message: str, traces: list[ToolCallTrace], t0: float) -> ChatResponse:
        config = {"configurable": {"thread_id": thread_id}}
        state = self._agent.get_state(config)
        interrupts = getattr(state, "interrupts", ()) or ()

        if interrupts:  # el grafo quedó pausado esperando al dueño
            value = interrupts[0].value
            actions = [{"name": a["name"], "args": a.get("args", {})} for a in value.get("action_requests", [])]
            pending = approvals.create(thread_id=thread_id, channel=channel, user_id=user_id, actions=actions, requested_by=user_id)
            self._notify_owner_for_approval(pending)
            reply = (
                "📝 Listo, preparé el envío. Por política de TQ, toda comunicación externa la aprueba el director. "
                f"Ya le pedí autorización (código *{pending.code}*) y te confirmo apenas responda."
            )
            resp = self._finish(thread_id, channel, user_id, message, reply, traces, "hitl_pending", t0)
            resp.hitl_required, resp.hitl_code = True, pending.code
            resp.hitl_reason = pending.summary()
            return resp

        messages = state.values.get("messages", [])
        final = next((m for m in reversed(messages) if isinstance(m, AIMessage) and not m.tool_calls and _text(m)), None)
        reply = _text(final) if final else "Listo. ¿En qué más te puedo ayudar?"
        names = [t.name for t in traces]
        if any(t.status == "error" for t in traces):
            outcome = "tool_error"
        elif "escalate_to_human_whatsapp" in names:
            outcome = "escalated"
        elif any(t.status == "rejected" for t in traces):
            outcome = "hitl_rejected"
        elif names:
            outcome = "answered_with_tools"
        else:
            outcome = "answered_direct"
        return self._finish(thread_id, channel, user_id, message, reply, traces, outcome, t0)

    def _notify_owner_for_approval(self, pending: PendingApproval) -> None:
        text = (
            f"🔐 *Aprobación requerida* — código *{pending.code}*\n"
            f"Solicitado por: {pending.channel} {pending.user_id[-4:] if pending.user_id else ''}\n\n"
            f"{pending.summary()}\n\n"
            f"Responde *SI {pending.code}* para aprobar o *NO {pending.code} motivo* para rechazar."
        )
        log_hitl(f"Grafo pausado ({pending.code}). Esperando al dueño por {owner_channels() or ['consola web']}.", code=pending.code, actions=pending.actions)
        self._emit("ceo", "hitl_request", text, {"code": pending.code, "actions": pending.actions})
        self._emit("ceo", "call_owner_whatsapp", f"El CEO pide aprobación al dueño ({pending.code}).", {"code": pending.code})
        if owner_channels():
            notify_owner(text)

    def _degraded(self, thread_id: str, channel: str, user_id: str, message: str, t0: float, error: Exception | None = None) -> ChatResponse:
        """Modo contingencia: sin LLM disponible, responde con el fragmento auditado más cercano."""
        try:
            docs = knowledge_base.search(message, k=1)
        except Exception:  # noqa: BLE001
            docs = []
        if docs:
            reply = (
                "En este momento mi motor de IA no está disponible, pero esto es lo que encontré en la "
                f"información oficial de Tecnoquímicas:\n\n{docs[0].page_content[:600]}\n\n"
                "Para más ayuda: línea gratuita 018000 523339."
            )
        else:
            reply = "En este momento no puedo procesar tu solicitud. Por favor intenta de nuevo en un minuto o llama al 018000 523339."
        resp = self._finish(thread_id, channel, user_id, message, reply, [], "degraded", t0)
        resp.engine = "degraded_fallback"
        return resp

    def _finish(self, thread_id: str, channel: str, user_id: str, message: str, reply: str, traces: list[ToolCallTrace], outcome: str, t0: float) -> ChatResponse:
        latency = int((time.perf_counter() - t0) * 1000)
        self._emit("system", "thinking_end", "Procesamiento completado.")
        events = event_bus.get_turn_events()
        delegated = sorted({TOOL_OWNER[t.name] for t in traces if t.name in TOOL_OWNER})
        if channel in ("web_3d", "api", "openclaw"):
            log_outbound(channel, user_id, reply, latency)
        log_turn(
            thread_id=thread_id, channel=channel, user_message=message, reply=reply,
            tools=[t.name for t in traces], outcome=outcome, latency_ms=latency, model=settings.llm_model,
        )
        return ChatResponse(
            user_id=user_id,
            channel=channel,
            reply=reply,
            delegated_agents=delegated,
            events=events,
            whatsapp_call_triggered=any(e.action == "call_owner_whatsapp" for e in events),
            tool_calls=traces,
            model=settings.llm_model,
            latency_ms=latency,
        )

    @staticmethod
    def _emit(agent: str, action: str, detail: str, payload: dict | None = None) -> None:
        event_bus.emit_sync(AgentVisualEvent(agent=agent, action=action, detail=detail, payload=payload or {}))


ceo_orchestrator = CEOOrchestrator()
