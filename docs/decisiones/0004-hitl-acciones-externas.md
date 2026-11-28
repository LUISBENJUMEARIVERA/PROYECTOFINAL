# ADR 0004: Human-in-the-Loop solo para acciones externas

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

El prototipo aplicaba `HumanInTheLoopMiddleware` a la herramienta de escalación, que en sí misma es solo una notificación al dueño, mientras que los envíos a terceros se ejecutaban sin control. Un agente expuesto a cualquier número de WhatsApp puede ser inducido, por error o por prompt injection, a comunicarse en nombre de la empresa. Al mismo tiempo, pedir aprobación para cada consulta haría inútil al bot.

## Decisión

Solo requieren aprobación las herramientas con efecto externo en nombre de la empresa, declaradas en `HITL_TOOLS`:

- `send_whatsapp_message`: mensaje a un tercero.
- `send_email_message`: correo por SMTP.
- `publish_instagram_post`: publicación pública.

El flujo: el middleware pausa el grafo, `ApprovalStore` genera un código de 4 caracteres, `notify_owner` envía el resumen al dueño por Telegram y el usuario recibe "pendiente de aprobación". El dueño responde `SI CÓDIGO` o `NO CÓDIGO motivo`. `resolve_hitl` reanuda con `Command(resume={"decisions": [...]})` y entrega la respuesta final al usuario original por su canal.

La escalación (`escalate_to_human_whatsapp`) no pasa por aprobación, porque solo avisa. Las herramientas de lectura, la oficina 3D y el estudio creativo tampoco, porque su resultado llega solo a quien lo pidió.

## Consecuencias

- Ninguna comunicación externa sale sin una decisión humana explícita. En la prueba con mensajes reales, el correo quedó pausado con el código 3GW8 hasta la aprobación desde Telegram.
- El rechazo nunca ejecuta la herramienta: el modelo recibe el motivo y se lo explica al usuario (lo cubre la prueba `test_hitl_reject_never_executes_the_tool`).
- Las herramientas informan cuando un envío es simulado. En una prueba, el bot afirmó "correo enviado" con el SMTP en simulación; se corrigió para que nunca afirme una acción que no ocurrió.
- Para la publicación de Instagram, la nota de demostración académica se agrega por código y no depende del modelo.
- Costo: la latencia de esas acciones depende de la persona. El usuario recibe el aviso de espera de inmediato.

## Alternativas consideradas

- **HITL en todas las herramientas.** Descartada por fricción.
- **Ningún HITL, solo reglas en el prompt.** Descartada: un prompt no es un control de seguridad.
- **`interrupt_mode="per_call"`.** Se mantuvo `batched`, porque una sola aprobación por turno basta para el volumen actual.
