"""Registro de cada turno de conversación para el análisis t-SNE (Ruta Transversal A).

Cada mensaje procesado por la API (WhatsApp, Telegram, web, OpenClaw) se guarda con:
canal, mensaje del usuario, respuesta, herramientas que decidió el LLM, resultado
(`outcome`) y latencia. Destino:
  * tabla `conversation_turns` en PostgreSQL (la misma base de PostgresSaver), y
  * `data/conversations_log.jsonl` como respaldo local / dataset del notebook.

Los embeddings NO se calculan aquí (no queremos sumar latencia al usuario): los
calcula el notebook o el endpoint `/api/analytics/tsne`, con caché en disco.
"""

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any

from src.config import settings

_DDL = """
CREATE TABLE IF NOT EXISTS conversation_turns (
    id            BIGSERIAL PRIMARY KEY,
    ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
    thread_id     TEXT NOT NULL,
    channel       TEXT NOT NULL,
    user_hash     TEXT NOT NULL,
    user_message  TEXT NOT NULL,
    reply         TEXT NOT NULL,
    tools         JSONB NOT NULL DEFAULT '[]',
    outcome       TEXT NOT NULL,
    latency_ms    INTEGER NOT NULL,
    model         TEXT NOT NULL
)
"""
_lock = threading.Lock()
_table_ready = False


def _user_hash(thread_id: str) -> str:
    """Seudonimiza el número/ID: el análisis no necesita saber quién es la persona."""
    return hashlib.sha256(thread_id.encode()).hexdigest()[:12]


def _write_postgres(rec: dict[str, Any]) -> None:
    global _table_ready
    import psycopg

    with psycopg.connect(settings.database_url, autocommit=True, connect_timeout=8) as conn:
        if not _table_ready:
            conn.execute(_DDL)
            _table_ready = True
        conn.execute(
            "INSERT INTO conversation_turns (ts, thread_id, channel, user_hash, user_message, reply, tools,"
            " outcome, latency_ms, model) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                rec["ts"], rec["thread_id"], rec["channel"], rec["user_hash"], rec["user_message"],
                rec["reply"], json.dumps(rec["tools"]), rec["outcome"], rec["latency_ms"], rec["model"],
            ),
        )


def _write(rec: dict[str, Any]) -> None:
    with _lock:
        settings.conversations_log_path.parent.mkdir(parents=True, exist_ok=True)
        with settings.conversations_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if settings.database_url:
        try:
            _write_postgres(rec)
        except Exception as exc:  # noqa: BLE001
            from src.observability import log_warn

            log_warn(f"No se pudo guardar el turno en PostgreSQL ({type(exc).__name__}); quedó en JSONL.")


def log_turn(
    *,
    thread_id: str,
    channel: str,
    user_message: str,
    reply: str,
    tools: list[str],
    outcome: str,
    latency_ms: int,
    model: str,
) -> None:
    """Guarda el turno en segundo plano (no bloquea la respuesta al usuario)."""
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "thread_id": thread_id,
        "channel": channel,
        "user_hash": _user_hash(thread_id),
        "user_message": user_message,
        "reply": reply[:2000],
        "tools": tools,
        "outcome": outcome,
        "latency_ms": latency_ms,
        "model": model,
    }
    threading.Thread(target=_write, args=(rec,), daemon=True).start()


def load_turns() -> list[dict[str, Any]]:
    """Lee los turnos desde PostgreSQL si está configurado; si no, desde el JSONL."""
    if settings.database_url:
        try:
            import psycopg
            from psycopg.rows import dict_row

            with psycopg.connect(settings.database_url, row_factory=dict_row, connect_timeout=8) as conn:
                rows = conn.execute("SELECT * FROM conversation_turns ORDER BY ts").fetchall()
                for r in rows:
                    r["ts"] = r["ts"].isoformat()
                return rows
        except Exception:  # noqa: BLE001
            pass
    if not settings.conversations_log_path.exists():
        return []
    rows = []
    for line in settings.conversations_log_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "user_message" in row and "outcome" in row:
                rows.append(row)
    return rows


def compute_tsne_projection() -> dict[str, Any]:
    """Proyección t-SNE + clústeres KMeans en vivo para el panel de la oficina 3D."""
    import numpy as np
    from sklearn.cluster import KMeans
    from sklearn.manifold import TSNE

    from src.rag.vector_store import knowledge_base

    rows = load_turns()
    if len(rows) < 5:
        return {"points": [], "count": len(rows), "message": "Se necesitan al menos 5 conversaciones."}
    texts = [r["user_message"] for r in rows]
    matrix = np.array(knowledge_base.embeddings.embed_documents(texts), dtype=np.float32)
    perplexity = float(max(2, min(30, (len(rows) - 1) // 3)))
    coords = TSNE(n_components=2, perplexity=perplexity, random_state=42, init="pca").fit_transform(matrix)
    k = max(2, min(8, len(rows) // 8))
    labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(matrix)
    points = [
        {
            "x": float(coords[i, 0]),
            "y": float(coords[i, 1]),
            "cluster": int(labels[i]),
            "label": r["user_message"][:80],
            "channel": r["channel"],
            "outcome": r["outcome"],
            "agents": r.get("tools", []),
        }
        for i, r in enumerate(rows)
    ]
    return {"points": points, "count": len(points), "clusters": k, "message": "Proyección t-SNE calculada."}
