"""Herramientas de la oficina 3D: llamar a un agente al escritorio del CEO o ver su pantalla.

No tienen efectos externos; solo animan la oficina. Las decide el LLM igual que las demás.
"""

from langchain_core.tools import tool

from src.events import event_bus
from src.schemas import AgentVisualEvent, OfficeAgentInput
from src.state.office_state import office_state


@tool(args_schema=OfficeAgentInput)
def summon_agent_to_ceo(agent_name: str) -> str:
    """Oficina 3D: llama a Lisa, Michael o Daniel para que camine al escritorio del CEO y espere órdenes.
    Úsala cuando el usuario pida 'llama a…', 'ven…', 'trae a…'."""
    event_bus.emit_sync(
        AgentVisualEvent(agent=agent_name, action="walk_to_ceo", detail=f"{agent_name.capitalize()} camina hacia el CEO.")
    )
    event_bus.emit_sync(
        AgentVisualEvent(agent=agent_name, action="stay_at_ceo", detail=f"{agent_name.capitalize()} espera instrucciones.")
    )
    return f"{agent_name.capitalize()} está frente al CEO esperando instrucciones."


@tool
def send_agents_to_work() -> str:
    """Oficina 3D: los agentes que están frente al CEO regresan a sus cubículos a trabajar.
    Úsala con 'vayan a trabajar', 'a trabajar', 'regresen a sus puestos'."""
    for name in ("lisa", "michael", "daniel"):
        event_bus.emit_sync(
            AgentVisualEvent(agent=name, action="walk_to_cubicle", detail=f"{name.capitalize()} regresa a su cubículo.")
        )
    return "Lisa, Michael y Daniel regresaron a sus cubículos a trabajar."


@tool(args_schema=OfficeAgentInput)
def show_agent_screen(agent_name: str) -> str:
    """Oficina 3D: el CEO acompaña al agente a su cubículo y abre su pantalla a pantalla completa
    (bitácora, razonamiento y trabajo reciente). Úsala con 'muéstrame qué está haciendo…'."""
    event_bus.emit_sync(
        AgentVisualEvent(
            agent=agent_name,
            action="ceo_walk_to_cubicle",
            detail=f"El CEO acompaña a {agent_name.capitalize()} a su puesto.",
            payload={"target_agent": agent_name},
        )
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent=agent_name,
            action="open_agent_screen",
            detail=f"Pantalla de {agent_name.capitalize()} en pantalla completa.",
            payload={
                "target_agent": agent_name,
                "notes": [],
                "logs": event_bus.snapshot_logs(),
                "reasoning": event_bus.get_reasoning(agent_name),
                "office_state": office_state.get_snapshot(),
            },
        )
    )
    return f"Pantalla de {agent_name.capitalize()} abierta en la oficina 3D."
