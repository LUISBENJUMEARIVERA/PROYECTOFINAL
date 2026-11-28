# ADR 0003: PostgresSaver en Neon con pool de conexiones

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

El agente necesita memoria de corto y largo plazo por usuario, y debe sobrevivir a los reinicios: durante la preparación, el servidor se reinició decenas de veces. La rúbrica exige `PostgresSaver`. El prototipo usaba `MemorySaver` como respaldo silencioso, con lo que la memoria se perdía en cada reinicio sin que nadie lo notara. Además, los interrupts del Human-in-the-Loop deben persistir mientras el dueño decide.

## Decisión

- Usar `PostgresSaver` sobre un `psycopg_pool.ConnectionPool` contra Neon (PostgreSQL gestionado):
  - `check=ConnectionPool.check_connection` revisa la conexión antes de usarla, porque Neon suspende el cómputo inactivo y cierra las conexiones ociosas.
  - `prepare_threshold=None`, por compatibilidad con el endpoint con pooler.
  - `autocommit=True` y `row_factory=dict_row`, como requiere el saver.
- `thread_id = "<canal>:<usuario>"` (por ejemplo, `whatsapp:+57…`, `telegram:8748…`). Cada persona tiene su historial por canal.
- Si no hay `DATABASE_URL` o la base no responde, se usa `MemorySaver` y se emite una advertencia visible en el arranque y en `/health`.
- `SummarizationMiddleware` resume la conversación al pasar de 40 mensajes y conserva los 16 recientes.
- La misma base guarda la tabla `conversation_turns` para el análisis t-SNE.

## Consecuencias

- La memoria se conserva entre reinicios. Se verificó con "¿cómo me llamo?" después de reiniciar.
- El interrupt del HITL vive en el checkpointer. Sin embargo, el código corto de aprobación vive en memoria (`ApprovalStore`): si el servidor se reinicia, el grafo sigue pausado, pero el dueño pierde el código. Es una limitación conocida.
- La primera conexión tras un periodo inactivo tarda unos segundos (13,9 s medidos en la primera prueba) mientras Neon despierta. El mensaje de calentamiento de la demo lo cubre.
- El mismo usuario en dos canales tiene dos memorias distintas. Es intencional: los canales no comparten identidad verificable.

## Alternativas consideradas

- **PostgreSQL local en Windows.** Descartada: instalación pesada la noche anterior a la demo y memoria atada a un solo equipo.
- **SQLite (SqliteSaver).** Descartada: no cumple la rúbrica y no soporta varias réplicas.
- **Redis.** Descartada: otra pieza de infraestructura sin beneficio para el volumen esperado.
