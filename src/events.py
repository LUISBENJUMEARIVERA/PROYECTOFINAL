"""Bus de eventos en tiempo real.

Sincroniza lo que hacen los agentes LangChain con:
  * la oficina 3D (`/`), que anima a los agentes,
  * la consola "tras bambalinas" (`/consola`), que muestra cada paso del agente,
  * la terminal, con logs de colores (ver `src/observability.py`).

Los eventos de cada petición se guardan en un `ContextVar`, así dos usuarios que
escriben al mismo tiempo (p. ej. el profesor por WhatsApp y alguien por Telegram)
no mezclan sus eventos.
"""

import asyncio
import contextvars
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket

from src.schemas import AgentVisualEvent

# Quién está hablando en este turno (canal, user_id): lo usan herramientas que responden después.
current_requester: contextvars.ContextVar[dict | None] = contextvars.ContextVar("current_requester", default=None)

_turn_events: contextvars.ContextVar[list[AgentVisualEvent] | None] = contextvars.ContextVar(
    "turn_events", default=None
)


class OfficeEventBus:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._whatsapp_outbox: list[dict[str, Any]] = []
        self._email_outbox: list[dict[str, Any]] = []
        self._reports_archive: list[dict[str, Any]] = []
        self._traces: list[dict[str, Any]] = []
        self._agent_reasoning: dict[str, list[dict[str, str]]] = {
            "ceo": [],
            "lisa": [],
            "michael": [],
            "daniel": [],
        }

    # ------------------------------------------------------------------ ciclo
    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Se llama al arrancar FastAPI para poder emitir desde hilos de trabajo."""
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._loop = asyncio.get_running_loop()
        self._connections.add(ws)
        # La consola recibe el historial reciente al conectarse.
        for trace in self._traces[-60:]:
            await ws.send_json({"agent": "system", "action": "trace", "detail": "", "payload": trace})

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    # ------------------------------------------------------------- por turno
    def reset_turn_events(self) -> None:
        _turn_events.set([])

    def get_turn_events(self) -> list[AgentVisualEvent]:
        return list(_turn_events.get() or [])

    # ---------------------------------------------------------------- emisión
    def emit_sync(self, event: AgentVisualEvent) -> None:
        """Registra el evento del turno y lo difunde por WebSocket desde cualquier hilo."""
        events = _turn_events.get()
        if events is not None:
            events.append(event)
        self._schedule(self.broadcast(event.model_dump()))

    def trace(self, kind: str, **data: Any) -> None:
        """Paso del pipeline (canal → LLM → herramienta → respuesta) para la consola en vivo."""
        record = {"ts": datetime.now(timezone.utc).isoformat(), "kind": kind, **data}
        self._traces.append(record)
        self._traces = self._traces[-300:]
        self._schedule(
            self.broadcast({"agent": "system", "action": "trace", "detail": kind, "payload": record})
        )

    def _schedule(self, coro: Any) -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(coro)
            return
        except RuntimeError:
            pass
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, self._loop)
        else:
            coro.close()

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)

    # ------------------------------------------------------------- bitácoras
    def record_whatsapp(self, record: dict[str, Any]) -> None:
        self._whatsapp_outbox.append(record)

    def record_email(self, record: dict[str, Any]) -> None:
        self._email_outbox.append(record)

    def record_report(self, record: dict[str, Any]) -> None:
        self._reports_archive.append(record)

    def record_reasoning(self, agent: str, phase: str, thought: str) -> None:
        ag = agent.lower()
        self._agent_reasoning.setdefault(ag, []).append({"phase": phase, "thought": thought})
        self._agent_reasoning[ag] = self._agent_reasoning[ag][-25:]

    def get_reasoning(self, agent: str) -> list[dict[str, str]]:
        return list(self._agent_reasoning.get(agent.lower(), []))

    def snapshot_logs(self) -> dict[str, Any]:
        from src.agents.approvals import approvals

        return {
            "whatsapp_outbox": self._whatsapp_outbox[-30:],
            "email_outbox": self._email_outbox[-30:],
            "reports": self._reports_archive[-20:],
            "pending_hitl": approvals.as_dict(),
            "reasoning": self._agent_reasoning,
            "traces": self._traces[-80:],
        }


event_bus = OfficeEventBus()
