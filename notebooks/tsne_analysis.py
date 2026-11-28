"""Script/Notebook anexo para análisis de clústeres de conversaciones con t-SNE (Ruta Transversal)."""

import json
from pathlib import Path
import numpy as np
from sklearn.manifold import TSNE

LOG_PATH = Path(__file__).resolve().parent.parent / "data" / "conversations_log.jsonl"


def run_tsne() -> None:
    if not LOG_PATH.exists():
        print(f"No existe {LOG_PATH}. Ejecuta primero algunas consultas en /chat.")
        return

    rows = [json.loads(line) for line in LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) < 2:
        print(f"Solo hay {len(rows)} conversación(es). Se requieren al menos 2 para t-SNE.")
        return

    embeddings = np.array([r["embedding"] for r in rows], dtype=np.float32)
    perplexity = min(5, max(1, len(rows) - 1))
    coords = TSNE(n_components=2, perplexity=perplexity, random_state=42).fit_transform(embeddings)

    print("=== PROYECCIÓN t-SNE DE CONVERSACIONES ===")
    for i, r in enumerate(rows):
        print(
            f"[{i}] ({coords[i, 0]:+.2f}, {coords[i, 1]:+.2f}) "
            f"| Canal={r['channel']} | Agentes={r['delegated_agents']} | Msg={r['user_message'][:60]}"
        )


if __name__ == "__main__":
    run_tsne()
