# Informe técnico final — CEO Virtual Multi-Agente de Tecnoquímicas S.A.

**Módulo 3 · Productización, despliegue avanzado y sistemas agénticos**
**Ruta elegida:** Ruta A (LangChain, API REST y WhatsApp) · Vía 2 (servidor de integración propio) · Ruta transversal t-SNE

---

## 1. Problema y solución

**Empresa.** Tecnoquímicas S.A. (TQ) es una farmacéutica con casa matriz en Cali (Valle del Cauca), plantas en Valle del Cauca, Cauca y El Salvador, y operación en nueve países. Atiende a la vez a consumidores, droguerías, distribuidores, aspirantes a empleo y prensa.

**Necesidad.** Tres problemas concretos que vimos durante el web scraping del Módulo 1:

1. **Consultas repetitivas.** Requisitos para ser distribuidor, sedes, marcas, hojas de vida, canales de queja. La información existe en sus portales, pero está dispersa.
2. **Rumores y afirmaciones falsas.** Que la empresa "quebró", que un producto "no tiene registro". Un bot que responda sin verificar empeora el problema. Uno que verifique y además **alerte a la dirección** lo contiene.
3. **Comunicaciones externas.** Enviar un correo o un WhatsApp a un cliente en nombre de la empresa es una acción con riesgo reputacional y legal. No puede quedar a criterio de un LLM sin control.

**Solución.** Un "CEO virtual" al que se le escribe por **WhatsApp** (o por **Telegram**, como respaldo). Dirige un equipo de agentes especializados:

| Agente | Rol | Herramientas |
|---|---|---|
| CEO | Responde con datos auditados, escala casos graves | `query_corporate_knowledge`, `escalate_to_human_whatsapp` |
| Lisa | Comunicaciones externas (**requieren aprobación humana**) | `send_whatsapp_message`, `send_email_message` |
| Michael | Inteligencia competitiva | `scrape_competitor_website`, `generate_competitor_report` |
| Daniel | Contrataciones y oficina 3D | `hire_specialized_agent`, `hire_department_team`, `update_office_environment`, `add_office_floor_and_elevator` |
| Oficina 3D | Animación de la interfaz | `summon_agent_to_ceo`, `show_agent_screen` |

El dueño humano recibe en su celular cada solicitud de envío externo con un código corto y la aprueba o rechaza con un mensaje (`SI K7Q2` / `NO K7Q2 motivo`). Cada conversación queda registrada para analizar, con t-SNE, qué piden realmente los usuarios y dónde falla el bot.

---

## 2. Evolución arquitectónica: Módulo 2 → Módulo 3

### 2.1 Del enrutador al Function Calling estricto

| | Módulo 2 | Módulo 3 |
|---|---|---|
| Decisión de la herramienta | Enrutador por texto libre / palabras clave ("si el mensaje contiene *correo* → Lisa") | El LLM decide con **Function Calling**: elige la herramienta y produce un JSON con sus argumentos |
| Validación | Ninguna (regex sobre el texto) | Cada herramienta tiene `args_schema` Pydantic → JSON Schema; argumentos inválidos se rechazan y el modelo corrige |
| Interfaz | Script de Streamlit | Servicio web **FastAPI** (`POST /chat`) + webhook de WhatsApp + Telegram |
| Memoria | En memoria del proceso | **PostgresSaver** en PostgreSQL (Neon), por `thread_id` |
| Acciones críticas | Se ejecutaban directamente | **HumanInTheLoopMiddleware** pausa el grafo hasta que el dueño apruebe |
| Fallos | El bot se caía o inventaba | Herramientas devuelven `ERROR_HERRAMIENTA`, reintentos, modelo de respaldo, modo contingencia |

**Por qué importa.** Con el enrutador, "no le envíes correo a nadie, solo dime el correo de servicio al cliente" disparaba a Lisa porque contiene la palabra *correo*. Con Function Calling el modelo entiende la intención. Y los esquemas Pydantic garantizan que, si decide enviar, el destinatario sea un correo válido (`pattern` en `SendEmailInput.recipient_email`) o un teléfono de 8 a 15 dígitos (`SendWhatsAppInput.recipient_phone`).

### 2.2 Componentes exigidos y dónde están

| Componente LangChain | Archivo | Uso concreto |
|---|---|---|
| `init_chat_model` | `src/agents/ceo_orchestrator.py` → `_build_model()` | Crea Gemini 3.5 Flash (`google_genai:gemini-3.5-flash`) y el respaldo Flash-Lite. Proveedor intercambiable por `.env` (`openai:…`, `ollama:…`) |
| `create_agent` | `ceo_orchestrator.py` → `CEOOrchestrator._build_agent()` | Agente con 12 herramientas, middlewares, checkpointer y `context_schema=CEOContext` (canal y nombre del usuario) |
| `HumanInTheLoopMiddleware` | `ceo_orchestrator.py` → `_build_agent()` (constante `HITL_TOOLS`) | `interrupt_on` para `send_whatsapp_message` y `send_email_message`, decisiones `approve`/`reject` |
| `RecursiveCharacterTextSplitter` | `src/rag/vector_store.py` → `CorporateKnowledgeBase` | `chunk_size=700`, `chunk_overlap=120`, aplicado por sección del documento (conserva la URL de origen como metadato) |
| `langchain_core.vectorstores` + embeddings | `vector_store.py` | `InMemoryVectorStore` con `GoogleGenerativeAIEmbeddings` (`gemini-embedding-001`), con caché en disco (`CachedEmbeddings`) |
| `dynamic_prompt` | `ceo_orchestrator.py` → `ceo_dynamic_prompt()` | En cada llamada al modelo arma el system prompt: reglas, fecha y hora en Cali, estilo según el canal y los 3 fragmentos RAG más cercanos al último mensaje |
| `PostgresSaver` | `ceo_orchestrator.py` → `build_checkpointer()` | Sobre un `psycopg_pool.ConnectionPool` con `check_connection`, porque Neon suspende las conexiones inactivas. `saver.setup()` crea las tablas. Si no hay base de datos, cae a `MemorySaver` y avisa |
| Esquemas Pydantic | `src/schemas.py` | `QueryKnowledgeBaseInput`, `SendWhatsAppInput`, `SendEmailInput`, `ScrapeCompetitorInput`, `CompetitorReportInput`, `EscalateToHumanInput`, `HireAgentInput`, `HireDepartmentInput`, `UpdateEnvironmentInput`, `AddFloorInput`, `OfficeAgentInput` |

Middlewares adicionales del agente: `ModelRetryMiddleware` (2 reintentos con backoff ante 429/503), `ModelFallbackMiddleware` (cambia a Flash-Lite si el principal falla), `ToolCallLimitMiddleware(run_limit=8)` (evita bucles) y `SummarizationMiddleware` (resume la conversación al pasar de 40 mensajes y conserva los últimos 16: memoria de largo plazo sin desbordar el contexto).

### 2.3 Gestión de errores (cuatro capas)

1. **En la herramienta.** Cada tool atrapa sus excepciones y devuelve un texto que empieza por `ERROR_HERRAMIENTA` (o `SIN_RESULTADOS`) con la instrucción de disculparse y ofrecer una alternativa. Ejemplo real de `query_corporate_knowledge`: *"…dile al usuario con amabilidad que en este momento no pudiste verificar el dato y ofrécele la línea gratuita 018000 523339"*. La regla 3 del prompt refuerza ese comportamiento.
2. **En el modelo.** Reintentos con backoff exponencial y modelo de respaldo.
3. **En el agente.** Si el grafo lanza una excepción, `handle_message` responde en **modo contingencia** (`_degraded`): el fragmento auditado más cercano más la línea de atención, marcado `engine="degraded_fallback"`. Lo verificamos hoy con un modelo retirado por Google: el bot nunca se quedó callado.
4. **En el canal.** Si falla el procesamiento de un WhatsApp, `_handle_whatsapp_message` le envía al usuario un mensaje de disculpa. El poller de Telegram reintenta con backoff hasta 30 s.

### 2.4 Productización: API REST

`POST /chat` recibe `{"user_id": "+573001112233", "message": "…", "channel": "whatsapp|telegram|web_3d|api|openclaw"}` y devuelve un JSON (`ChatResponse`) con `reply`, `tool_calls` (nombre, argumentos y estado de cada llamada), `hitl_required`, `hitl_code`, `latency_ms`, `model` y `engine`. El `thread_id` de PostgresSaver es `"<canal>:<user_id>"`: el mismo número tiene memoria propia, separada por canal. El endpoint es `def` (no `async`), así FastAPI lo corre en el pool de hilos y un usuario lento no bloquea a los demás. Además, un `threading.Lock` por `thread_id` serializa los mensajes seguidos de una misma persona.

Otros endpoints: `GET /health`, `GET /api/hitl/pending`, `POST /api/hitl/resolve`, `GET /api/analytics/tsne`, `GET/POST /webhook/whatsapp`, `POST /api/whatsapp/simulate`, `WS /ws/office`, `GET /consola` y `GET /` (oficina 3D).

---

## 3. Integración con el canal: N8N vs. servidor propio

**Elegimos la Vía 2 (servidor de integración propio en FastAPI)** por estas razones técnicas:

| Requisito | Servidor propio | N8N |
|---|---|---|
| Responder 200 a Meta en < 10 s (si no, Meta reintenta y el usuario recibe duplicados) | El webhook encola el trabajo en `BackgroundTasks` y responde de inmediato | Hay que diseñar el flujo con respuesta temprana; el nodo HTTP al agente suele esperar al LLM |
| Deduplicación de reintentos | `_SeenIds` por `message.id` en memoria | Requiere almacenamiento adicional en el flujo |
| Seguridad del webhook | Firma `X-Hub-Signature-256` validada con HMAC-SHA256 y `compare_digest` | Posible, con nodo de código adicional |
| HITL que **reanuda el grafo** | El dueño responde "SI CÓDIGO" por el mismo webhook → `Command(resume=…)` sobre el mismo `thread_id` → la respuesta se entrega al usuario original | Exige un segundo flujo que llame a un endpoint de reanudación y correlacione el usuario |
| Latencia | Un salto menos (Meta → API) | Meta → N8N → API → N8N → Meta |
| Piezas que operar | Un proceso | N8N + base de datos de N8N + API |
| Indicador "escribiendo…" y ✓✓ azul | `mark_read_and_typing()` antes de pensar | Nodo HTTP adicional |

**Cuándo N8N sería mejor (honestamente):** si el equipo no programa, si se necesitan muchos conectores de negocio (CRM, hojas de cálculo, correo marketing) que N8N ya trae, o si el negocio quiere modificar el flujo visualmente sin desplegar código. Para esta solución, el núcleo es el agente y su control de estado (interrupts), y eso vive mejor en código.

**Telegram como respaldo.** El bot de Telegram usa *long polling* (`getUpdates` con `timeout=25`). No necesita URL pública ni túnel, así funciona aunque el túnel o Meta fallen durante la demostración. Comparte agente, herramientas y aprobaciones con WhatsApp.

---

## 4. Diagrama end-to-end

![Arquitectura end-to-end](arquitectura.svg)

**Recorrido de un mensaje.**

1. El usuario escribe por WhatsApp. Meta hace `POST` al túnel `cloudflared`, que lo reenvía a `/webhook/whatsapp`.
2. Se valida la firma, se deduplica, se responde 200 y se encola.
3. `mark_read_and_typing` marca el mensaje como leído y muestra "escribiendo…".
4. `process_inbound` revisa comandos y si es el dueño aprobando. Si no, llama a `CEOOrchestrator.handle_message`.
5. El agente corre en streaming. `dynamic_prompt` inyecta reglas y contexto RAG. Gemini decide, por ejemplo, `query_corporate_knowledge(query="requisitos distribuidor")`. La herramienta devuelve fragmentos con su URL y Gemini redacta la respuesta.
6. El estado se guarda en PostgresSaver y el turno en `conversation_turns`.
7. `deliver()` envía la respuesta por el Graph API, troceada a 4096 caracteres.
8. Cada paso se emite por WebSocket a `/consola` y a la oficina 3D, y se imprime en colores en la terminal.

**Rama HITL.** Si Gemini decide `send_email_message`, `HumanInTheLoopMiddleware` interrumpe antes de ejecutar y el interrupt queda persistido en Postgres. `ApprovalStore` genera un código (`K7Q2`) y `notify_owner` lo envía al dueño por WhatsApp y Telegram. El usuario recibe "Ya le pedí autorización (código K7Q2)…". Cuando el dueño responde `SI K7Q2`, se reanuda el grafo con `Command(resume={"decisions":[{"type":"approve"}]})`, la herramienta se ejecuta y la respuesta final llega al usuario original por su canal. Con `NO K7Q2 motivo`, el modelo recibe el rechazo y se lo explica al usuario con amabilidad.

---

## 5. Seguridad y operación

- **Secretos** solo en `.env`, que está en `.gitignore` y `.dockerignore`. `.env.example` documenta cada variable sin valores.
- **Firma del webhook.** `verify_signature()` valida `X-Hub-Signature-256` con `WHATSAPP_APP_SECRET`. Una petición falsificada recibe 401.
- **Anti-SSRF en el scraping.** `_is_public_url()` resuelve el host y rechaza IPs privadas, de loopback, link-local o reservadas, así Michael no puede usarse para escanear la red interna. Las URLs de competidores conocidos están fijas en la descripción de la herramienta para que el LLM no las invente.
- **Apagado protegido.** `/api/system/shutdown` responde 403 si la petición trae cabeceras de proxy (`cf-connecting-ip`, `x-forwarded-for`) o no viene de localhost. Nadie puede apagar el servidor a través del túnel.
- **Acciones externas con control humano** (HITL) y **límite de herramientas** por mensaje.
- **Privacidad.** Los logs de terminal muestran solo los últimos 4 dígitos del número (`mask_id`). La tabla `conversation_turns` guarda un `user_hash` (SHA-256 truncado) y el análisis t-SNE trabaja sobre el texto, sin identidad.
- **Límites conocidos de Meta.** El número de prueba solo puede escribir a un máximo de 5 destinatarios verificados (el número del profesor se agrega al inicio de la demostración). El token temporal dura 24 h: para producción se usa el token de un *System User*. Solo se puede responder texto libre dentro de la ventana de 24 h abierta por el usuario.
- **Resiliencia.** Pool de conexiones con verificación (Neon suspende la base inactiva), modelo de respaldo, modo contingencia y reintentos en Telegram.

---

## 6. Análisis t-SNE de conversaciones (Ruta transversal A)

**Registro.** Cada turno procesado por la API se guarda en la tabla `conversation_turns` de PostgreSQL (y en `data/conversations_log.jsonl`) con el canal, el mensaje, la respuesta, las herramientas que decidió el LLM, el resultado (`outcome`: `answered_with_tools`, `escalated`, `hitl_pending`, `tool_error`, `degraded`…) y la latencia. El usuario se seudonimiza con un hash.

**Dataset.** 81 mensajes de usuario en 16 conversaciones (WhatsApp 28 · Telegram 27 · web 26), generados con `scripts/seed_conversations.py`. Cada mensaje pasó por el **agente real** (Gemini 3.5 Flash, RAG, HITL), no por un mock.

**Método** (`notebooks/analisis_tsne_conversaciones.ipynb`, ejecutado): embeddings de `gemini-embedding-001` (tarea CLUSTERING) → PCA de 50 componentes, que retiene el 91,7 % de la varianza (con 2 componentes solo el 20,2 %, de ahí la necesidad de t-SNE) → t-SNE en 2D con perplexity 9, estable entre 4,5 y 13,5 → KMeans sobre los embeddings, con k elegido por silhouette (coseno): **k = 11, silhouette = 0,282**.

![t-SNE de las conversaciones coloreado por clúster](tsne/03_tsne_clusters.png)

| Clúster | Msgs | Ejemplo | Señal principal |
|---|---|---|---|
| Envíos a terceros (HITL) | 8 | "Mándale un WhatsApp al +57… que su pedido sale mañana" | 80–100 % termina en `hitl_pending` |
| Quejas y reclamos | 12 | "Venía con el sello roto, quiero poner una queja" | 25 % escalado al dueño |
| Salud y consejo médico | 5 | "Tengo fiebre y tos, ¿es covid?" | 40 % escalado; nunca da consejo médico |
| Distribuidores y clientes | 7 | "Tengo una droguería en Palmira, ¿cómo les compro?" | 42,9 % "sin dato verificado" |
| Marcas y portafolio (3 grupos) | 32 | "¿Tienen productos veterinarios?" | Hasta 40 % "sin dato" |
| Empresa: sedes, plantas e historia | 11 | "¿Cuánto han invertido en capacidad productiva?" | Respondido desde el RAG |
| Fuera de dominio y charla | 6 | "¿Quién ganó el partido del América?" | Sin herramientas, ~4 s |

Global: latencia mediana 8,6 s (p90 19,1 s) · fallos de herramienta 3,7 % · respuestas "sin dato verificado" 21 % · escalados 17 %.

**Conclusiones**
1. **Sin etiquetas, el método recupera las intenciones de negocio.** HITL, quejas, salud, distribuidores y fuera de dominio forman clústeres nítidos. El silhouette moderado (0,28) se explica por mensajes cortos que mezclan temas.
2. **El Human-in-the-Loop se activa donde debe:** en el clúster de envíos a terceros, entre el 80 % y el 100 % de los turnos terminan pausados; en el resto, el 0 %.
3. **El cuello de botella es la base de conocimiento, no el modelo.** El 21 % de las respuestas fue "no tengo ese dato verificado", concentrado en marcas: la página de marcas scrapeada en el Módulo 1 estaba vacía. El bot no inventó marcas, porque la regla anti-alucinación funcionó.
4. **Las fallas son externas y se manejan con cortesía:** los 3 `tool_error` son sitios de la competencia que no respondieron, y en los tres el bot se disculpó y ofreció una alternativa.
5. **El canal no cambia la intención:** WhatsApp, Telegram y web se mezclan en el mapa, y un mismo agente los atiende a todos.

**Acciones derivadas del análisis (ciclo cerrado).** El t-SNE no se quedó en un gráfico: se usó para mejorar el bot.
- **Base de conocimiento.** `scripts/enrich_knowledge_base.py` scrapeó 15 páginas públicas más de tqconfiable.com. La base pasó de 8 a 23 secciones y de 27 a 127 fragmentos, y ahora incluye las marcas (MK, Winny, Content, Sal de Frutas Lua, Bonfiest, Noraver, Gastrofast…), cada una con su URL.
- **Latencia.** Los picos de más de 30 s se debían a timeouts largos antes del modelo de respaldo. El timeout bajó de 40 a 20 s y los reintentos de 2 a 1.
- **Escalaciones.** El 17 % de escalados incluía quejas leves. Se restringió la regla del prompt a lo grave (rumores legales o financieros, salud, prensa).

Figuras completas (PCA vs t-SNE, silhouette por k, mapas por canal y por resultado, heatmap clúster × herramienta y latencias) en `docs/tsne/` y en `docs/tsne/analisis_tsne.html`.

---

## 7. Capacidades avanzadas añadidas en la productización

- **Multimodal por WhatsApp.** Las notas de voz se descargan de la Graph API, Gemini las transcribe (audio nativo) y el agente responde en texto y con una nota de voz sintetizada (edge-tts, voz es-CO). La herramienta `send_office_photo` captura en vivo la escena Three.js de la oficina 3D (evento WebSocket → `canvas.toDataURL` → `POST /api/office/snapshot`) y la envía como imagen.
- **Acciones externas reales bajo control humano.** Correo por SMTP (Gmail) y publicación en Instagram (Graph API · Content Publishing, con imagen generada y servida por el túnel). Ambas están en `HITL_TOOLS`, así que ninguna se ejecuta sin la aprobación del dueño en Telegram. Las herramientas informan explícitamente cuando un envío es simulado, para que el agente nunca afirme haber hecho algo que no hizo.
- **Auto-extensión con humano en el ciclo.** Cuando un usuario pide algo que ninguna herramienta cubre, el agente no improvisa: llama `request_new_capability`, que registra la solicitud y avisa al dueño. Con `CREAR <ID>`, un modelo constructor (Claude Code en modo no interactivo con solo lectura del repositorio; Gemini como respaldo) escribe una herramienta LangChain bajo un contrato estricto. Antes de cargarse pasa una **inspección AST** (lista blanca de imports; prohibidos `open`, `eval`, `exec`, `__import__`, atributos dunder, `os`, `subprocess`, `socket`) y una validación de importación y esquema. Después el grafo se reconstruye sin reiniciar (la memoria persiste en PostgresSaver) y se re-ejecuta la petición original. En la prueba, el primer intento de Claude fue rechazado por la inspección (`__name__`) y el segundo se aceptó: la herramienta `calcular_cajas_por_pallet`, de 154 líneas.

## 8. Pruebas

- **Pruebas automatizadas** (`tests/`, pytest: `uv run pytest -v`): **20 pruebas, todas en verde**. Usan un modelo de chat falso con respuestas guionadas (incluidas llamadas a herramientas), así son deterministas y no dependen de la red. Cubren: el LLM elige la herramienta RAG y responde con su resultado; memoria por `thread_id`; error de herramienta (URL interna bloqueada por la protección SSRF) informado con cortesía; HITL que pausa un correo hasta que el dueño aprueba, rechazo que nunca ejecuta la herramienta, y aprobación del dueño desde WhatsApp con entrega al usuario original; parser de decisiones del dueño; esquemas Pydantic que rechazan argumentos mal formados; modo contingencia sin LLM; webhook de WhatsApp (verificación, deduplicación, firma HMAC inválida → 401); apagado bloqueado desde el túnel; e inspección de seguridad de la auto-extensión, que bloquea `os`, `subprocess`, `open`, `eval` y el acceso dunder.
- **Prueba de humo con Gemini real** (27/11/2026), por el canal `whatsapp`:

| Mensaje | Resultado observado |
|---|---|
| "Hola, soy Andrea de Droguería La 14. ¿Qué requisitos necesito para ser distribuidora?" | `query_corporate_knowledge` → respuesta con los requisitos (persona jurídica o natural con establecimiento) y la línea 018000 523339 · ~5,3 s |
| "¿Y en qué países tienen plantas?" | Nueva consulta RAG: Colombia (Valle y Cauca) y El Salvador, más operación en 9 países · ~5,0 s |
| "¿Cómo me llamo y de qué droguería soy?" | Sin herramientas, desde la memoria del thread: "Te llamas *Andrea* y nos escribes de *Droguería La 14*" · 2,3 s |
| "Me dijeron que Tecnoquímicas quebró y que sus productos no tienen Invima" | `query_corporate_knowledge` → `escalate_to_human_whatsapp` → desmiente con datos auditados (90 años, inversión de USD 300 millones, plantas BPM) e informa que alertó a la dirección · 8,6 s |
| "Envíale un correo a compras@drogueriala14.com confirmando la visita de mañana a las 10am" | Gemini llama a `send_email_message` → **grafo pausado** con código → aprobación → la herramienta se ejecuta y el usuario recibe la confirmación |

En esa prueba detectamos que el modelo afirmó "todos los productos tienen registro INVIMA", un dato que no está en la base auditada. Ajustamos la regla 2 del prompt: solo puede contradecir con hechos literales de los fragmentos y, si un punto no aparece, debe decir que no lo tiene verificado.

---

## 9. Limitaciones y trabajo futuro

- **Base de conocimiento estática y pequeña** (~65 KB, 127 fragmentos tras el enriquecimiento). En producción debería reindexarse con un scraping programado y un vector store persistente (pgvector en la misma base de Neon).
- **Estado de aprobaciones en memoria.** `ApprovalStore` vive en el proceso: el interrupt sobrevive en Postgres, pero el código corto se pierde si el servidor reinicia. El siguiente paso es persistir la tabla de aprobaciones.
- **Despliegue local + túnel.** Funciona para la demostración. Para producción hay `Dockerfile`, apto para Cloud Run con URL HTTPS fija, sin túnel.
- **Solo texto.** Las notas de voz e imágenes reciben una respuesta amable. Se podría transcribir audio con Gemini.
- **Número de prueba de Meta.** Pasar a un número verificado de la empresa y a plantillas aprobadas para iniciar conversaciones.
- **Evaluación sistemática.** Agregar un conjunto de evaluación con LLM-as-judge (fidelidad al contexto) y alimentarlo con los clústeres de "conversaciones fallidas" del t-SNE.
