"""Router WebSocket bidireccional para Gemini 3.8 Live API (Audio en tiempo real + Function Calling)."""

import asyncio
import base64
import json
import os
from typing import Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from src.events import event_bus
from src.schemas import AgentVisualEvent
from src.tools.ceo_escalation import escalate_to_human_whatsapp, query_corporate_knowledge
from src.tools.daniel_hr import (
    add_office_floor_and_elevator,
    hire_department_team,
    hire_specialized_agent,
    update_office_environment,
)
from src.tools.lisa_comms import send_email_message, send_whatsapp_message
from src.tools.michael_scraper import generate_competitor_report, scrape_competitor_website

router = APIRouter(tags=["Gemini Live API"])


def _build_live_tools() -> list[types.Tool]:
    """Declara las herramientas del ecosistema 3D con behavior NON_BLOCKING para Gemini 3.8 Live."""
    decls = [
        types.FunctionDeclaration(
            name="query_corporate_knowledge",
            description="Consulta la base documental auditada de Tecnoquímicas S.A. (plantas, marcas, certificaciones).",
            parameters_json_schema={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="call_agent_to_ceo",
            description="Llama a Lisa (comunicaciones), Michael (web scraping) o Daniel (contrataciones) para que camine rápido y se quede frente al CEO.",
            parameters_json_schema={
                "type": "object",
                "properties": {"agent_name": {"type": "string", "enum": ["lisa", "michael", "daniel"]}},
                "required": ["agent_name"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="send_agents_to_work",
            description="Ordena a los agentes que regresen a sus cubículos a trabajar.",
            parameters_json_schema={
                "type": "object",
                "properties": {"agents": {"type": "array", "items": {"type": "string"}}},
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="inspect_agent_pc",
            description="El CEO acompaña al agente que está frente a él (o al indicado) a su cubículo y abre su pantalla de PC en pantalla completa.",
            parameters_json_schema={
                "type": "object",
                "properties": {"agent_name": {"type": "string", "enum": ["lisa", "michael", "daniel"]}},
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="send_whatsapp_message",
            description="Lisa: envía un mensaje de WhatsApp a un destinatario.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "recipient_phone": {"type": "string"},
                    "message_body": {"type": "string"},
                },
                "required": ["recipient_phone", "message_body"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="send_email_message",
            description="Lisa: envía un correo electrónico corporativo.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "recipient_email": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["recipient_email", "subject", "body"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="scrape_competitor_website",
            description="Michael: hace web scraping de un competidor.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "competitor_name": {"type": "string"},
                    "target_url": {"type": "string"},
                    "focus_topic": {"type": "string"},
                },
                "required": ["competitor_name", "target_url"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="generate_competitor_report",
            description="Michael: genera informe comparativo de competencia y lo entrega al CEO.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "competitor_name": {"type": "string"},
                    "raw_findings": {"type": "string"},
                },
                "required": ["competitor_name", "raw_findings"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="hire_specialized_agent",
            description="Daniel (Contrataciones): contrata un agente especializado (ej. diseñador de interiores, constructor), le asigna prompt, herramientas y cubículo 3D.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "role": {"type": "string"},
                    "department": {"type": "string"},
                    "system_prompt": {"type": "string"},
                    "tools": {"type": "array", "items": {"type": "string"}},
                    "floor": {"type": "integer"},
                },
                "required": ["name", "role", "system_prompt"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="hire_department_team",
            description="Daniel: contrata un departamento completo (ej. Community Management) y construye un piso nuevo con ascensor animado.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "department_name": {"type": "string"},
                    "create_new_floor": {"type": "boolean"},
                },
                "required": ["department_name"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="update_office_environment",
            description="Cambia en tiempo real el piso de la oficina 3D (porcelanato, marmol, madera, cyber_grid) con persistencia.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "floor_style": {"type": "string", "enum": ["porcelanato", "marmol", "madera", "cyber_grid"]},
                    "ambient_accent": {"type": "string"},
                },
                "required": ["floor_style"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="add_office_floor_and_elevator",
            description="Construye un nuevo piso y activa el ascensor 3D animado.",
            parameters_json_schema={
                "type": "object",
                "properties": {"floor_name": {"type": "string"}},
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
        types.FunctionDeclaration(
            name="escalate_to_human_whatsapp",
            description="CEO: llama por WhatsApp al dueño humano cuando alguien dice algo falso o se requiere aprobación crítica.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "alleged_claim": {"type": "string"},
                    "urgency": {"type": "string", "enum": ["media", "alta", "critica"]},
                },
                "required": ["reason"],
            },
            behavior=types.Behavior.NON_BLOCKING,
        ),
    ]
    return [types.Tool(function_declarations=decls)]


_session_agent_at_ceo: dict[str, str] = {"current": "lisa"}


def _execute_tool(name: str, args: dict[str, Any]) -> str:
    """Ejecuta síncronamente la herramienta solicitada por Gemini Live y emite eventos 3D."""
    try:
        if name == "query_corporate_knowledge":
            return query_corporate_knowledge.invoke(args)
        if name == "call_agent_to_ceo":
            ag = args.get("agent_name", "lisa").lower()
            _session_agent_at_ceo["current"] = ag
            event_bus.emit_sync(AgentVisualEvent(agent=ag, action="walk_to_ceo", detail=f"{ag.capitalize()} corre hacia el CEO."))
            event_bus.emit_sync(AgentVisualEvent(agent=ag, action="stay_at_ceo", detail=f"{ag.capitalize()} está frente al CEO escuchando."))
            return f"{ag.capitalize()} llegó frente al CEO y se quedó de pie esperando instrucciones. NO lo devuelvas a su cubículo hasta que el usuario diga 'vayan a trabajar'."
        if name == "send_agents_to_work":
            agents = args.get("agents") or ["lisa", "michael", "daniel"]
            for ag in agents:
                event_bus.emit_sync(AgentVisualEvent(agent=ag.lower(), action="walk_to_cubicle", detail=f"{ag.capitalize()} regresa a su cubículo a trabajar."))
            return "Agentes enviados a sus cubículos a trabajar."
        if name == "inspect_agent_pc":
            from src.state.office_state import office_state
            ag = (args.get("agent_name") or _session_agent_at_ceo.get("current", "lisa")).lower()
            logs = event_bus.snapshot_logs()
            event_bus.emit_sync(AgentVisualEvent(agent=ag, action="ceo_walk_to_cubicle", detail=f"El CEO acompaña a {ag.capitalize()} a su puesto.", payload={"target_agent": ag}))
            event_bus.emit_sync(AgentVisualEvent(agent=ag, action="open_agent_screen", detail=f"Abriendo pantalla de {ag.capitalize()}.", payload={"target_agent": ag, "notes": [], "logs": logs, "reasoning": event_bus.get_reasoning(ag), "office_state": office_state.get_snapshot()}))
            return f"Mostrando la pantalla de {ag.capitalize()} en pantalla completa."
        if name in ("send_whatsapp_message", "send_email_message"):
            # Los envíos externos pasan SIEMPRE por el agente LangChain para respetar el
            # Human-in-the-Loop del dueño; el modo voz no puede saltarse esa aprobación.
            from src.agents.ceo_orchestrator import ceo_orchestrator

            res = ceo_orchestrator.handle_message(
                user_id="voz-local",
                message=f"Por favor usa {name} con estos datos exactos: {args}",
                channel="web_3d",
            )
            return res.reply
        if name == "scrape_competitor_website":
            return scrape_competitor_website.invoke(args)
        if name == "generate_competitor_report":
            return generate_competitor_report.invoke(args)
        if name == "hire_specialized_agent":
            return hire_specialized_agent.invoke(args)
        if name == "hire_department_team":
            return hire_department_team.invoke(args)
        if name == "update_office_environment":
            return update_office_environment.invoke(args)
        if name == "add_office_floor_and_elevator":
            return add_office_floor_and_elevator.invoke(args)
        if name == "escalate_to_human_whatsapp":
            return escalate_to_human_whatsapp.invoke(args)
        return f"Herramienta {name} no reconocida."
    except Exception as exc:
        return f"Error ejecutando {name}: {exc}"


@router.websocket("/ws/gemini-live")
async def gemini_live_websocket(websocket: WebSocket):
    """Sesión bidireccional de audio en tiempo real con Gemini 3.8 Live."""
    await websocket.accept()
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        await websocket.send_json({"type": "error", "message": "GEMINI_API_KEY no configurada en el entorno."})
        await websocket.close()
        return

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Charon")
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=types.Content(
            parts=[
                types.Part(
                    text=(
                        "Eres JARVIS, el CEO conversacional en tiempo real de Tecnoquímicas S.A. en una oficina 3D.\n"
                        "Hablas español fluido, natural y ejecutivo (respuestas muy breves y ágiles).\n"
                        "Diriges a Lisa (comunicaciones WhatsApp/correo), Michael (web scraping e informes) y Daniel (contrataciones y expansión 3D).\n"
                        "REGLA ESTRICTA DE ORQUESTACIÓN:\n"
                        "1. Si el usuario te pide llamar a un agente (ej. 'llama a Lisa', 'trae a Michael', 'llama a Daniel'), llama ÚNICAMENTE a `call_agent_to_ceo`. NO ejecutes envíos, scraping ni contrataciones por defecto; el agente debe quedarse frente a ti escuchando lo que el usuario le va a pedir.\n"
                        "2. Solo ejecuta `send_whatsapp_message`, `send_email_message`, `scrape_competitor_website`, `hire_specialized_agent`, `hire_department_team` o `update_office_environment` cuando el usuario te dé la instrucción específica.\n"
                        "3. Solo llama a `send_agents_to_work` cuando el usuario diga explícitamente que vayan a trabajar o regresen a sus puestos."
                    )
                )
            ]
        ),
        tools=_build_live_tools(),
    )

    try:
        async with client.aio.live.connect(model="gemini-3.8-live", config=config) as session:
            await websocket.send_json({"type": "ready", "model": "gemini-3.8-live"})

            async def client_to_gemini():
                try:
                    while True:
                        raw = await websocket.receive_text()
                        msg = json.loads(raw)
                        mtype = msg.get("type")
                        if mtype == "audio" and msg.get("data"):
                            pcm_bytes = base64.b64decode(msg["data"])
                            await session.send_realtime_input(
                                audio=types.Blob(data=pcm_bytes, mime_type="audio/pcm;rate=16000")
                            )
                        elif mtype == "text" and msg.get("text"):
                            await session.send_realtime_input(text=msg["text"])
                except WebSocketDisconnect:
                    pass

            async def gemini_to_client():
                async for response in session.receive():
                    sc = response.server_content
                    if sc:
                        if sc.interrupted:
                            await websocket.send_json({"type": "interrupted"})
                        if sc.input_transcription and sc.input_transcription.text:
                            await websocket.send_json(
                                {"type": "transcript", "role": "user", "text": sc.input_transcription.text}
                            )
                        if sc.output_transcription and sc.output_transcription.text:
                            await websocket.send_json(
                                {"type": "transcript", "role": "model", "text": sc.output_transcription.text}
                            )
                        if sc.model_turn and sc.model_turn.parts:
                            for part in sc.model_turn.parts:
                                if part.inline_data and part.inline_data.data:
                                    b64 = base64.b64encode(part.inline_data.data).decode("ascii")
                                    await websocket.send_json({"type": "audio", "data": b64})
                    if response.tool_call and response.tool_call.function_calls:
                        await event_bus.broadcast(
                            AgentVisualEvent(agent="system", action="thinking_start", detail="Gemini Live ejecutando herramienta...")
                        )
                        fn_responses = []
                        for fc in response.tool_call.function_calls:
                            args = dict(fc.args) if fc.args else {}
                            result_str = await asyncio.to_thread(_execute_tool, fc.name, args)
                            fn_responses.append(
                                types.FunctionResponse(
                                    id=fc.id,
                                    name=fc.name,
                                    response={"result": result_str},
                                )
                            )
                        await session.send_tool_response(function_responses=fn_responses)
                        await event_bus.broadcast(
                            AgentVisualEvent(agent="system", action="thinking_end", detail="Acción completada.")
                        )

            await asyncio.gather(client_to_gemini(), gemini_to_client())
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": f"Gemini Live error: {exc}"})
        except Exception:
            pass
