<div align="center">

# CEO Virtual Multi-Agente · Tecnoquímicas S.A.

**Agente conversacional productizado para una farmacéutica del Valle del Cauca.**
LangChain 1.x con Function Calling · RAG auditado · memoria en PostgreSQL · Human-in-the-Loop · WhatsApp en producción

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1.5-1C3C3C?logo=langchain&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-3.5_Flash-4285F4?logo=googlegemini&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)
![WhatsApp](https://img.shields.io/badge/WhatsApp-Cloud_API-25D366?logo=whatsapp&logoColor=white)
![Tests](https://img.shields.io/badge/tests-20_passing-2ea44f)

*Maestría · Módulo 3 — Productización, despliegue avanzado y sistemas agénticos*
**Ruta A** (LangChain + API REST + WhatsApp) · **Vía 2** (servidor de integración propio) · **Ruta transversal t-SNE**

</div>

---

## Contenido

- [Qué resuelve](#qué-resuelve)
- [Arquitectura](#arquitectura)
- [Cumplimiento de la rúbrica](#cumplimiento-de-la-rúbrica)
- [Capacidades](#capacidades)
- [Inicio rápido](#inicio-rápido)
- [Configuración](#configuración)
- [Canales](#canales)
- [API](#api)
- [Calidad y pruebas](#calidad-y-pruebas)
- [Análisis t-SNE](#análisis-t-sne)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Documentación](#documentación)
- [Uso de IA en el desarrollo](#uso-de-ia-en-el-desarrollo)

## Qué resuelve

Tecnoquímicas recibe consultas repetitivas de distribuidores, droguerías y clientes; enfrenta rumores (quiebra, registros sanitarios) y necesita **controlar todo lo que se comunica en su nombre**. Este sistema:

- responde por **WhatsApp** (número real en la Cloud API) y **Telegram** con información **verificada** de la empresa y **cita la fuente**;
- **recuerda** a cada persona entre conversaciones y reinicios (PostgresSaver);
- **pausa** cualquier acción externa (correo, WhatsApp a terceros, publicación en Instagram) hasta que el dueño la **aprueba desde su celular**;
- **escala** rumores graves al dueño y **admite** lo que no sabe, en lugar de inventarlo;
- **aprende herramientas nuevas en caliente** cuando el dueño lo autoriza.

## Arquitectura

```mermaid
flowchart LR
    U(["Usuario<br/>WhatsApp · Telegram · Web"]) --> M["Meta Cloud API<br/>Telegram Bot API"]
    M -->|"webhook HTTPS<br/>(Cloudflare Tunnel)"| API
    subgraph Servidor["Servidor FastAPI"]
        API["Canales<br/>firma HMAC · dedupe · 200 inmediato"] --> ORQ
        subgraph ORQ["CEOOrchestrator · create_agent"]
            MW["Middlewares<br/>dynamic_prompt (RAG) · Retry · Fallback<br/>ToolCallLimit · Summarization · HITL"]
        end
        ORQ --> T["18 herramientas núcleo<br/>+ 23 de negocio precargadas<br/>args_schema Pydantic"]
        T --> RAG[("RAG<br/>InMemoryVectorStore")]
        ORQ <--> EV["Event bus<br/>WebSocket"]
        EV --> UI["Oficina 3D · /consola"]
    end
    ORQ <-->|"Function Calling"| LLM["Gemini 3.5 Flash<br/>(respaldo Flash-Lite)"]
    ORQ <--> PG[("Neon PostgreSQL<br/>PostgresSaver · conversation_turns")]
    T -->|"aprobado por el dueño"| EXT["Gmail SMTP · Instagram Graph<br/>WhatsApp a terceros"]
    ORQ -.->|"pausa HITL"| OWN(["Dueño<br/>Telegram"])
```

El LLM **decide** qué herramienta usar mediante Function Calling: cada herramienta expone un esquema Pydantic y el modelo debe producir un JSON válido para invocarla. No hay enrutamiento por palabras clave.

Detalle completo, con diagramas de secuencia, modelo de datos, despliegue y modelo de amenazas: **[`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md)**. Decisiones de diseño: **[`docs/decisiones/`](docs/decisiones/)**.

## Cumplimiento de la rúbrica

| Requisito (Ruta A) | Implementación | Archivo |
|---|---|---|
| `init_chat_model` | Gemini 3.5 Flash; respaldo Flash-Lite | `src/agents/ceo_orchestrator.py` · `_build_model` |
| `create_agent` | Grafo con 41 herramientas (18 núcleo + 23 de negocio) y 6 middlewares | `CEOOrchestrator._build_agent` |
| `HumanInTheLoopMiddleware` | Interrumpe correo, WhatsApp a terceros e Instagram | `HITL_TOOLS` · `src/agents/approvals.py` |
| `RecursiveCharacterTextSplitter` | Chunks de 700/120 por sección con URL de origen | `src/rag/vector_store.py` |
| `langchain_core.vectorstores` | `InMemoryVectorStore` + `gemini-embedding-001` (caché en disco) | `src/rag/vector_store.py` |
| `dynamic_prompt` | Inyecta contexto RAG, canal, fecha y nombre del usuario | `ceo_dynamic_prompt` |
| `PostgresSaver` | Pool de conexiones a Neon; `thread_id = canal:usuario` | `build_checkpointer` |
| Esquemas Pydantic | `args_schema` con validaciones (regex de teléfono y correo, rangos) | `src/schemas.py` |
| Gestión de errores | `ERROR_HERRAMIENTA` cortés, reintentos, respaldo, modo contingencia | herramientas + middlewares |
| API REST | `POST /chat` (mensaje + identificador → JSON) | `src/api/main.py` |
| WhatsApp | **Vía 2**: webhook propio con firma, deduplicación y respuesta asíncrona | `src/channels/router.py` |
| t-SNE (bonus) | Notebook ejecutado sobre 81 conversaciones reales | `notebooks/` · `docs/tsne/` |

## Capacidades

| Agente | Herramientas | Control |
|---|---|---|
| **CEO** | `query_corporate_knowledge` (RAG con fuente) · `escalate_to_human_whatsapp` | — |
| **Lisa** · Comunicaciones | `send_email_message` (SMTP real) · `send_whatsapp_message` · `publish_instagram_post` | Aprobación del dueño |
| **Lisa** · Estudio creativo | `create_marketing_image` (Gemini Image) · `create_promo_video` (reel narrado) | — |
| **Michael** · Competencia | `scrape_competitor_website` (con protección SSRF) · `generate_competitor_report` | — |
| **Daniel** · Oficina 3D | `add_office_floor_and_elevator` · `hire_specialized_agent` · `hire_department_team` · `update_office_environment` | — |
| Oficina | `summon_agent_to_ceo` · `send_agents_to_work` · `show_agent_screen` · `send_office_photo` | — |
| Auto-extensión | `request_new_capability` → `CREAR <ID>` → herramienta nueva cargada en caliente | Dueño + inspección AST |
| Negocio (precargadas) | 23 calculadoras y validadores en `src/tools/generated/` (ver abajo) | Inspección AST al arrancar |

### Herramientas de negocio precargadas

Viven en `src/tools/generated/`, la misma carpeta donde la auto-extensión escribe lo que construye en vivo, y siguen su mismo contrato: solo imports de la lista blanca, `args_schema` Pydantic, `try/except` con `ERROR_HERRAMIENTA` y sin acceso a archivos, red ni sistema. Al arrancar, `load_generated_tools` las vuelve a inspeccionar con el AST antes de cargarlas.

| Área | Herramientas |
|---|---|
| Logística | `calcular_cajas_por_pallet` · `calcular_pallets_para_despacho` · `calcular_peso_volumetrico` · `calcular_costo_flete` |
| Inventario | `calcular_punto_de_reorden` · `calcular_lote_economico` · `calcular_cobertura_inventario` · `calcular_rotacion_inventario` |
| Calidad y datos maestros | `calcular_vida_util_restante` · `validar_codigo_ean13` |
| Clientes | `validar_nit_colombia` (dígito de verificación DIAN) · `calcular_dias_de_cartera` |
| Finanzas | `calcular_iva_colombia` · `calcular_margen_y_precio` · `calcular_cuota_credito` |
| Comercial | `calcular_precio_sugerido_publico` · `calcular_descuento_por_volumen` · `calcular_comision_vendedor` · `proyectar_ventas` |
| Marketing | `calcular_roi_campana` · `calcular_alcance_pauta_digital` |
| Operaciones | `contar_dias_habiles_colombia` (festivos con Ley Emiliani y Semana Santa) · `calcular_capacidad_produccion` |

Son cálculos sobre los datos que da el usuario: no consultan el ERP ni tarifas reales, y cuando un valor es un supuesto (escala de descuentos, márgenes del canal) la respuesta lo dice.

Además: **notas de voz** (Gemini transcribe; el agente responde también con audio en voz es-CO), memoria de largo plazo con `SummarizationMiddleware` y observabilidad en vivo (terminal, `/consola`, oficina 3D).

## Inicio rápido

Requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/) y, para WhatsApp real, [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

```bash
git clone https://github.com/LUISBENJUMEARIVERA/PROYECTOFINAL.git
cd PROYECTOFINAL
uv sync
cp .env.example .env        # completa las credenciales
uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

En Windows, `run.bat` hace todo: elige un puerto libre, levanta el servidor, abre el túnel, **registra el webhook en Meta automáticamente** y abre la oficina 3D y la consola cuando el servidor está listo.

| URL | Qué muestra |
|---|---|
| `/` | Oficina 3D: los agentes se mueven según lo que decide el LLM |
| `/consola` | Traza en vivo: entrada → decisión del LLM → herramienta → salida, con latencias y aprobaciones |
| `/health` | Estado de LLM, memoria, RAG y canales |
| `/docs` | OpenAPI |

Sin credenciales, cada integración arranca en **modo simulación**: el sistema siempre levanta.

## Configuración

Todas las variables están documentadas en [`.env.example`](.env.example).

| Variable | Origen |
|---|---|
| `GOOGLE_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) |
| `DATABASE_URL` | Neon → *Connect* (`…?sslmode=require`) |
| `WHATSAPP_API_TOKEN` · `WHATSAPP_PHONE_NUMBER_ID` | Meta for Developers → WhatsApp → *API Setup* (token de *System User*) |
| `WHATSAPP_APP_ID` · `WHATSAPP_APP_SECRET` | App settings → Basic (firma de webhooks y registro automático) |
| `TELEGRAM_BOT_TOKEN` · `OWNER_TELEGRAM_CHAT_ID` | @BotFather · comando `/id` del bot |
| `SMTP_*` | Gmail con contraseña de aplicación |
| `INSTAGRAM_ACCOUNT_ID` | Cuenta Instagram Business vinculada a la página |

`.env` está en `.gitignore`.

## Canales

**WhatsApp (Vía 2, sin N8N).** `POST /webhook/whatsapp` valida `X-Hub-Signature-256`, deduplica por `message.id`, responde 200 de inmediato y procesa en segundo plano: si tardara más de ~10 s, Meta reintentaría y el usuario recibiría duplicados. Un **vigía** compara cada minuto la URL registrada en Meta con la del túnel actual y la corrige, porque el túnel gratuito cambia de URL en cada reinicio.

**Telegram.** Long polling: no necesita URL pública. Es el canal del dueño para aprobaciones y el respaldo del canal principal.

**Comandos de chat**

| Mensaje | Efecto |
|---|---|
| `/nuevo` | Borra la memoria del hilo |
| `/id` | Muestra el ID de chat |
| *(dueño)* `SI K7Q2` / `NO K7Q2 motivo` | Aprueba o rechaza una acción pausada |
| *(dueño)* `CREAR A1B2C3` | Autoriza construir una capacidad solicitada |

## API

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/chat` | `{user_id, message, channel}` → `reply`, `tool_calls`, `hitl_required`, `latency_ms`, `engine` |
| GET/POST | `/webhook/whatsapp` | Verificación y mensajes de WhatsApp Cloud API |
| POST | `/api/whatsapp/simulate` | WhatsApp entrante simulado (pruebas sin Meta) |
| GET · POST | `/api/hitl/pending` · `/api/hitl/resolve` | Aprobaciones Human-in-the-Loop |
| GET | `/api/analytics/tsne` | Proyección t-SNE y clústeres en vivo |
| WS | `/ws/office` | Eventos en tiempo real |

```bash
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" \
  -d '{"user_id":"+573001112233","message":"¿Qué requisitos piden para ser distribuidor?","channel":"api"}'
```

## Calidad y pruebas

```bash
uv run pytest -v
```

Las **49 pruebas** usan un modelo de chat guionado (incluye llamadas a herramientas), por lo que son deterministas y no consumen cuota. Cubren: elección de herramienta y uso de su resultado, memoria por hilo, errores de herramienta informados con cortesía, HITL (aprobación, rechazo, aprobación desde WhatsApp), validación Pydantic, modo contingencia, webhook (verificación, deduplicación, firma inválida), apagado bloqueado desde el túnel, inspección de seguridad de la auto-extensión y las herramientas de negocio (cada archivo pasa la inspección; NIT, EAN-13, festivos y pallets con valores conocidos).

**Medido en producción** (Gemini 3.5 Flash, WhatsApp real): respuestas directas en 2–5 s; con consulta RAG, 5–9 s; flujo HITL completo, de la solicitud a la confirmación, en menos de 1 minuto incluyendo la decisión humana.

## Análisis t-SNE

Cada turno se registra en `conversation_turns` con canal, herramientas, resultado y latencia. El notebook vectoriza los mensajes con `gemini-embedding-001`, reduce con PCA (91,7 % de varianza en 50 componentes) y t-SNE, y agrupa con KMeans (k = 11 por silhouette).

**Hallazgo principal:** el 21 % de las respuestas era "no tengo el dato verificado", concentrado en marcas. La base de conocimiento se amplió de 27 a 127 fragmentos (`scripts/enrich_knowledge_base.py`); después del cambio, la pregunta "¿qué marcas hay?" por WhatsApp se respondió con 13 marcas, todas verificadas contra la base. Resultados: [`docs/tsne/RESULTADOS.md`](docs/tsne/RESULTADOS.md).

## Estructura del repositorio

```
src/
├── api/main.py                 FastAPI: /chat, HITL, salud, media, WebSocket
├── agents/
│   ├── ceo_orchestrator.py     create_agent, middlewares, PostgresSaver
│   ├── approvals.py            Pausas HITL con código corto
│   └── self_extend.py          Auto-extensión: constructor, inspección AST, carga en caliente
├── channels/                   WhatsApp, Telegram, voz, entrega, vigía del webhook
├── tools/                      Herramientas por agente (+ generated/: 23 de negocio y las aprendidas en vivo)
├── rag/vector_store.py         Splitter + vector store + embeddings con caché
├── analytics/                  Registro de turnos y t-SNE en vivo
├── observability.py            Logs de terminal y traza para /consola
└── schemas.py                  Esquemas Pydantic
frontend/                       Oficina 3D (Three.js) y consola en vivo
notebooks/                      Análisis t-SNE
scripts/                        Túnel, apertura de la UI, seed y enriquecimiento de la base
docs/                           Arquitectura, ADRs, informe técnico, t-SNE, guion
tests/                          Pruebas pytest
```

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) | Contexto, componentes, secuencias, datos, despliegue, amenazas |
| [`docs/decisiones/`](docs/decisiones/) | Registros de decisiones de arquitectura (ADR) |
| [`docs/informe_tecnico.pdf`](docs/informe_tecnico.pdf) | Informe técnico final unificado |
| [`docs/tsne/RESULTADOS.md`](docs/tsne/RESULTADOS.md) | Resultados y conclusiones del análisis t-SNE |
| [`docs/GUION_SUSTENTACION.md`](docs/GUION_SUSTENTACION.md) | Guion de la demostración en vivo |

## Uso de IA en el desarrollo

Este proyecto se desarrolló con asistencia de herramientas de IA generativa (Claude Code y Gemini) para programar, revisar y documentar, bajo dirección y validación del autor. Los commits asistidos lo indican con la línea `Co-Authored-By`. El propio sistema usa IA en tiempo de ejecución: Gemini como LLM del agente y, de forma opcional, Claude Code como constructor de herramientas en la auto-extensión.

---

<sub>Proyecto académico. No es un canal oficial de Tecnoquímicas S.A.; la información proviene de sus sitios web públicos.</sub>
