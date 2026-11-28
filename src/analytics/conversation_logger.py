"""Registro de conversaciones con embeddings para análisis t-SNE (Ruta Transversal)."""

import json
from datetime import datetime, timezone
from typing import Any
import numpy as np
from sklearn.manifold import TSNE

from src.config import settings
from src.rag.vector_store import knowledge_base


def log_conversation(
    user_id: str,
    channel: str,
    user_message: str,
    assistant_reply: str,
    delegated_agents: list[str],
) -> None:
    settings.conversations_log_path.parent.mkdir(parents=True, exist_ok=True)
    emb = knowledge_base.embeddings.embed_query(user_message)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "channel": channel,
        "user_message": user_message,
        "assistant_reply": assistant_reply[:500],
        "delegated_agents": delegated_agents,
        "embedding": emb,
    }
    with settings.conversations_log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def compute_tsne_projection() -> dict[str, Any]:
    if not settings.conversations_log_path.exists():
        return {"points": [], "count": 0, "message": "Aún no hay conversaciones registradas."}

    rows = []
    with settings.conversations_log_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    if len(rows) < 2:
        return {
            "points": [
                {
                    "x": 0.0,
                    "y": 0.0,
                    "label": r["user_message"][:60],
                    "channel": r["channel"],
                    "agents": r["delegated_agents"],
                }
                for r in rows
            ],
            "count": len(rows),
            "message": "Se necesitan al menos 2 conversaciones para proyección t-SNE.",
        }

    matrix = np.array([r["embedding"] for r in rows], dtype=np.float32)
    perplexity = min(5, max(1, len(rows) - 1))
    coords = TSNE(n_components=2, perplexity=perplexity, random_state=42).fit_transform(matrix)

    points = []
    for idx, r in enumerate(rows):
        points.append(
            {
                "x": float(coords[idx, 0]),
                "y": float(coords[idx, 1]),
                "label": r["user_message"][:80],
                "channel": r["channel"],
                "agents": r["delegated_agents"],
            }
        )
    return {"points": points, "count": len(points), "message": "Proyección t-SNE calculada."}
