# ADR 0001: Function Calling con esquemas Pydantic

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

La versión anterior del agente (Módulo 2 y el prototipo inicial del Módulo 3) decidía la herramienta con un enrutador por palabras clave (`_deterministic_fallback`). El agente de LangChain existía, pero solo se invocaba si había una llave de OpenAI; en la práctica, ningún mensaje pasaba por el LLM. El enrutador tenía tres problemas:

- Decide por palabras, no por intención: "no le envíes correo a nadie" activaba a Lisa.
- Los argumentos se extraían con expresiones regulares y defaults arbitrarios (por ejemplo, `contacto@cliente-tq.com`).
- Cada caso nuevo exigía otra rama `if`, y el código crecía sin control.

La rúbrica exige Function Calling estricto con esquemas Pydantic.

## Decisión

El único camino de decisión es `create_agent` con `init_chat_model`. Cada herramienta declara un `args_schema` Pydantic en `src/schemas.py`, con descripciones en español y validaciones (por ejemplo, el patrón `^\+?\d{8,15}$` para teléfonos y uno de correo electrónico). El modelo devuelve un `tool_call` en JSON que LangChain valida contra el esquema antes de ejecutar.

El enrutador se eliminó. Si el LLM no está disponible, queda un modo de contingencia (`_degraded`) que solo devuelve el fragmento RAG más cercano, sin intentar adivinar herramientas.

## Consecuencias

- Las decisiones dependen del modelo. Se mitiga con descripciones de herramienta que dicen cuándo usarlas y con reglas explícitas en el prompt dinámico.
- Los argumentos inválidos fallan en la validación y el modelo puede corregirlos en el siguiente paso.
- Agregar una capacidad es agregar una herramienta con su esquema, sin tocar el flujo. Esto habilitó la auto-extensión (ADR 0007).
- Latencia medida con Gemini 3.5 Flash: ~1,7 s por decisión con herramienta y ~5 s para una respuesta con una consulta RAG.
- Las pruebas usan un modelo falso con respuestas guionadas (`ScriptedModel`) para verificar el grafo sin depender de la red.

## Alternativas consideradas

- **Mantener el enrutador y usar el LLM solo para redactar.** Descartada: no cumple la rúbrica y conserva la fragilidad.
- **Structured output con un único esquema de "intención".** Descartada: obliga a escribir un despachador propio y pierde el ciclo herramienta → observación → respuesta que `create_agent` ya resuelve.
- **Ollama con llama3.2 local.** Descartada para producción: en pruebas, el modelo de 3B parámetros fallaba con frecuencia al emitir llamadas a herramientas bien formadas.
