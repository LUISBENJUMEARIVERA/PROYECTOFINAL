# ADR 0005: Gemini 3.5 Flash con respaldo, timeout de 20 s y reintentos

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

El modelo por defecto del prototipo (`gemini-2.5-flash`, y `gemini-2.5-flash-lite` como respaldo) respondía `404 NOT_FOUND`: ya estaba retirado. En la demo en vivo, la latencia percibida es parte de la evaluación ("sin latencia excesiva"). La red del lugar es inestable: se registraron cortes de DNS y de SSL durante la preparación.

Mediciones del 27/11/2026, una decisión con tool calling:

| Modelo | Latencia |
|---|---|
| gemini-3.5-flash-lite | 0,9 s |
| gemini-3.5-flash | 1,7 s |
| gemini-3.7-flash | 3,0 s |
| gemini-3.8-flash | 3,7 s |

## Decisión

- Modelo principal `google_genai:gemini-3.5-flash` y respaldo `google_genai:gemini-3.5-flash-lite` con `ModelFallbackMiddleware`. Ambos se configuran por `.env`.
- `ModelRetryMiddleware(max_retries=1)` con backoff exponencial para 429 y 503.
- Timeout de 20 s por llamada.
- `ToolCallLimitMiddleware(run_limit=8)` para cortar bucles.
- Temperatura 0,2.

## Consecuencias

- El análisis t-SNE mostró que la configuración inicial (timeout de 40 s y dos reintentos) producía turnos de más de 30 s, con un máximo de 191 s, antes de pasar al respaldo. Con 20 s y un reintento, el peor caso queda acotado a unos 45 s antes del modo contingencia.
- Las respuestas con una consulta RAG tardan unos 5 s y las directas unos 2 s; la mediana del dataset fue 8,6 s, con la red inestable.
- Un modelo más rápido reduce algo la calidad de redacción frente a 3.8; no se observaron errores de selección de herramienta en las pruebas.
- El proveedor se cambia por configuración (`LLM_MODEL=openai:gpt-4o-mini` u `ollama:…`) gracias a `init_chat_model`.

## Alternativas consideradas

- **gemini-3.8-flash como principal.** Mejor redacción, el doble de latencia.
- **Ollama local.** Sin costo, pero lento en un portátil y poco fiable con herramientas.
- **Sin respaldo.** Descartada: una caída del proveedor dejaría al bot sin responder.
