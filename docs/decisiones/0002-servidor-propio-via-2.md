# ADR 0002: Servidor de integración propio (Vía 2) en lugar de N8N

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

La rúbrica permite conectar WhatsApp con la API mediante N8N (Vía 1) o con un manejador de webhook propio en FastAPI (Vía 2). El flujo tiene requisitos que no son solo de transporte:

- Meta espera una respuesta 200 en pocos segundos; si no la recibe, reintenta y el usuario recibe respuestas duplicadas.
- Los webhooks deben autenticarse con la firma `X-Hub-Signature-256`.
- El Human-in-the-Loop reanuda un grafo pausado y entrega la respuesta al usuario original, que puede estar en otro canal.
- Las notas de voz y las fotos requieren descargar y subir media a la Graph API.

## Decisión

Implementar la integración en `src/channels/`:

- `router.py` verifica la firma, deduplica por `message.id`, responde 200 de inmediato y procesa en `BackgroundTasks`.
- `whatsapp.py` encapsula la Graph API: texto, imagen, audio, video, marcar como leído e indicador de escritura.
- `delivery.py` entrega por el canal correcto y avisa al dueño.
- `process_inbound` es la lógica común a WhatsApp, Telegram y el simulador.

## Consecuencias

- Un solo proceso que operar y depurar; los logs de canal y de agente quedan en el mismo archivo.
- Menos saltos de red: el mensaje va de Meta al túnel y del túnel a FastAPI, sin un orquestador intermedio.
- La lógica de aprobación (`SI CÓDIGO`, `CREAR ID`) vive junto al agente y comparte el estado de `approvals`.
- Costo: más código propio que mantener (unas 250 líneas en `router.py` y `whatsapp.py`) y responsabilidad directa sobre la seguridad del webhook.
- Se necesita una URL HTTPS pública. En local se usa un quick tunnel de Cloudflare (ver ADR 0006).

## Alternativas consideradas

- **N8N (Vía 1).** Ventajas: interfaz visual, conectores listos y menor barrera para equipos que no programan. Desventajas para este caso: un servicio más que desplegar, reintentos y deduplicación configurados por fuera del código, y el HITL con reanudación de grafo sería un flujo frágil entre dos sistemas. Sería la opción adecuada si la integración fuera solo de transporte o si el negocio necesitara conectar muchos sistemas sin código.
- **Twilio como intermediario.** Descartada: agrega costo por mensaje y otra cuenta, sin ventaja funcional sobre la Cloud API directa.
