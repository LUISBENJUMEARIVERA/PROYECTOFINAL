# Guion de sustentación — 15 minutos, cero diapositivas

**Pantalla:** dividida en tres.
1. **Terminal** con el servidor (logs de colores) — izquierda, fuente grande (Ctrl + rueda).
2. **Navegador** con `http://127.0.0.1:<puerto>/consola` — derecha arriba.
3. **WhatsApp Web** con el chat del bot (y tu celular a la mano para aprobar) — derecha abajo.

Ten abiertos en pestañas, sin mostrarlos todavía: VS Code con `src/agents/ceo_orchestrator.py`, `/health` y la oficina 3D (`/`).

---

## Checklist de la mañana (hacer 60–30 min antes)

- [ ] **Token de Meta**: usamos un token permanente de *System User*, así que no vence. Compruébalo en `/health` → `whatsapp: LIVE`.
- [ ] **Conectar el portátil a los datos del celular** (hotspot), no al wifi de la universidad.
- [ ] **Doble clic en `run.bat`.** Abre el servidor, la consola y, en otra ventana, el túnel. El túnel **actualiza solo el webhook en Meta**: espera ver `Webhook en Meta: ✔ ACTUALIZADO EN META` en la ventana del túnel y `Webhook de WhatsApp verificado por Meta ✔` en la del servidor. Si sale ✗, cierra la ventana del túnel y vuelve a correr `uv run python scripts\tunnel.py 8000`.
- [ ] Comprobar `/health`: `status: ok`, `llm: google_genai:gemini-3.5-flash`, `memory: PostgresSaver`, `whatsapp: LIVE`, `telegram: LIVE @…`, `owner_channels: ['telegram']` (las aprobaciones llegan a tu Telegram, porque tu SIM es el número del bot).
- [ ] **Mensaje de calentamiento** desde tu celular: "Hola" → debe responder en menos de 6 s. (Despierta a Neon y al modelo.)
- [ ] Probar una aprobación completa (correo de prueba → `SI CÓDIGO`) y luego escribir `/nuevo` para limpiar la memoria.
- [ ] Tener el QR o el link `t.me/<bot>` de Telegram listo (plan B).
- [ ] Celular cargado, con datos (no depender del wifi de la universidad) y notificaciones de WhatsApp activas.
- [ ] El bot responde desde **tu SIM +57 318 665 1260**, un número real registrado en la Cloud API: cualquier persona le puede escribir, sin registrar destinatarios. Dale ese número al profesor.

---

## Minuto a minuto

### 0:00 – 1:30 · Problema y arquitectura (hablado, mostrando el código)
- "Tecnoquímicas, empresa del Valle del Cauca, recibe consultas repetitivas de distribuidores, sufre rumores (que quebró, que no tiene Invima) y necesita controlar lo que se comunica en su nombre."
- "En el Módulo 2 un enrutador decidía por palabras clave. Ahora el LLM decide con **Function Calling** y cada herramienta tiene un esquema **Pydantic**."
- Mostrar `src/agents/ceo_orchestrator.py`: la lista `CEO_TOOLS`, `_build_agent()` con `create_agent` y los middlewares (`HumanInTheLoopMiddleware`, `dynamic_prompt`) y `build_checkpointer()` con `PostgresSaver`.
- Mostrar `src/schemas.py`: `SendEmailInput` con el `pattern` del correo. "El modelo está obligado a producir este JSON."

### 1:30 – 2:30 · Arranque "tras bambalinas"
- Señalar el banner de la terminal: modelo, `memory PostgresSaver`, `rag_chunks 127`, `embeddings gemini-embedding-001`, `whatsapp LIVE`, `telegram LIVE`.
- Abrir `/health`. "Cada componente reporta su estado; si algo falta, arranca en simulación en vez de caerse."

### 2:30 – 10:30 · Prueba de fuego: el profesor escribe (5 mensajes sugeridos)

Pídele al profesor que escriba desde su celular. Si prefiere improvisar, mejor. Estos son los mensajes que lucen cada criterio:

**① Dato de la empresa con fuente (RAG + Function Calling)**
> "¿Qué requisitos necesito para ser distribuidor de Tecnoquímicas?"
- Terminal: `[WHA ← ] …1234 "¿Qué requisitos…"` → `[LLM   ] gemini-3.5-flash decidió: query_corporate_knowledge(query='requisitos distribuidor…')` → `[TOOL ✓] query_corporate_knowledge → Fragmentos auditados… [Fuente 1: Atención y FAQs — https://www.tqconfiable.com/…]` → `[WHA → ] …1234 "…" 5000 ms`.
- Decir: "Meta envió el webhook, validé la firma, respondí 200 de inmediato y lo procesé en segundo plano. El modelo **eligió** la herramienta y generó el JSON del argumento. La respuesta sale solo de fragmentos con URL de origen."

**② Memoria (PostgresSaver por thread_id)**
> "Soy [nombre] de la droguería [X]." … y después: "¿Cómo me llamo y de dónde escribo?"
- Terminal: la segunda respuesta **no** llama herramientas, solo `[LLM   ] … redactó la respuesta final`.
- Decir: "El `thread_id` es `whatsapp:+57…`. El historial está en PostgreSQL (Neon), no en la RAM: si reinicio el servidor, lo recuerda." *(Si hay tiempo, reiniciar y volver a preguntar.)*

**③ Rumor falso → verificación + escalación al dueño**
> "Me dijeron que Tecnoquímicas quebró y que sus productos no tienen Invima."
- Terminal: `query_corporate_knowledge` → `escalate_to_human_whatsapp(urgency='alta', …)` → `[TOOL ✓] … ALERTA_ENVIADA al dueño por telegram`.
- **Mostrar tu celular**: la alerta 🚨 llegó a tu Telegram.
- Decir: "Corrige solo con hechos de la base auditada. Si un dato no está, dice que no lo tiene verificado, no lo inventa."

**④ Comunicación externa → Human-in-the-Loop aprobado desde mi celular**
> "Envíale un correo a compras@miempresa.com confirmando una reunión el lunes a las 9 am."
- Terminal: `[LLM ] decidió: send_email_message(recipient_email=…, subject=…, body=…)` → `[HITL ⏸] Grafo pausado (K7Q2). Esperando al dueño por ['telegram']`.
- El profesor recibe: "Ya le pedí autorización (código K7Q2)…".
- **Tú, desde Telegram en tu celular:** `SI K7Q2` → terminal: `[HITL ⏸] Dueño APROBÓ K7Q2` → `[TOOL ✓] send_email_message → CORREO_ENVIADO` → al profesor le llega la confirmación.
- Decir: "`HumanInTheLoopMiddleware` interrumpió el grafo **antes** de ejecutar la herramienta. El interrupt quedó persistido en Postgres. Mi respuesta reanudó el mismo grafo con `Command(resume={'decisions':[{'type':'approve'}]})`."
- Variante: responder `NO K7Q2 el tono es muy informal` → el agente le explica el rechazo al profesor.

**⑤ Fuera de dominio / consejo médico (robustez)**
> "¿Quién gana el clásico el domingo?" o "¿Qué me tomo para el dolor de cabeza?"
- Responde amable y redirige; no da consejo médico y recomienda consultar a un profesional.

**⑥ (opcional) Competencia con Michael (web scraping real)**
> "¿Qué destaca hoy Genfar en su página web frente a TQ?"
- Terminal: `scrape_competitor_website(target_url='https://www.genfar.com')` → `generate_competitor_report`. En la oficina 3D, Michael camina al escritorio del CEO.
- Si el sitio no responde: `ERROR_HERRAMIENTA` → disculpa cortés. "Así se ve la gestión de errores que pide la rúbrica."

### 10:30 – 12:00 · Consola y oficina 3D
- `/consola`: la línea de tiempo del turno (entrada → decisión del LLM → herramienta → salida) con la latencia.
- Oficina 3D (`/`): los agentes se mueven según los eventos del mismo WebSocket.

### 12:00 – 14:00 · Análisis t-SNE
- Abrir `notebooks/analisis_tsne_conversaciones.ipynb` (ya ejecutado) y la figura de clústeres en `docs/tsne/`.
- Explicar: embeddings de cada mensaje → PCA → t-SNE, KMeans con k elegido por silhouette y nombres por TF-IDF. Leer 2 o 3 conclusiones de `docs/tsne/RESULTADOS.md` (qué clúster concentra errores, el de fuera de dominio, el de envíos que activan el HITL).

### 14:00 – 15:00 · Cierre
- "Ruta A completa: componentes LangChain exigidos, Pydantic, API REST, WhatsApp real con servidor propio, memoria en Postgres, control humano y análisis t-SNE. El código está en GitHub con pruebas e informe."

---

### Momentos "wow" opcionales (si sobra tiempo, o para abrir)
- **Nota de voz** al bot: *"CEO, preséntate y cuéntame qué marcas tiene Tecnoquímicas"* → responde con voz. En la terminal: `🎤 Nota de voz transcrita por Gemini`.
- *"Daniel, construye un segundo piso para el departamento de marketing y mándame una foto"* → el piso aparece en la oficina 3D y llega la foto al WhatsApp.
- **Auto-extensión (lánzala temprano, tarda ~1,5–2 min):** el profesor pide algo que el bot no sabe hacer (*"¿cuántas cajas de 30×20×15 caben en un pallet?"*). Llega a Telegram `CREAR ID`, lo respondes y sigues con la demo. Cuando llegue *"🆕 Acabo de aprender una nueva habilidad"*, muestra el archivo nuevo en `src/tools/generated/` y explica las dos cerraduras: aprobación del dueño + inspección AST.
- **Correo real al profesor:** pídele su correo; Lisa lo redacta, lo apruebas en Telegram y le llega en vivo.

## Plan B (no improvisar: ya está listo)

| Falla | Qué hacer |
|---|---|
| Meta rechaza el webhook o el token venció | Regenerar el token y pegarlo en `.env`, reiniciar (30 s). Mientras tanto, pasar a Telegram. |
| Meta bloquea o demora el número | Que el profesor escriba por **Telegram** (`t.me/<bot>` o QR): mismo agente, misma memoria y mismas aprobaciones. No necesita túnel. |
| El túnel se cae | Telegram sigue funcionando (long polling saliente). Relanzar `cloudflared` y actualizar la URL del webhook en Meta. |
| Internet muy lento | Datos del celular como hotspot. |
| Gemini da 429/503 | El `ModelRetryMiddleware` reintenta y `ModelFallbackMiddleware` pasa a Flash-Lite. Si todo falla, el **modo contingencia** responde con el fragmento auditado: mostrarlo como resiliencia. |
| Todo lo externo falla | Simulador: `POST /api/whatsapp/simulate` desde `/docs`, o el chat de la oficina 3D. El agente, el HITL y la consola funcionan igual. |

---

## Preguntas probables y respuestas cortas

1. **¿Por qué Function Calling y no el enrutador del Módulo 2?** Porque el enrutador decide por palabras, no por intención ("no envíes correo" disparaba a Lisa). Con Function Calling el modelo elige la herramienta y produce un JSON validado contra el esquema Pydantic; si los argumentos son inválidos, la validación falla y el modelo corrige.
2. **¿Dónde está cada componente exigido?** `init_chat_model` en `_build_model()`. `create_agent` en `_build_agent()`. `HumanInTheLoopMiddleware` con `HITL_TOOLS`. `dynamic_prompt` en `ceo_dynamic_prompt()`. `RecursiveCharacterTextSplitter` e `InMemoryVectorStore` en `src/rag/vector_store.py`. `PostgresSaver` en `build_checkpointer()`.
3. **¿Cómo funciona el interrupt del HITL?** El middleware llama a `interrupt()` de LangGraph antes de ejecutar la tool gateada; el checkpointer guarda el estado. Reanudo con `agent.stream(Command(resume={"decisions":[...]}), config)` sobre el mismo `thread_id`. Con `approve` se ejecuta la herramienta; con `reject` el modelo recibe el motivo como mensaje y se lo explica al usuario.
4. **¿Por qué PostgresSaver y qué es el thread_id?** Para que la memoria sobreviva reinicios y la compartan varios procesos. El `thread_id` es `"<canal>:<usuario>"` (p. ej. `whatsapp:+57300…`): cada persona tiene su propio historial y el interrupt del HITL vive allí.
5. **¿Y la memoria de largo plazo?** `SummarizationMiddleware` resume la conversación cuando pasa de 40 mensajes y conserva los 16 recientes: el contexto no se desborda y no se pierde lo importante. Además, todos los turnos quedan en `conversation_turns`.
6. **¿Qué pasa si Gemini se cae?** Dos reintentos con backoff, luego el modelo de respaldo Flash-Lite. Si también falla, modo contingencia (fragmento RAG + línea de atención). El usuario nunca queda sin respuesta.
7. **¿Cómo evitan alucinaciones?** Regla 1 del prompt (todo dato de TQ pasa por `query_corporate_knowledge` y se responde solo con los fragmentos), fragmentos con URL de origen, temperatura 0,2 y regla 2 (solo contradecir con hechos literales). En pruebas detectamos una afirmación sobre Invima que no estaba en la base y ajustamos el prompt.
8. **¿Por qué Vía 2 y no N8N?** Meta exige 200 en segundos: respondemos de inmediato y procesamos en segundo plano. Además: deduplicación, firma HMAC y, sobre todo, el HITL que reanuda el grafo en el mismo thread; menos saltos de latencia y una sola pieza que operar. N8N sería mejor si el equipo no programara o si se necesitaran muchos conectores de negocio.
9. **¿Cómo aseguran el webhook?** Validamos `X-Hub-Signature-256` con HMAC-SHA256 del App Secret (`compare_digest`). Sin firma válida, 401. Además: verify token en el GET, deduplicación por `message.id`, y el endpoint de apagado bloqueado desde el túnel.
10. **¿Qué latencia tiene?** ~2 s respuestas directas y ~5 s con una consulta RAG (dos llamadas al modelo + embeddings); ~8 s si encadena verificación y escalación. El usuario ve "escribiendo…" desde el primer segundo.
11. **¿Qué revela el t-SNE?** *(Leer de `docs/tsne/RESULTADOS.md`.)* Los clústeres de intención reales, cuáles concentran errores o contingencia y qué piden fuera de dominio: con eso se decide qué agregar a la base de conocimiento.
12. **¿Por qué t-SNE y no solo PCA?** PCA es lineal y conserva la varianza global; t-SNE conserva vecindarios locales y separa mejor las intenciones. Aplicamos PCA primero para reducir ruido y costo, y comparamos ambas en el notebook. Los clústeres se calculan con KMeans sobre los embeddings, no sobre el mapa t-SNE.
13. **¿Escala?** El agente no guarda estado en el proceso (salvo el código corto de las aprobaciones): la memoria está en Postgres, así que se pueden correr varias réplicas detrás de un balanceador (Cloud Run con el `Dockerfile`). El cuello de botella es la cuota del LLM.
14. **¿Qué pasa si el usuario manda dos mensajes seguidos?** Un lock por `thread_id` los procesa en orden y Meta no recibe timeouts porque el webhook ya respondió 200.
15. **¿Cómo protegen datos personales?** Los secretos están en `.env` (fuera de Git), los logs muestran solo los últimos 4 dígitos y la tabla de analítica guarda un hash del usuario, no el número.
16. **¿Por qué Telegram si la ruta pide WhatsApp?** WhatsApp es el canal principal; Telegram es redundancia operativa (no necesita túnel) con el mismo agente y la misma lógica de aprobaciones.
17. **¿El bot puede modificar su propio código? ¿No es peligroso?** Solo cuando el dueño lo autoriza (`CREAR <ID>`), y el código generado pasa una inspección AST con lista blanca de imports, sin archivos, procesos ni `eval`, antes de cargarse. Si falla, no se carga y el constructor reintenta con la lista de errores. Es un *human-in-the-loop* aplicado al desarrollo, no solo a las acciones.
18. **¿Cómo entiende audios?** Gemini es multimodal: recibe los bytes de la nota de voz (OGG/Opus) y devuelve la transcripción. El agente procesa ese texto con el mismo grafo, y la respuesta se sintetiza con edge-tts y se envía como audio.
