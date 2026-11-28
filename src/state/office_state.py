"""Persistencia en disco (data/office_state.json) para pisos, materiales y agentes contratados."""

import json
from pathlib import Path
from typing import Any
from src.config import ROOT_DIR

STATE_PATH = ROOT_DIR / "data" / "office_state.json"

DEFAULT_STATE: dict[str, Any] = {
    "environment": {
        "floor_style": "cyber_grid",
        "ambient_accent": "#00E5BC",
        "wall_style": "glass",
        "floors_count": 1,
        "has_elevator": False,
        "floor_names": ["Piso 1 — Dirección Ejecutiva"],
    },
    "hired_agents": [],
}


class OfficeStateManager:
    def __init__(self, path: Path = STATE_PATH) -> None:
        self.path = path
        self.state: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                # Garantizar llaves mínimas
                env = {**DEFAULT_STATE["environment"], **data.get("environment", {})}
                return {"environment": env, "hired_agents": data.get("hired_agents", [])}
            except Exception:
                pass
        return json.loads(json.dumps(DEFAULT_STATE))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_snapshot(self) -> dict[str, Any]:
        return self.state

    def next_slot_for_floor(self, floor: int) -> tuple[float, float]:
        """Calcula una coordenada (x, z) libre para un nuevo cubículo en el piso dado."""
        on_floor = [a for a in self.state["hired_agents"] if a.get("floor", 1) == floor]
        idx = len(on_floor)
        # Slots distribuidos ordenadamente alrededor del pasillo
        slots = [
            (-6.5, 2.5),
            (6.5, 2.5),
            (-6.5, -7.8),
            (6.5, -7.8),
            (-11.8, -2.5),
            (11.8, -2.5),
        ]
        if idx < len(slots):
            return slots[idx]
        row = idx // 4
        col = idx % 4
        return (-9.0 + col * 6.0, -7.5 - row * 5.2)

    def add_agent(self, agent_data: dict[str, Any]) -> dict[str, Any]:
        # Evitar duplicados por nombre
        existing = [a for a in self.state["hired_agents"] if a["name"].lower() == agent_data["name"].lower()]
        if existing:
            return existing[0]
        self.state["hired_agents"].append(agent_data)
        self.save()
        return agent_data

    def add_floor(self, floor_name: str) -> int:
        env = self.state["environment"]
        env["floors_count"] = int(env.get("floors_count", 1)) + 1
        env["has_elevator"] = True
        names = env.setdefault("floor_names", ["Piso 1 — Dirección Ejecutiva"])
        names.append(floor_name)
        self.save()
        return env["floors_count"]

    def update_environment(
        self,
        floor_style: str | None = None,
        ambient_accent: str | None = None,
        wall_style: str | None = None,
    ) -> dict[str, Any]:
        env = self.state["environment"]
        if floor_style:
            env["floor_style"] = floor_style
        if ambient_accent:
            env["ambient_accent"] = ambient_accent
        if wall_style:
            env["wall_style"] = wall_style
        self.save()
        return env


office_state = OfficeStateManager()
