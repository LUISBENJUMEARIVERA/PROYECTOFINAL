"""Herramientas de Daniel (Cubículo CONTRATACIONES): Contratación dinámica, expansión 3D y diseño."""

import uuid
from langchain_core.tools import tool

from src.events import event_bus
from src.schemas import (
    AddFloorInput,
    AgentVisualEvent,
    HireAgentInput,
    HireDepartmentInput,
    UpdateEnvironmentInput,
)
from src.state.office_state import office_state

AGENT_COLORS = ["#F472B6", "#34D399", "#60A5FA", "#FB923C", "#2DD4BF", "#E879F9"]


@tool(args_schema=AddFloorInput)
def add_office_floor_and_elevator(floor_name: str = "Piso 2 — Expansión Corporativa") -> str:
    """Construye un nuevo piso en la oficina 3D e instala un ascensor animado con persistencia."""
    new_floor = office_state.add_floor(floor_name)
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="add_floor_elevator",
            detail=f"Se construyó el Piso {new_floor} ({floor_name}) con ascensor 3D animado.",
            payload={
                "floor": new_floor,
                "floor_name": floor_name,
                "environment": office_state.state["environment"],
            },
        )
    )
    return f"Piso {new_floor} ('{floor_name}') construido e integrado con ascensor animado en tiempo real."


@tool(args_schema=UpdateEnvironmentInput)
def update_office_environment(
    floor_style: str = "porcelanato",
    ambient_accent: str = "#00E5BC",
    wall_style: str = "glass",
) -> str:
    """Aplica cambios arquitectónicos/visuales en tiempo real a la oficina 3D con persistencia."""
    env = office_state.update_environment(
        floor_style=floor_style,
        ambient_accent=ambient_accent,
        wall_style=wall_style,
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="ceo",
            action="update_environment",
            detail=f"Diseño 3D actualizado en tiempo real: piso '{floor_style}', acento '{ambient_accent}'.",
            payload={"environment": env},
        )
    )
    return (
        f"Entorno 3D actualizado y guardado con persistencia: piso en '{floor_style}', "
        f"paredes '{wall_style}' y acento '{ambient_accent}'."
    )


@tool(args_schema=HireAgentInput)
def hire_specialized_agent(
    name: str,
    role: str,
    department: str = "Operaciones Especiales",
    system_prompt: str = "",
    tools: list[str] | None = None,
    floor: int = 1,
) -> str:
    """Daniel (Contrataciones): Contrata un agente especializado, le asigna prompt, herramientas y cubículo 3D."""
    event_bus.record_reasoning(
        "daniel",
        "DISEÑO DE ROL",
        f"Definiendo perfil '{role}' para {name} en {department}. Evaluando capacidad del Piso {floor} y herramientas: {tools or []}.",
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="walk_to_ceo",
            detail=f"Daniel sale de CONTRATACIONES para presentar la contratación de {name} ({role}).",
        )
    )

    on_floor = [a for a in office_state.state["hired_agents"] if a.get("floor", 1) == floor]
    target_floor = floor
    if len(on_floor) >= 4:
        target_floor = office_state.add_floor(f"Piso {office_state.state['environment']['floors_count'] + 1} — {department}")
        event_bus.emit_sync(
            AgentVisualEvent(
                agent="daniel",
                action="add_floor_elevator",
                detail=f"Espacio lleno en Piso {floor}. Se expandió al Piso {target_floor} con ascensor.",
                payload={"floor": target_floor, "environment": office_state.state["environment"]},
            )
        )

    x, z = office_state.next_slot_for_floor(target_floor)
    color = AGENT_COLORS[len(office_state.state["hired_agents"]) % len(AGENT_COLORS)]
    agent_record = {
        "id": f"agent-{uuid.uuid4().hex[:6]}",
        "name": name,
        "role": role,
        "department": department,
        "floor": target_floor,
        "x": x,
        "z": z,
        "color": color,
        "system_prompt": system_prompt or f"Eres {name}, {role} en Tecnoquímicas S.A.",
        "tools": tools or [],
    }
    saved = office_state.add_agent(agent_record)

    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="spawn_agent",
            detail=f"Daniel ubicó a {saved['name']} ({saved['role']}) en el Piso {target_floor} con herramientas: {', '.join(saved['tools']) or 'estándar'}.",
            payload=saved,
        )
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="walk_to_cubicle",
            detail="Daniel regresa a su cubículo de CONTRATACIONES.",
        )
    )
    return (
        f"[Daniel - Contrataciones] Contraté y ubiqué en el Piso {target_floor} a {saved['name']} "
        f"como {saved['role']}. Prompt inicial configurado y herramientas habilitadas: "
        f"{', '.join(saved['tools']) or 'generales'}."
    )


@tool(args_schema=HireDepartmentInput)
def hire_department_team(
    department_name: str,
    create_new_floor: bool = True,
    members: list[dict] | None = None,
) -> str:
    """Daniel (Contrataciones): Contrata un departamento completo, construye piso + ascensor si aplica y asigna flujo."""
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="walk_to_ceo",
            detail=f"Daniel coordina con el CEO la creación del departamento completo: {department_name}.",
        )
    )

    target_floor = office_state.state["environment"].get("floors_count", 1)
    if create_new_floor:
        target_floor = office_state.add_floor(f"Piso {target_floor + 1} — {department_name}")
        event_bus.emit_sync(
            AgentVisualEvent(
                agent="daniel",
                action="add_floor_elevator",
                detail=f"Agente de Construcción creó el Piso {target_floor} para {department_name} con ascensor 3D.",
                payload={"floor": target_floor, "environment": office_state.state["environment"]},
            )
        )

    team_spec = members if members else _default_department_blueprint(department_name)
    created_names = []
    for m in team_spec:
        x, z = office_state.next_slot_for_floor(target_floor)
        color = AGENT_COLORS[len(office_state.state["hired_agents"]) % len(AGENT_COLORS)]
        rec = {
            "id": f"agent-{uuid.uuid4().hex[:6]}",
            "name": m["name"],
            "role": m["role"],
            "department": department_name,
            "floor": target_floor,
            "x": x,
            "z": z,
            "color": color,
            "system_prompt": m["system_prompt"],
            "tools": m["tools"],
        }
        saved = office_state.add_agent(rec)
        created_names.append(f"{saved['name']} ({saved['role']})")
        event_bus.emit_sync(
            AgentVisualEvent(
                agent="daniel",
                action="spawn_agent",
                detail=f"{saved['name']} instalado en Piso {target_floor} | Herramientas: {', '.join(saved['tools'])}",
                payload=saved,
            )
        )

    event_bus.emit_sync(
        AgentVisualEvent(
            agent="daniel",
            action="walk_to_cubicle",
            detail="Daniel regresa a CONTRATACIONES tras desplegar el departamento.",
        )
    )
    return (
        f"[Daniel - Contrataciones] Departamento '{department_name}' desplegado en el Piso {target_floor} "
        f"(con ascensor animado): " + "; ".join(created_names) + "."
    )


def _default_department_blueprint(department_name: str) -> list[dict]:
    dep = department_name.lower()
    if "community" in dep or "marketing" in dep or "redes" in dep or "social" in dep:
        return [
            {
                "name": "Sofía",
                "role": "Estratega & Copywriter TQ",
                "system_prompt": "Defines parrilla de contenido y copies de alto impacto para Tecnoquímicas S.A. y pasas brief al equipo.",
                "tools": ["calendar", "gmail", "knowledge_base"],
            },
            {
                "name": "Mateo",
                "role": "Diseñador Gráfico Canva",
                "system_prompt": "Recibes el brief de Sofía y generas piezas gráficas de marca TQ usando Canva.",
                "tools": ["canva", "brand_kit"],
            },
            {
                "name": "Valentina",
                "role": "Productora de Video & Reels",
                "system_prompt": "Creas guiones y videos cortos de producto TQ para redes sociales.",
                "tools": ["invideo", "gemini_video"],
            },
            {
                "name": "Andrés",
                "role": "Community Responder",
                "system_prompt": "Respondes comentarios y mensajes de la comunidad coordinado con Lisa.",
                "tools": ["whatsapp", "social_comments", "gmail"],
            },
        ]
    return [
        {
            "name": "Camila",
            "role": f"Líder de {department_name}",
            "system_prompt": f"Coordinas el flujo operativo del departamento {department_name}.",
            "tools": ["calendar", "gmail"],
        },
        {
            "name": "Sebastián",
            "role": f"Especialista de Ejecución ({department_name})",
            "system_prompt": f"Ejecutas entregables especializados para {department_name}.",
            "tools": ["canva", "whatsapp"],
        },
    ]
