"""Espera a que el servidor esté listo y abre la oficina 3D y la consola en el navegador.

Uso (lo llama run.bat):  uv run python scripts/open_ui.py 8000
"""

import sys
import time
import webbrowser

import httpx

port = sys.argv[1] if len(sys.argv) > 1 else "8000"
base = f"http://127.0.0.1:{port}"

for _ in range(120):  # hasta 2 minutos (la primera vez vectoriza la base de conocimiento)
    try:
        if httpx.get(f"{base}/health", timeout=2).status_code == 200:
            break
    except httpx.HTTPError:
        pass
    time.sleep(1)

webbrowser.open(f"{base}/")  # oficina 3D: los agentes caminan según lo que decide el LLM
time.sleep(1)
webbrowser.open(f"{base}/consola")  # tras bambalinas: cada decisión, herramienta y latencia
