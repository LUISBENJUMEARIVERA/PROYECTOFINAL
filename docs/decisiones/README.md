# Registro de decisiones de arquitectura (ADR)

Cada documento registra una decisión significativa con el formato: contexto, decisión, consecuencias y alternativas consideradas. Los ADR no se reescriben: si una decisión cambia, se agrega uno nuevo que la reemplaza.

| ADR | Decisión | Estado |
|---|---|---|
| [0001](0001-function-calling-pydantic.md) | Function Calling con esquemas Pydantic en lugar del enrutador por palabras clave | Aceptada |
| [0002](0002-servidor-propio-via-2.md) | Servidor de integración propio (Vía 2) en lugar de N8N | Aceptada |
| [0003](0003-postgressaver-neon.md) | PostgresSaver en Neon con pool de conexiones y `thread_id = canal:usuario` | Aceptada |
| [0004](0004-hitl-acciones-externas.md) | Human-in-the-Loop solo para acciones externas | Aceptada |
| [0005](0005-gemini-respaldo-reintentos.md) | Gemini 3.5 Flash con modelo de respaldo, timeout de 20 s y reintentos | Aceptada |
| [0006](0006-telegram-y-vigia-webhook.md) | Telegram por long polling como respaldo y vigía del webhook | Aceptada |
| [0007](0007-auto-extension-inspeccion-ast.md) | Auto-extensión con aprobación humana e inspección AST | Aceptada |
| [0008](0008-video-compuesto-sin-veo.md) | Video compuesto (Gemini Image + TTS + ffmpeg) ante la falta de acceso a Veo | Aceptada |
