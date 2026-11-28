# Módulo 3 — Tecnoquímicas AI: Oficina 3D de Partículas & CEO Multi-Agente

Sistema multi-agente productizado (Ruta A + Integración WhatsApp + OpenClaw Bridge + t-SNE + Interfaz 3D Futurista).

## Arquitectura Implementada

1. **Orquestador CEO (LangChain 1.x — Ruta A):**
   - `init_chat_model` (compatible con `ollama:llama3.2` local u `openai:gpt-4o-mini` en producción)
   - `create_agent` con esquemas Pydantic estrictos (`src/schemas.py`)
   - `HumanInTheLoopMiddleware` (pausa crítica cuando el CEO necesita llamar/alertar al dueño por WhatsApp)
   - `dynamic_prompt` (inyección dinámica de contexto RAG de Tecnoquímicas S.A.)
   - `RecursiveCharacterTextSplitter` + `InMemoryVectorStore` sobre `data/knowledge_base.txt`
   - `PostgresSaver` (con respaldo automático a `MemorySaver` si no hay PostgreSQL local)

2. **Agentes Especializados y Locomoción 3D:**
   - **CEO (Silueta de Partículas Futurista):** Sigue en tiempo real los movimientos del usuario frente a la cámara web usando MediaPipe PoseLandmarker y entiende instrucciones por voz en tiempo real (`Web Speech API`).
   - **Lisa (Comunicaciones):** Se levanta de su cubículo, camina hasta el escritorio del CEO y envía mensajes por **WhatsApp** o **Correo Electrónico** (`src/tools/lisa_comms.py`).
   - **Michael (Inteligencia Competitiva):** Realiza **Web Scraping** (`httpx` + `BeautifulSoup4`), redacta informes comparativos contra Tecnoquímicas y camina desde su cubículo para entregarlos al CEO (`src/tools/michael_scraper.py`).
   - **Núcleo Neuronal 3D de Fondo:** Inspirado en `modulo1-knowledge-core`, aparece únicamente en el fondo cuando el sistema está pensando (`thinking_start` / `thinking_end`).

3. **Integraciones Listas para Producción (Actualmente en Modo Simulación Segura):**
   - **WhatsApp Cloud API:** `GET/POST /webhook/whatsapp` y simulador local `POST /api/whatsapp/simulate`.
   - **OpenClaw Bridge:** `GET /api/openclaw/status`, `POST /api/openclaw/webhook` y manifiesto en `openclaw/SKILL.md`.
   - **Analítica t-SNE (Ruta Transversal):** Registro en `data/conversations_log.jsonl`, endpoint `GET /api/analytics/tsne` y script `notebooks/tsne_analysis.py`.

## Ejecución Rápida

```bash
# 1. Instalar dependencias
uv sync

# 2. Iniciar servidor FastAPI + Oficina 3D + WebSocket
uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Abre en tu navegador: `http://127.0.0.1:8000`

## Pasar a Producción (Aprovisionamiento de APIs)

Copia `.env.example` a `.env` y completa:
- `WHATSAPP_SIMULATION_MODE=false`, `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `OWNER_WHATSAPP_NUMBER`
- `EMAIL_SIMULATION_MODE=false`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`
- `DATABASE_URL` (PostgreSQL para `PostgresSaver`)
- `OPENAI_API_KEY` (opcional si deseas usar modelos OpenAI en lugar de Ollama local)

## Pruebas y t-SNE

```bash
uv run pytest -v
uv run python notebooks/tsne_analysis.py
```
