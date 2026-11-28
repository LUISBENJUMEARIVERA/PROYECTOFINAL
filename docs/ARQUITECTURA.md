# Arquitectura

Este documento describe la arquitectura del CEO virtual de Tecnoquímicas S.A.: los actores externos, los componentes internos, los flujos críticos, el modelo de datos, el despliegue y el modelo de amenazas. Las decisiones que llevaron a esta forma están en [`decisiones/`](decisiones/README.md).

## 1. Vista de contexto

```mermaid
flowchart LR
    U["Usuario final<br/>cliente, distribuidor, profesor"]
    O["Dueño humano<br/>aprueba acciones"]
    subgraph Sistema["CEO virtual TQ"]
        API["FastAPI + agente LangChain"]
    end
    WA["WhatsApp Cloud API"]
    TG["Telegram Bot API"]
    IG["Meta Graph API<br/>Instagram"]
    GM["Google Gemini<br/>LLM, embeddings, imagen"]
    PG[("Neon PostgreSQL")]
    CF["Cloudflare Tunnel"]
    SM["Gmail SMTP"]
    CC["Claude Code CLI"]

    U -- mensajes y notas de voz --> WA
    U -- mensajes --> TG
    WA -- webhook HTTPS --> CF --> API
    API -- respuestas --> WA
    TG <-- long polling --> API
    O <-- aprobaciones HITL --> TG
    API --> GM
    API --> PG
    API --> SM
    API --> IG
    API -- genera herramientas --> CC
```

El sistema expone un único proceso FastAPI. WhatsApp entra por webhook a través de un túnel HTTPS. Telegram funciona por long polling saliente, sin exponer puertos. Gemini cubre el razonamiento, los embeddings, la transcripción de audio y la generación de imágenes. El dueño recibe las aprobaciones por Telegram.

## 2. Componentes internos

```mermaid
flowchart TB
    subgraph Entrada["src/channels"]
        R["router.py<br/>webhook WhatsApp, process_inbound"]
        W["whatsapp.py<br/>Graph API, firma HMAC"]
        T["telegram.py<br/>TelegramPoller"]
        D["delivery.py<br/>deliver, notify_owner"]
        V["voice.py<br/>transcribe, synthesize"]
        S["webhook_sync.py<br/>vigía del webhook"]
    end
    subgraph Nucleo["src/agents"]
        O["ceo_orchestrator.py<br/>CEOOrchestrator"]
        M["Middlewares<br/>dynamic_prompt, ModelFallback, ModelRetry,<br/>ToolCallLimit, Summarization, HumanInTheLoop"]
        A["approvals.py<br/>ApprovalStore"]
        X["self_extend.py<br/>constructor e inspección AST"]
    end
    subgraph Herramientas["src/tools"]
        CEO["CEO<br/>query_corporate_knowledge, escalate_to_human_whatsapp"]
        L["Lisa<br/>send_whatsapp_message, send_email_message, publish_instagram_post"]
        CS["Estudio creativo<br/>create_marketing_image, create_promo_video"]
        MI["Michael<br/>scrape_competitor_website, generate_competitor_report"]
        DA["Daniel y oficina<br/>hire_*, update_office_environment, add_office_floor_and_elevator,<br/>summon_agent_to_ceo, send_agents_to_work, show_agent_screen, send_office_photo"]
        RC["Auto-extensión<br/>request_new_capability, generated/"]
    end
    RAG["src/rag/vector_store.py<br/>RecursiveCharacterTextSplitter + InMemoryVectorStore"]
    EB["src/events.py<br/>event_bus"]
    API["src/api/main.py<br/>/chat, /health, /api/hitl/*, /ws/office"]
    UI["frontend<br/>oficina 3D y /consola"]
    LOG["src/analytics/conversation_logger.py"]

    R --> O
    T --> R
    API --> O
    O --> M --> Herramientas
    O --> A
    O --> LOG
    R --> X --> O
    CEO --> RAG
    Herramientas --> EB
    O --> EB --> API --> UI
    R --> D
    R --> V
```

`CEOOrchestrator` es el único punto que invoca el grafo de `create_agent`. Los canales normalizan la entrada en `process_inbound` y entregan la salida con `deliver`. Las herramientas emiten eventos visuales en `event_bus`, que se difunden por WebSocket a la oficina 3D y a `/consola`. `approvals` guarda los códigos cortos de las pausas Human-in-the-Loop.

## 3. Flujo: mensaje de WhatsApp de punta a punta

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuario
    participant Meta as WhatsApp Cloud API
    participant R as router.py
    participant O as CEOOrchestrator
    participant G as Gemini
    participant Tool as Herramienta
    U->>Meta: mensaje de texto
    Meta->>R: POST /webhook/whatsapp con X-Hub-Signature-256
    R->>R: verify_signature y deduplicación por message.id
    R-->>Meta: 200 inmediato
    R->>R: BackgroundTasks _handle_whatsapp_message
    R->>Meta: mark_read_and_typing
    R->>O: handle_message, thread_id whatsapp:+57...
    O->>G: stream del grafo con prompt dinámico y RAG
    G-->>O: tool_call con argumentos validados por Pydantic
    O->>Tool: ejecución
    Tool-->>O: resultado o ERROR_HERRAMIENTA
    O->>G: resultado de la herramienta
    G-->>O: respuesta final
    O-->>R: ChatResponse
    R->>Meta: send_text
    Meta-->>U: respuesta
```

El webhook responde 200 antes de procesar: Meta reintenta si no recibe respuesta en pocos segundos, y eso duplicaría mensajes. La deduplicación por `message.id` cubre los reintentos que igual llegan. Un lock por `thread_id` serializa los mensajes consecutivos de un mismo usuario.

## 4. Flujo: Human-in-the-Loop

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuario
    participant O as CEOOrchestrator
    participant H as HumanInTheLoopMiddleware
    participant PG as PostgresSaver
    participant A as approvals
    participant D as Dueño en Telegram
    U->>O: "envía un correo a compras@cliente.com..."
    O->>H: tool_call send_email_message
    H->>PG: interrupt, estado del grafo persistido
    O->>A: approvals.create, código K7Q2
    O->>D: notify_owner con resumen y código
    O-->>U: "pendiente de aprobación, código K7Q2"
    D->>O: SI K7Q2
    O->>H: Command resume con decisión approve
    H->>O: ejecuta send_email_message
    O-->>U: deliver con la confirmación final
```

El middleware pausa el grafo antes de ejecutar la herramienta. El estado queda en PostgreSQL y la reanudación usa el mismo `thread_id`. Un rechazo (`NO K7Q2 motivo`) se entrega al modelo como mensaje de la herramienta, y el modelo se lo explica al usuario sin ejecutarla.

## 5. Flujo: nota de voz

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuario
    participant R as router.py
    participant W as whatsapp.py
    participant V as voice.py
    participant O as CEOOrchestrator
    U->>R: mensaje tipo audio con media id
    R->>W: download_media
    W-->>R: bytes OGG Opus
    R->>V: transcribe con Gemini
    V-->>R: texto
    R->>O: process_inbound con el texto
    O-->>R: respuesta
    R->>W: send_text
    R->>V: synthesize con voz es-CO
    V-->>R: MP3
    R->>W: send_audio
```

La transcripción usa a Gemini como modelo multimodal: recibe los bytes del audio, sin un servicio de STT aparte. La respuesta se entrega por escrito y como nota de voz. El texto se limpia de formato de chat antes de sintetizarlo.

## 6. Flujo: auto-extensión

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuario
    participant O as CEOOrchestrator
    participant D as Dueño en Telegram
    participant X as self_extend.py
    participant B as Constructor Claude Code o Gemini
    U->>O: petición sin herramienta disponible
    O->>O: request_new_capability, solicitud registrada
    O->>D: aviso con el ID de la solicitud
    O-->>U: "aún no puedo, quedó registrada"
    D->>X: CREAR ID
    X->>B: contrato de herramienta y necesidad del usuario
    B-->>X: código Python
    X->>X: inspect_code, lista blanca de imports y nombres prohibidos
    alt inspección rechazada
        X->>B: reintento con la lista de problemas
    end
    X->>X: importación y validación de BaseTool con args_schema
    X->>O: add_tools, reconstrucción del grafo
    O-->>U: re-ejecución de la petición original y respuesta
```

Solo el dueño puede activar la construcción. El código generado no se carga sin pasar la inspección AST y la validación de importación. En la prueba del 27/11/2026, el primer intento de Claude Code fue rechazado por usar `__name__`, y el segundo se aceptó (`calcular_cajas_por_pallet`, 154 líneas, 98 s). El grafo se reconstruye sin reiniciar el proceso, y la memoria se conserva porque vive en el checkpointer.

## 7. Modelo de datos

```mermaid
erDiagram
    checkpoints {
        text thread_id PK
        text checkpoint_ns PK
        text checkpoint_id PK
        text parent_checkpoint_id
        jsonb checkpoint
        jsonb metadata
    }
    checkpoint_writes {
        text thread_id PK
        text checkpoint_ns PK
        text checkpoint_id PK
        text task_id PK
        int idx PK
        text channel
        bytea blob
    }
    checkpoint_blobs {
        text thread_id PK
        text checkpoint_ns PK
        text channel PK
        text version PK
        bytea blob
    }
    conversation_turns {
        bigserial id PK
        timestamptz ts
        text thread_id
        text channel
        text user_hash
        text user_message
        text reply
        jsonb tools
        text outcome
        int latency_ms
        text model
    }
    checkpoints ||--o{ checkpoint_writes : "escrituras pendientes"
    checkpoints ||--o{ checkpoint_blobs : "valores de canales"
```

Las tres tablas `checkpoint*` las crea `PostgresSaver.setup()`. Guardan el estado del grafo por `thread_id`, incluidos los interrupts del HITL; el esquema exacto es interno de LangGraph. `conversation_turns` es propia del proyecto: un registro por turno, con el usuario seudonimizado en `user_hash`. Alimenta el análisis t-SNE.

## 8. Despliegue

```mermaid
flowchart LR
    subgraph Portatil["Portátil del presentador"]
        RB["run.bat"]
        UV["uvicorn src.api.main:app<br/>puerto 8000"]
        CFD["cloudflared<br/>quick tunnel"]
        BR["Navegador<br/>oficina 3D y /consola"]
        RB --> UV
        RB --> CFD
        RB --> BR
        CFD --> UV
        BR <-- WebSocket --> UV
    end
    subgraph Gestionados["Servicios gestionados"]
        META["Meta: WhatsApp e Instagram"]
        GEM["Google Gemini"]
        NEON[("Neon PostgreSQL")]
        TGM["Telegram"]
        GML["Gmail SMTP"]
    end
    META -- webhook --> CFD
    UV --> META
    UV --> GEM
    UV --> NEON
    UV <--> TGM
    UV --> GML
```

`run.bat` arranca el servidor, abre el túnel con `scripts/tunnel.py`, registra la URL del webhook en Meta y abre la interfaz cuando `/health` responde. Como la URL del quick tunnel cambia en cada arranque, `webhook_sync.py` la verifica cada 60 s y la re-registra si no coincide. El `Dockerfile` permite desplegar el mismo servicio en Cloud Run (`uvicorn` en `0.0.0.0:${PORT}`, puerto 8080); con una URL estable, el túnel y el vigía dejan de ser necesarios. La oficina 3D y la captura de fotos dependen de un navegador abierto y no forman parte del despliegue en la nube.

## 9. Trazabilidad con la rúbrica

| Requisito | Componente | Archivo |
|---|---|---|
| `init_chat_model` | Construcción del modelo principal y del de respaldo | `src/agents/ceo_orchestrator.py` (`_build_model`) |
| `create_agent` | Grafo del agente con herramientas, middlewares y checkpointer | `src/agents/ceo_orchestrator.py` (`CEOOrchestrator._build_agent`) |
| `HumanInTheLoopMiddleware` | Pausa antes de `send_whatsapp_message`, `send_email_message` y `publish_instagram_post` | `src/agents/ceo_orchestrator.py` (`HITL_TOOLS`), `src/agents/approvals.py` |
| `RecursiveCharacterTextSplitter` | Fragmentación por sección con metadatos de fuente | `src/rag/vector_store.py` |
| `langchain_core.vectorstores` | `InMemoryVectorStore` con embeddings de Gemini cacheados | `src/rag/vector_store.py` |
| `dynamic_prompt` | Prompt por llamada con contexto RAG, canal y fecha | `src/agents/ceo_orchestrator.py` (`ceo_dynamic_prompt`) |
| `PostgresSaver` | Memoria persistente con `ConnectionPool` | `src/agents/ceo_orchestrator.py` (`build_checkpointer`) |
| Esquemas Pydantic | `args_schema` estricto en cada herramienta (patrones de teléfono y correo) | `src/schemas.py` |
| Gestión de errores | `ERROR_HERRAMIENTA`, `ModelRetryMiddleware`, `ModelFallbackMiddleware`, modo contingencia | `src/tools/*`, `src/agents/ceo_orchestrator.py` (`_degraded`) |
| API REST `/chat` | `POST /chat` con `user_id` como identificador de memoria | `src/api/main.py` |
| WhatsApp, Vía 2 | Webhook propio con firma, deduplicación y respuesta en segundo plano | `src/channels/router.py`, `src/channels/whatsapp.py` |
| Análisis t-SNE | Registro de turnos, notebook ejecutado y resultados | `src/analytics/conversation_logger.py`, `notebooks/analisis_tsne_conversaciones.ipynb`, `docs/tsne/` |

## 10. Modelo de amenazas

| Amenaza | Vector | Mitigación implementada |
|---|---|---|
| Webhook falsificado | POST a `/webhook/whatsapp` desde un origen distinto de Meta | `verify_signature`: HMAC-SHA256 con el App Secret y `hmac.compare_digest`; si la firma no es válida, 401 |
| Reintentos y duplicados | Meta reenvía el mismo evento | Respuesta 200 inmediata y deduplicación por `message.id` (`_SeenIds`) |
| SSRF | El modelo pide a Michael visitar una URL interna | `_is_public_url` resuelve DNS y rechaza IP privadas, loopback, link-local y reservadas |
| Prompt injection hacia acciones externas | Un usuario induce al agente a enviar mensajes, correos o posts | Esas herramientas exigen aprobación del dueño (`HITL_TOOLS`); el post de Instagram lleva una nota de demostración agregada por código |
| Auto-extensión maliciosa | Un usuario pide una "capacidad" que en realidad es código dañino | Solo el dueño activa `CREAR`; `inspect_code` aplica una lista blanca de imports y prohíbe `open`, `eval`, `exec`, `__import__`, `getattr` y atributos dunder; además se valida la importación. Riesgo residual aceptado: el código aprobado corre dentro del proceso |
| Apagado remoto | `POST /api/system/shutdown` a través del túnel | Se rechaza si la petición trae cabeceras de proxy o si el cliente no es local |
| Subida de capturas falsas | `POST /api/office/snapshot` desde internet | Se rechaza si la petición llega por proxy; solo la acepta si su ID coincide con una captura pendiente |
| Exposición de datos personales | Logs y analítica | La terminal muestra solo los últimos 4 dígitos (`mask_id`); `conversation_turns` guarda un hash del usuario; los secretos viven en `.env`, fuera de Git |
