"""Bus de eventos en tiempo real para sincronizar los agentes LangChain con la oficina 3D."""

import asyncio
from typing import Any
from fastapi import WebSocket
from src.schemas import AgentVisualEvent


class OfficeEventBus:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._turn_events: list[AgentVisualEvent] = []
        self._whatsapp_outbox: list[dict[str, Any]] = []
        self._email_outbox: list[dict[str, Any]] = []
        self._reports_archive: list[dict[str, Any]] = []
        self._pending_hitl: dict[str, dict[str, Any]] = {}
        self._agent_reasoning: dict[str, list[dict[str, str]]] = {
            "ceo": [],
            "lisa": [],
            "michael": [],
            "daniel": [],
        }

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._loop = asyncio.get_running_loop()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    def reset_turn_events(self) -> None:
        self._turn_events = []

    def get_turn_events(self) -> list[AgentVisualEvent]:
        return list(self._turn_events)

    def emit_sync(self, event: AgentVisualEvent) -> None:
        """Registra el evento y lo difunde por WebSocket desde cualquier hilo o loop."""
        self._turn_events.append(event)
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event))
        except RuntimeError:
            if self._loop and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast(event), self._loop)

    async def broadcast(self, event: AgentVisualEvent) -> None:
        dead: list[WebSocket] = []
        payload = event.model_dump()
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)

    def record_whatsapp(self, record: dict[str, Any]) -> None:
        self._whatsapp_outbox.append(record)

    def record_email(self, record: dict[str, Any]) -> None:
        self._email_outbox.append(record)

    def record_report(self, record: dict[str, Any]) -> None:
        self._reports_archive.append(record)

    def set_pending_hitl(self, user_id: str, data: dict[str, Any]) -> None:
        self._pending_hitl[user_id] = data

    def pop_pending_hitl(self, user_id: str) -> dict[str, Any] | None:
        return self._pending_hitl.pop(user_id, None)

    def get_pending_hitl(self, user_id: str) -> dict[str, Any] | None:
        return self._pending_hitl.get(user_id)

    def record_reasoning(self, agent: str, phase: str, thought: str) -> None:
        ag = agent.lower()
        self._agent_reasoning.setdefault(ag, []).append(
            {"phase": phase, "thought": thought}
        )
        self._agent_reasoning[ag] = self._agent_reasoning[ag][-25:]

    def get_reasoning(self, agent: str) -> list[dict[str, str]]:
        return list(self._agent_reasoning.get(agent.lower(), []))

    def snapshot_logs(self) -> dict[str, Any]:
        return {
            "whatsapp_outbox": self._whatsapp_outbox[-30:],
            "email_outbox": self._email_outbox[-30:],
            "reports": self._reports_archive[-20:],
            "pending_hitl": self._pending_hitl,
            "reasoning": self._agent_reasoning,
        }


event_bus = OfficeEventBus()
