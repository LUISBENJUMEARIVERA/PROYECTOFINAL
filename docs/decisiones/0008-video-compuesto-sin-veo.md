# ADR 0008: Video compuesto sin acceso a Veo

- Estado: aceptada
- Fecha: 2026-11-28

## Contexto

El dueño pidió que el agente produjera piezas gráficas y videos promocionales bajo demanda, inicialmente con Canva y Google Flow. Al listar los modelos disponibles con la API key del proyecto:

- Hay modelos de imagen: `gemini-3.1-flash-image`, `gemini-3-pro-image`, `gemini-nano-banana-2.1`, entre otros.
- No hay ningún modelo con `predictLongRunning`, es decir, no hay acceso a Veo (video generativo); este suele requerir facturación activa en Google Cloud.
- Canva Connect exige registrar una aplicación OAuth, y el llenado automático de plantillas es una función del plan Enterprise.

## Decisión

- `create_marketing_image`: genera la pieza con `gemini-3.1-flash-image` (unos 8 s), la recorta a 1080×1080, la guarda en `/media` (pública a través del túnel) y la envía al usuario. Si luego se pide publicarla, `publish_instagram_post` recibe esa URL y pasa por el HITL.
- `create_promo_video`: compone un reel a partir de recursos generados:
  1. Gemini escribe un guion JSON de 3 escenas (narración e indicaciones visuales).
  2. `gemini-3.1-flash-image` genera cada escena.
  3. edge-tts narra cada escena con la voz `es-CO-GonzaloNeural`.
  4. ffmpeg (incluido con `imageio-ffmpeg`, sin instalación del sistema) aplica `zoompan` alternando acercamiento y alejamiento, ajusta cada segmento a su audio y concatena.
- La producción corre en un hilo de fondo: la herramienta responde de inmediato y el video se envía por WhatsApp o Telegram al terminar.

## Consecuencias

- Prueba del 28/11/2026: reel de 20,8 s y 2 MB producido en 47 s, por debajo del límite de 16 MB de WhatsApp.
- El resultado es una presentación narrada con movimiento de cámara, no video generativo con animación real. La herramienta lo describe así.
- Todo el pipeline usa la misma API key y no agrega cuentas.
- Si el proyecto obtiene acceso a Veo, basta con reemplazar `_render_video` sin cambiar el contrato de la herramienta.
- Las indicaciones visuales incluyen una guarda contra logotipos y marcas registradas reales.

## Alternativas consideradas

- **Canva Connect.** Descartada por la configuración OAuth y la restricción de plan.
- **Veo / Google Flow.** No disponible con la cuenta actual.
- **Plantillas de video fijas con texto superpuesto.** Descartada: menor valor que las escenas generadas a partir del tema.
