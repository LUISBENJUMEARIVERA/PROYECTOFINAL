# CEO Virtual Multi-Agente · Tecnoquímicas S.A.

Asistente corporativo de **Tecnoquímicas S.A.** (Cali, Valle del Cauca) que atiende por **WhatsApp** y **Telegram**. Es un agente **LangChain 1.x** con Function Calling estricto (esquemas Pydantic), RAG sobre la información auditada de la empresa, memoria persistente en **PostgreSQL** y aprobación humana (**Human-in-the-Loop**) para cualquier comunicación externa. Se expone como API REST con **FastAPI**.

> Maestría · Módulo 3 — Productización, despliegue avanzado y sistemas agénticos · **Ruta A** · Vía 2 (servidor de integración propio) · Ruta transversal t-SNE.

- 📄 Informe técnico: [`docs/informe_tecnico.pdf`](docs/informe_tecnico.pdf) ([versión Markdown](docs/informe_tecnico.md))
- 🗺️ Arquitectura: [`docs/arquitectura.svg`](docs/arquitectura.svg)
- 📊 Análisis t-SNE: [`notebooks/analisis_tsne_conversaciones.ipynb`](notebooks/analisis_tsne_conversaciones.ipynb) · [`docs/tsne/RESULTADOS.md`](docs/tsne/RESULTADOS.md)
- 🎤 Guion de la sustentación: [`docs/GUION_SUSTENTACION.md`](docs/GUION_SUSTENTACION.md)

## Arquitectura

![Arquitectura](docs/arquitectura.svg)

| Capa | Implementación |
|---|---|
| LLM | `init_chat_model("google_genai:gemini-3.5-flash")`, con respaldo `gemini-3.5-flash-lite` |
| Agente | `create_agent` + middlewares: `dynamic_prompt` (RAG), `ModelRetry`, `ModelFallback`, `ToolCallLimit`, `Summarization`, `HumanInTheLoop` |
| Herramientas | 12 `@tool` con `args_schema` Pydantic (`src/tools/`, `src/schemas.py`) |
| RAG | `RecursiveCharacterTextSplitter` → `InMemoryVectorStore` + `gemini-embedding-001` (`src/rag/vector_store.py`) |
| Memoria | `PostgresSaver` (Neon) por `thread_id = "<canal>:<usuario>"` |
| Canales | WhatsApp Cloud API (webhook propio) · Telegram (long polling) · web 3D · OpenClaw |
| Observabilidad | Logs de colores en la terminal + `/consola` en vivo por WebSocket + oficina 3D |

### Agentes

| Agente | Herramientas |
|---|---|
| **CEO** | `query_corporate_knowledge` (RAG con fuente), `escalate_to_human_whatsapp` (alerta al dueño) |
| **Lisa** · Comunicaciones | `send_whatsapp_message`, `send_email_message` → 🔐 **requieren aprobación del dueño** |
| **Michael** · Competencia | `scrape_competitor_website`, `generate_competitor_report` |
| **Daniel** · Oficina 3D | `hire_specialized_agent`, `hire_department_team`, `update_office_environment`, `add_office_floor_and_elevator` |
| Oficina 3D | `summon_agent_to_ceo`, `show_agent_screen` |

## Cómo ejecutarlo

Requisitos: Python 3.12+ y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
copy .env.example .env      # y completa las llaves (ver abajo)
uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

En Windows también puedes hacer doble clic en `run.bat`. Busca un puerto libre y abre el navegador.

- Oficina 3D: `http://127.0.0.1:8000/`
- Consola en vivo: `http://127.0.0.1:8000/consola`
- Estado de cada componente: `http://127.0.0.1:8000/health`
- Documentación de la API: `http://127.0.0.1:8000/docs`

Al arrancar, la terminal muestra un banner con el modelo, la memoria (PostgresSaver/MemorySaver), el RAG y el estado de WhatsApp y Telegram. Lo que no esté configurado arranca en **modo simulación**; el sistema siempre levanta.

## Configuración (`.env`)

Todas las variables están documentadas en [`.env.example`](.env.example). Las mínimas:

| Variable | De dónde sale |
|---|---|
| `GOOGLE_API_KEY` | https://aistudio.google.com/apikey |
| `DATABASE_URL` | Neon → *Connect* → connection string (`…?sslmode=require`) |
| `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Meta for Developers → tu app → WhatsApp → *API Setup* |
| `WHATSAPP_APP_SECRET` | App settings → Basic → *App Secret* |
| `WHATSAPP_VERIFY_TOKEN` | Una palabra que tú eliges (la misma va en el panel de Meta) |
| `OWNER_WHATSAPP_NUMBER` | Tu número con código de país: recibe las aprobaciones |
| `TELEGRAM_BOT_TOKEN` | @BotFather → `/newbot` |
| `OWNER_TELEGRAM_CHAT_ID` | Escríbele `/id` a tu bot |

`.env` está en `.gitignore`: nunca se sube.

## Conectar WhatsApp (Meta Cloud API)

1. En [developers.facebook.com](https://developers.facebook.com) crea una app tipo **Business** y agrega el producto **WhatsApp**.
2. En *API Setup* copia el **Phone number ID** y el **access token** (el temporal dura 24 h; para uso continuo, genera el token de un *System User*). En *To*, agrega y verifica los números que podrán chatear con el número de prueba (máximo 5).
3. Expón tu servidor local con un túnel HTTPS:
   ```bash
   cloudflared tunnel --url http://127.0.0.1:8000
   ```
   Copia la URL `https://….trycloudflare.com` que aparece.
4. En *WhatsApp → Configuration → Webhook*: **Callback URL** = `https://<túnel>/webhook/whatsapp` y **Verify token** = el valor de `WHATSAPP_VERIFY_TOKEN`. Pulsa *Verify and save*: la terminal mostrará `Webhook de WhatsApp verificado por Meta ✔`.
5. Suscríbete al campo **messages**.
6. En `.env` deja `WHATSAPP_SIMULATION_MODE=false` y reinicia.

El webhook valida la firma `X-Hub-Signature-256`, descarta mensajes duplicados, responde 200 de inmediato y procesa en segundo plano.

## Conectar Telegram (respaldo, sin túnel)

1. @BotFather → `/newbot` → pega el token en `TELEGRAM_BOT_TOKEN`.
2. Reinicia el servidor y escríbele `/id` a tu bot. Pega el número en `OWNER_TELEGRAM_CHAT_ID` para recibir también ahí las aprobaciones.

## Uso desde el chat

| Mensaje | Efecto |
|---|---|
| `/start` | Bienvenida |
| `/nuevo` | Borra la memoria de tu conversación (thread) |
| `/id` | Muestra tu ID de chat |
| *(dueño)* `SI K7Q2` | Aprueba el envío pendiente con ese código |
| *(dueño)* `NO K7Q2 motivo` | Lo rechaza; el agente se lo explica al usuario |

Si solo hay una aprobación pendiente, el dueño puede responder simplemente `sí` o `no`.

## Capacidades avanzadas

| Capacidad | Cómo se usa | Control |
|---|---|---|
| **Notas de voz** (WhatsApp) | Envía un audio. Gemini lo transcribe, el agente responde por escrito **y con nota de voz** (voz colombiana, edge-tts) | — |
| **Foto en vivo de la oficina 3D** | "Mándame una foto de lo que estás haciendo" → `send_office_photo` captura el cuadro actual de Three.js y lo envía como imagen | Requiere la pestaña de la oficina abierta |
| **Correo real** | `send_email_message` por SMTP (Gmail con contraseña de aplicación) | HITL: el dueño aprueba en Telegram |
| **Publicar en Instagram** | "Lisa, publica un post sobre…" → `publish_instagram_post` diseña una tarjeta 1080×1080 y publica con Instagram Graph API | HITL + nota de demo académica añadida por código |
| **Oficina 3D** | Daniel construye pisos con ascensor, contrata agentes, cambia materiales | — |
| **Auto-extensión** | Si piden algo que ninguna herramienta cubre, `request_new_capability` avisa al dueño. Este responde `CREAR <ID>` y **Claude Code** (o Gemini como respaldo) escribe una herramienta LangChain nueva, que pasa una inspección AST y se carga en caliente; luego se re-ejecuta la petición original | Solo el dueño activa; lista blanca de imports; sin archivos, procesos ni `eval` |

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/chat` | `{user_id, message, channel}` → respuesta JSON del agente (`reply`, `tool_calls`, `hitl_required`, `latency_ms`…) |
| GET / POST | `/webhook/whatsapp` | Verificación y mensajes de WhatsApp Cloud API |
| POST | `/api/whatsapp/simulate` | Simula un WhatsApp entrante sin Meta |
| GET | `/api/hitl/pending` | Aprobaciones pendientes |
| POST | `/api/hitl/resolve` | `{code, decision: approve/reject, human_message}` |
| GET | `/health` | Estado de LLM, memoria, RAG y canales |
| GET | `/api/analytics/tsne` | Proyección t-SNE + clústeres en vivo |
| GET | `/api/office/logs`, `/api/office/state` | Bitácoras y estado de la oficina 3D |
| POST | `/api/openclaw/webhook` · GET `/api/openclaw/status` | Puente OpenClaw |
| WS | `/ws/office` | Eventos en tiempo real (oficina 3D y consola) |

Ejemplo:

```bash
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" \
  -d '{"user_id":"+573001112233","message":"¿Qué requisitos piden para ser distribuidor?","channel":"api"}'
```

## Pruebas

```bash
uv run pytest -v
```

## Análisis t-SNE

Cada turno queda en la tabla `conversation_turns` de PostgreSQL (y en `data/conversations_log.jsonl`). El notebook [`notebooks/analisis_tsne_conversaciones.ipynb`](notebooks/analisis_tsne_conversaciones.ipynb) los vectoriza con `gemini-embedding-001`, los proyecta con PCA y t-SNE, los agrupa con KMeans e interpreta los clústeres.

```bash
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/analisis_tsne_conversaciones.ipynb
```

## Estructura

```
src/
  api/main.py               FastAPI: /chat, /health, HITL, consola, WebSocket
  agents/ceo_orchestrator.py  create_agent + middlewares + PostgresSaver
  agents/approvals.py       Aprobaciones Human-in-the-Loop (códigos, SI/NO)
  channels/                 WhatsApp (cliente + webhook), Telegram (polling), entrega
  tools/                    Herramientas por agente (Pydantic args_schema)
  rag/vector_store.py       Splitter + InMemoryVectorStore + embeddings Gemini
  analytics/                Registro de conversaciones y t-SNE en vivo
  observability.py          Logs "tras bambalinas"
  schemas.py                Esquemas Pydantic de herramientas y API
frontend/                   Oficina 3D (index.html) y consola en vivo (consola.html)
data/knowledge_base.txt     Información auditada de TQ (scraping del Módulo 1)
notebooks/                  Análisis t-SNE
docs/                       Informe, arquitectura, guion, resultados t-SNE
tests/                      Pruebas pytest
```
