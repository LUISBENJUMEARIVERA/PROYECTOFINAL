# ADR 0006: Telegram por long polling y vigía del webhook

- Estado: aceptada
- Fecha: 2026-11-27

## Contexto

El servidor corre en un portátil detrás de NAT. WhatsApp exige una URL HTTPS pública y se usa un quick tunnel de Cloudflare, gratuito y sin cuenta, cuya URL cambia en cada arranque. Tres incidentes de la preparación motivan esta decisión:

1. El registro de la cuenta de WhatsApp tomó varias horas (límite de SMS, una cuenta que dejó de existir con la reestructuración de cuentas de Meta). Hacía falta un canal que funcionara antes.
2. Tras un reinicio, Meta rechazó la actualización automática del webhook porque el túnel aún no propagaba, y quedó apuntando a la URL anterior. El siguiente mensaje real del usuario se perdió sin dejar rastro en el servidor.
3. La red tuvo cortes de DNS y conexiones reiniciadas durante varios minutos.

## Decisión

- **Telegram como canal de respaldo por long polling** (`TelegramPoller`): conexión saliente, sin URL pública ni túnel. Usa el mismo `process_inbound`, el mismo agente y la misma memoria. También es el canal del dueño para aprobaciones y avisos, porque el número de WhatsApp del bot no puede escribirse a sí mismo.
- **Vigía del webhook** (`src/channels/webhook_sync.py`): un hilo que cada 60 s compara la URL registrada en Meta (`webhook_configuration`) con la del túnel actual. Si difieren, verifica que el túnel responda y re-registra la suscripción con el token de app (`APP_ID|APP_SECRET`). Ante un fallo, reintenta cada 10 s.
- `scripts/tunnel.py` espera a que `/health` responda antes de registrar la URL.
- El poller tolera fallos de red: reintenta con backoff y solo advierte tras tres fallos consecutivos; si la red estaba caída al arrancar, identifica el bot en el primer ciclo exitoso.

## Consecuencias

- El tiempo máximo con el webhook desalineado baja de "indefinido" a unos 60 s.
- La demo tiene un plan B que no depende de Meta ni del túnel.
- Costo: dos hilos de fondo más y una llamada a la Graph API por minuto.
- Con una URL estable (Cloud Run o un túnel con nombre), el vigía se vuelve redundante, pero no estorba.

## Alternativas consideradas

- **Túnel con nombre de Cloudflare o ngrok con dominio fijo.** Requiere cuenta y dominio. Es la opción correcta para operación continua.
- **Desplegar en Cloud Run.** Elimina el túnel, pero la oficina 3D y la captura de fotos dependen del navegador local.
- **Actualizar el webhook a mano tras cada reinicio.** Descartada: fue exactamente la causa del mensaje perdido.
