"""Orquestador Multi-Agente del CEO con LangChain Ruta A."""

import re
from typing import Any
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelRequest, dynamic_prompt
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from src.config import settings
from src.events import event_bus
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, ChatResponse
from src.tools.ceo_escalation import escalate_to_human_whatsapp, query_corporate_knowledge
from src.tools.daniel_hr import (
    add_office_floor_and_elevator,
    hire_department_team,
    hire_specialized_agent,
    update_office_environment,
)
from src.tools.lisa_comms import send_email_message, send_whatsapp_message
from src.tools.michael_scraper import generate_competitor_report, scrape_competitor_website


CEO_TOOLS = [
    query_corporate_knowledge,
    send_whatsapp_message,
    send_email_message,
    scrape_competitor_website,
    generate_competitor_report,
    escalate_to_human_whatsapp,
    hire_specialized_agent,
    hire_department_team,
    update_office_environment,
    add_office_floor_and_elevator,
]


@dynamic_prompt
def dynamic_ceo_prompt(request: ModelRequest) -> str:
    """Inyecta dinámicamente contexto RAG de Tecnoquímicas S.A. en el prompt del CEO."""
    user_text = ""
    messages = request.state.get("messages", [])
    if messages:
        last_msg = messages[-1]
        user_text = getattr(last_msg, "content", "") or ""
    docs = knowledge_base.search(str(user_text), k=2) if user_text else []
    rag_snippet = "\n".join(f"- {d.page_content[:300]}" for d in docs)

    return (
        "Eres el CEO Futurista del Núcleo de Inteligencia Corporativa de Tecnoquímicas S.A.\n"
        "Diriges a dos agentes especializados en sus cubículos:\n"
        "1. LISA (Comunicaciones): Usa `send_whatsapp_message` y `send_email_message`.\n"
        "2. MICHAEL (Inteligencia Competitiva y Web Scraping): Usa `scrape_competitor_website` y `generate_competitor_report`.\n"
        "3. VERIFICACIÓN Y ESCALACIÓN DEL CEO: Usa `query_corporate_knowledge` para validar hechos sobre Tecnoquímicas S.A. "
        "Si alguien afirma algo falso o contradictorio contra la base auditada (o pide una decisión crítica de alto riesgo), "
        "usa `escalate_to_human_whatsapp` para llamar al dueño humano por WhatsApp.\n\n"
        "Reglas estrictas:\n"
        "- Responde siempre en español claro, ejecutivo y conciso.\n"
        "- Nunca inventes datos fuera de la base documental auditada.\n"
        f"\nContexto documental relevante:\n{rag_snippet or 'Sin fragmentos adicionales.'}"
    )


def _build_checkpointer() -> Any:
    if settings.database_url:
        try:
            ctx = PostgresSaver.from_conn_string(settings.database_url)
            saver = ctx.__enter__()
            saver.setup()
            return saver
        except Exception:
            pass
    return MemorySaver()


class CEOOrchestrator:
    def __init__(self) -> None:
        self.checkpointer = _build_checkpointer()
        self.hitl_middleware = HumanInTheLoopMiddleware(
            interrupt_on={
                "escalate_to_human_whatsapp": {
                    "allowed_decisions": ["approve", "reject"],
                    "description": "El CEO requiere llamar/alertar al dueño por WhatsApp.",
                }
            },
            description_prefix="Control Human-in-the-Loop del CEO",
        )
        self._agent = self._create_langchain_agent()
        # Agentes actualmente reunidos frente al CEO tomando nota de instrucciones
        self.briefing_queue: dict[str, dict[str, list[str]]] = {}

    def _create_langchain_agent(self) -> Any:
        try:
            model_kwargs: dict[str, Any] = {"temperature": 0.2}
            if settings.llm_model.startswith("ollama:"):
                model_kwargs["base_url"] = settings.ollama_base_url
            elif settings.openai_api_key:
                model_kwargs["api_key"] = settings.openai_api_key

            llm = init_chat_model(settings.llm_model, **model_kwargs)
            return create_agent(
                model=llm,
                tools=CEO_TOOLS,
                middleware=[dynamic_ceo_prompt, self.hitl_middleware],
                checkpointer=self.checkpointer,
                name="ceo_orchestrator",
            )
        except Exception:
            return None

    def _execute_single_instruction(self, agent: str, instruction: str, user_id: str) -> str:
        """Ejecuta una instrucción anotada para un agente específico cuando va a trabajar."""
        text = instruction.lower()
        if agent == "lisa":
            email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", instruction)
            phone_match = re.search(r"\+?\d{8,15}", instruction)
            if email_match or "correo" in text or "email" in text:
                target_email = email_match.group(0) if email_match else "contacto@cliente-tq.com"
                return send_email_message.invoke(
                    {
                        "recipient_email": target_email,
                        "subject": "Comunicación Ejecutiva — Tecnoquímicas S.A.",
                        "body": f"Estimado contacto,\n\n{instruction}\n\nAtentamente,\nDirección Ejecutiva TQ",
                    }
                )
            target_phone = phone_match.group(0) if phone_match else settings.owner_whatsapp_number
            return send_whatsapp_message.invoke(
                {
                    "recipient_phone": target_phone,
                    "message_body": f"Hola, te escribe Lisa de Comunicaciones TQ: {instruction}",
                    "purpose": "briefing_ceo",
                }
            )
        if agent == "michael":
            url_match = re.search(r"https?://[^\s]+", instruction)
            target_url = url_match.group(0) if url_match else "https://www.tqconfiable.com"
            competitor = "Genfar" if "genfar" in text else ("Lafrancol" if "lafrancol" in text else "Competidor Regional")
            raw = scrape_competitor_website.invoke(
                {"competitor_name": competitor, "target_url": target_url, "focus_topic": instruction}
            )
            return generate_competitor_report.invoke(
                {"competitor_name": competitor, "raw_findings": raw, "tq_comparison_points": "Portafolio y cobertura"}
            )
        if agent == "daniel":
            res, _, _ = self._deterministic_fallback(f"daniel {instruction}", user_id)
            return res
        return f"[{agent}] Instrucción ejecutada: {instruction}"

    def _deterministic_fallback(self, message: str, user_id: str) -> tuple[str, bool, str | None]:
        """Respaldo determinista si el LLM local/cloud no está disponible o falla."""
        text = message.lower()

        # 0a. Inspeccionar el puesto de trabajo de un agente (CEO camina con él y pantalla fullscreen)
        inspect_triggers = ["ver qué está haciendo", "ver que esta haciendo", "déjame ver", "dejame ver", "muéstrame la pantalla", "muestrame la pantalla", "puesto de trabajo", "tu pantalla"]
        active_briefing = self.briefing_queue.get(user_id, {})
        if any(t in text for t in inspect_triggers):
            default_active = list(active_briefing.keys())[-1] if active_briefing else "lisa"
            target = "lisa" if "lisa" in text else ("michael" if "michael" in text else ("daniel" if "daniel" in text else default_active))
            from src.state.office_state import office_state
            logs = event_bus.snapshot_logs()
            event_bus.emit_sync(
                AgentVisualEvent(
                    agent=target,
                    action="ceo_walk_to_cubicle",
                    detail=f"El CEO acompaña a {target.capitalize()} hasta su puesto de trabajo para inspeccionar su pantalla.",
                    payload={"target_agent": target},
                )
            )
            event_bus.emit_sync(
                AgentVisualEvent(
                    agent=target,
                    action="open_agent_screen",
                    detail=f"Ampliando pantalla de {target.capitalize()} a pantalla completa.",
                    payload={
                        "target_agent": target,
                        "notes": self.briefing_queue.get(user_id, {}).get(target, []),
                        "logs": logs,
                        "reasoning": event_bus.get_reasoning(target),
                        "office_state": office_state.get_snapshot(),
                    },
                )
            )
            return f"Acompañando a {target.capitalize()} a su cubículo. Abriendo su pantalla de trabajo en pantalla completa.", False, None

        # 0b. Enviar a trabajar a los agentes reunidos frente al CEO
        work_triggers = ["vayan a trabajar", "ve a trabajar", "a trabajar", "ejecuten", "manos a la obra", "regresen a sus puestos"]
        if active_briefing and any(t in text for t in work_triggers):
            results = []
            for ag, notes in list(active_briefing.items()):
                event_bus.emit_sync(
                    AgentVisualEvent(
                        agent=ag,
                        action="walk_to_cubicle",
                        detail=f"{ag.capitalize()} regresa rápido a su cubículo para ejecutar tus instrucciones.",
                    )
                )
                if notes:
                    for note in notes:
                        results.append(self._execute_single_instruction(ag, note, user_id))
                else:
                    results.append(f"[{ag.capitalize()}] En mi cubículo y atento a nuevas órdenes.")
            self.briefing_queue[user_id] = {}
            return "Entendido, jefe. Nos vamos a nuestros cubículos a trabajar:\n" + "\n".join(results), False, None

        # 0c. Llamar a un agente para que llegue rápido y se quede frente al CEO conversando
        call_only_triggers = ["llama a ", "llamar a ", "ven ", "acércate", "acercate", "trae a "]
        is_call_to_ceo = any(t in text for t in call_only_triggers) and not any(
            x in text for x in ["envía", "envia", "scrapea", "investiga", "contrata", "porcelanato", "correo", "whatsapp al"]
        )
        if is_call_to_ceo:
            target = "lisa" if "lisa" in text else ("michael" if "michael" in text else ("daniel" if "daniel" in text else None))
            if target:
                self.briefing_queue.setdefault(user_id, {}).setdefault(target, [])
                event_bus.emit_sync(
                    AgentVisualEvent(
                        agent=target,
                        action="walk_to_ceo",
                        detail=f"{target.capitalize()} corre hacia el escritorio del CEO y se queda atento.",
                    )
                )
                event_bus.emit_sync(
                    AgentVisualEvent(
                        agent=target,
                        action="stay_at_ceo",
                        detail=f"{target.capitalize()} está frente a ti tomando nota.",
                    )
                )
                return f"Aquí estoy, jefe ({target.capitalize()}). Cuéntame qué instrucciones debo anotar.", False, None

        # 0d. Si hay agentes reunidos frente al CEO y no es comando de sistema, anotar la instrucción
        if active_briefing and not any(k in text for k in ["porcelanato", "mármol", "marmol", "madera", "rejilla", "nuevo piso", "ascensor", "quebró", "cerró"]):
            last_agent = list(active_briefing.keys())[-1]
            active_briefing[last_agent].append(message)
            event_bus.record_reasoning(
                last_agent,
                "ANÁLISIS DE INSTRUCCIÓN",
                f"Recibida directriz del CEO: '{message}'. Preparando herramientas y plan de ejecución.",
            )
            return (
                f"[{last_agent.capitalize()} tomando nota] Anotado, jefe: '{message}'. "
                f"¿Tienes otra instrucción o nos vamos a trabajar?",
                False,
                None,
            )

        # 1. Detección de falsedades o escalación al dueño por WhatsApp
        false_claim_markers = [
            "quebró", "quiebra", "cerró", "falso", "mintieron", "no tiene invima",
            "llámame", "llamame", "llama al dueño", "emergencia", "dijo que no era",
            "mentira", "estafa",
        ]
        if any(m in text for m in false_claim_markers):
            res = escalate_to_human_whatsapp.invoke(
                {
                    "reason": "Se detectó una afirmación contradictoria o solicitud de intervención directa del dueño.",
                    "alleged_claim": message,
                    "urgency": "critica",
                }
            )
            event_bus.set_pending_hitl(
                user_id,
                {"reason": "Verificación requerida por WhatsApp", "claim": message},
            )
            return (
                f"{res}\n\nEstoy en espera de tu respuesta por WhatsApp para confirmar cómo proceder.",
                True,
                "Afirmación contradictoria o escalación urgente al dueño",
            )

        # 2. Delegación a Lisa (WhatsApp o Correo)
        if any(k in text for k in ["lisa", "whatsapp", "correo", "email", "envía", "envia", "mensaje"]):
            email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", message)
            phone_match = re.search(r"\+?\d{8,15}", message)
            if email_match or "correo" in text or "email" in text:
                target_email = email_match.group(0) if email_match else "contacto@cliente-tq.com"
                res = send_email_message.invoke(
                    {
                        "recipient_email": target_email,
                        "subject": "Comunicación Ejecutiva — Tecnoquímicas S.A.",
                        "body": f"Estimado contacto,\n\nEn seguimiento a la instrucción ejecutiva: {message}\n\nAtentamente,\nDirección Ejecutiva TQ",
                    }
                )
                return res, False, None
            target_phone = phone_match.group(0) if phone_match else settings.owner_whatsapp_number
            res = send_whatsapp_message.invoke(
                {
                    "recipient_phone": target_phone,
                    "message_body": f"Hola, te escribe Lisa de Comunicaciones TQ por instrucción del CEO: {message}",
                    "purpose": "delegacion_ceo",
                }
            )
            return res, False, None

        # 3. Delegación a Michael (Web Scraping & Competencia)
        if any(k in text for k in ["michael", "competencia", "scraping", "scrapea", "investiga", "informe", "genfar", "lafrancol"]):
            url_match = re.search(r"https?://[^\s]+", message)
            target_url = url_match.group(0) if url_match else "https://www.tqconfiable.com"
            competitor = "Genfar" if "genfar" in text else ("Lafrancol" if "lafrancol" in text else "Competidor Regional")
            raw = scrape_competitor_website.invoke(
                {
                    "competitor_name": competitor,
                    "target_url": target_url,
                    "focus_topic": message,
                }
            )
            report = generate_competitor_report.invoke(
                {
                    "competitor_name": competitor,
                    "raw_findings": raw,
                    "tq_comparison_points": "Portafolio, plantas certificadas y cobertura",
                }
            )
            return report, False, None

        # 3b. Cambio de entorno 3D en tiempo real (Diseñador de Interiores / Caprichos visuales)
        if any(k in text for k in ["porcelanato", "mármol", "marmol", "madera", "rejilla", "piso en", "cambia el piso"]):
            style = "porcelanato" if "porcelanato" in text else (
                "marmol" if ("mármol" in text or "marmol" in text) else (
                    "madera" if "madera" in text else "cyber_grid"
                )
            )
            res = update_office_environment.invoke(
                {"floor_style": style, "ambient_accent": "#00E5BC", "wall_style": "glass"}
            )
            return res, False, None

        # 3c. Construcción de piso + ascensor animado
        if any(k in text for k in ["nuevo piso", "otro piso", "ascensor", "expande la oficina", "expandir"]):
            res = add_office_floor_and_elevator.invoke({"floor_name": "Piso 2 — Expansión Ejecutiva"})
            return res, False, None

        # 3d. Daniel (Contrataciones): Departamento completo o agente especializado
        if any(k in text for k in ["daniel", "contrata", "contratar", "departamento", "equipo de"]):
            if any(k in text for k in ["departamento", "equipo", "community"]):
                dep_name = "Community Management" if "community" in text else "Operaciones TQ"
                res = hire_department_team.invoke(
                    {"department_name": dep_name, "create_new_floor": True, "members": []}
                )
                return res, False, None

            if "diseñador" in text or "interiores" in text:
                res = hire_specialized_agent.invoke(
                    {
                        "name": "Lucía",
                        "role": "Diseñadora de Interiores 3D",
                        "department": "Arquitectura & Diseño 3D",
                        "system_prompt": "Transformas materiales, iluminación, pisos (porcelanato, mármol, madera) y estética de la oficina 3D en tiempo real.",
                        "tools": ["scene_3d", "canva"],
                        "floor": 1,
                    }
                )
                return res, False, None

            if "construcci" in text or "obra" in text or "arquitect" in text:
                res = hire_specialized_agent.invoke(
                    {
                        "name": "Mateo",
                        "role": "Agente de Construcción & Expansión",
                        "department": "Infraestructura 3D",
                        "system_prompt": "Construyes nuevos pisos, ascensores animados y cubículos cuando el espacio 3D se llena.",
                        "tools": ["add_floor", "elevator_3d"],
                        "floor": 1,
                    }
                )
                return res, False, None

            res = hire_specialized_agent.invoke(
                {
                    "name": "Valentina",
                    "role": "Especialista Asignado",
                    "department": "Operaciones Especiales",
                    "system_prompt": f"Ejecutas la misión solicitada: {message}",
                    "tools": ["canva", "gmail", "calendar"],
                    "floor": 1,
                }
            )
            return res, False, None

        # 4. Consulta RAG por defecto sobre Tecnoquímicas S.A.
        rag_res = query_corporate_knowledge.invoke({"query": message})
        return rag_res, False, None

    def handle_message(self, user_id: str, message: str, channel: str = "web_3d") -> ChatResponse:
        event_bus.reset_turn_events()
        event_bus.emit_sync(
            AgentVisualEvent(
                agent="system",
                action="thinking_start",
                detail="Núcleo neuronal 3D activado: el CEO está analizando la instrucción...",
            )
        )

        reply_text = ""
        hitl_required = False
        hitl_reason = None

        # Si hay agentes reunidos frente al CEO, o es comando directo de herramientas, resolvemos al instante
        text_l = message.lower()
        has_briefing = bool(self.briefing_queue.get(user_id))
        direct_tool_intent = has_briefing or any(
            k in text_l
            for k in [
                "lisa", "whatsapp", "correo", "email", "envía", "envia", "mensaje",
                "michael", "competencia", "scraping", "scrapea", "investiga", "informe",
                "genfar", "lafrancol", "quebró", "quiebra", "cerró", "falso", "mintieron",
                "no tiene invima", "llámame", "llamame", "llama al dueño", "emergencia",
                "dijo que no era", "mentira", "estafa",
                "daniel", "contrata", "contratar", "departamento", "equipo de",
                "diseñador", "interiores", "porcelanato", "mármol", "marmol", "madera",
                "nuevo piso", "otro piso", "ascensor", "expande", "expandir", "community",
                "vayan a trabajar", "a trabajar", "ejecuten", "déjame ver", "dejame ver",
                "ver qué está haciendo", "ver que esta haciendo", "muéstrame la pantalla",
                "llama a ", "llamar a ", "ven ", "acércate", "acercate",
            ]
        )

        used_llm = False
        if direct_tool_intent and not settings.openai_api_key:
            reply_text, hitl_required, hitl_reason = self._deterministic_fallback(message, user_id)
            used_llm = True

        if not used_llm and settings.openai_api_key and self._agent is not None:
            try:
                config = {"configurable": {"thread_id": user_id}}
                result = self._agent.invoke(
                    {"messages": [{"role": "user", "content": message}]},
                    config=config,
                )
                if isinstance(result, dict) and "__interrupt__" in result:
                    hitl_required = True
                    hitl_reason = "Aprobación Human-in-the-Loop requerida para escalar por WhatsApp"
                    event_bus.set_pending_hitl(user_id, {"reason": hitl_reason, "message": message})
                    escalate_to_human_whatsapp.invoke(
                        {
                            "reason": hitl_reason,
                            "alleged_claim": message,
                            "urgency": "alta",
                        }
                    )
                    reply_text = (
                        "He detectado una situación que requiere tu validación directa. "
                        "Te estoy llamando/escribiendo por WhatsApp para confirmarlo."
                    )
                    used_llm = True
                elif isinstance(result, dict) and result.get("messages"):
                    last = result["messages"][-1]
                    content = str(getattr(last, "content", "") or "").strip()
                    leaked_json = ('"name":' in content and '"parameters":' in content) or content.startswith("{")
                    has_agent_event = any(e.agent in ("lisa", "michael") or e.action == "call_owner_whatsapp" for e in event_bus.get_turn_events())
                    if content and not leaked_json and (not direct_tool_intent or has_agent_event):
                        reply_text = content
                        used_llm = True
            except Exception:
                used_llm = False

        # Prioridad 2 para conversación fluida: OpenClaw Gateway local (127.0.0.1:18789) + contexto RAG
        if not used_llm and settings.openclaw_enabled:
            from src.integrations.openclaw_bridge import ask_openclaw_gateway_sync
            rag_ctx = query_corporate_knowledge.invoke({"query": message})
            oc_prompt = (
                "Eres el CEO Ejecutivo (estilo JARVIS, conciso, claro y en español) de Tecnoquímicas S.A. "
                "Responde en máximo 3 oraciones usando únicamente este contexto si aplica:\n"
                f"{rag_ctx[:900]}\n\nInstrucción del usuario: {message}"
            )
            oc_reply = ask_openclaw_gateway_sync(oc_prompt, session_id=f"tq-{user_id}")
            if oc_reply:
                reply_text = oc_reply
                used_llm = True

        if not used_llm:
            reply_text, hitl_required, hitl_reason = self._deterministic_fallback(message, user_id)

        events = event_bus.get_turn_events()
        delegated = sorted(
            {e.agent for e in events if e.agent in ("lisa", "michael", "daniel")}
        )
        whatsapp_call = any(e.action == "call_owner_whatsapp" for e in events)

        event_bus.emit_sync(
            AgentVisualEvent(
                agent="system",
                action="thinking_end",
                detail="Procesamiento completado.",
            )
        )

        return ChatResponse(
            user_id=user_id,
            channel=channel,
            reply=reply_text,
            thinking_mode_used=True,
            delegated_agents=delegated,
            events=events,
            hitl_required=hitl_required,
            hitl_reason=hitl_reason,
            whatsapp_call_triggered=whatsapp_call,
        )

    def resolve_hitl(self, user_id: str, decision: str, human_message: str = "") -> ChatResponse:
        event_bus.reset_turn_events()
        pending = event_bus.pop_pending_hitl(user_id)

        if self._agent is not None:
            try:
                config = {"configurable": {"thread_id": user_id}}
                resume_payload = {
                    "decisions": [{"type": "approve" if decision in ("approve", "respond") else "reject"}]
                }
                self._agent.invoke(Command(resume=resume_payload), config=config)
            except Exception:
                pass

        reply = (
            f"Instrucción del dueño recibida por WhatsApp ({decision}): "
            f"'{human_message or 'Confirmado'}'. El CEO ha actualizado la directriz ejecutiva."
        )
        if pending and human_message:
            reply += f" (Referente a: {pending.get('claim', pending.get('reason', ''))})"

        return ChatResponse(
            user_id=user_id,
            channel="whatsapp",
            reply=reply,
            thinking_mode_used=False,
            delegated_agents=[],
            events=event_bus.get_turn_events(),
            hitl_required=False,
        )


ceo_orchestrator = CEOOrchestrator()
