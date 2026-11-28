---
name: tq-ceo-office-os
description: Conecta OpenClaw con la Oficina 3D Multi-Agente de Tecnoquímicas S.A. (CEO, Lisa Comunicaciones y Michael Inteligencia Competitiva).
---

# Skill OpenClaw: CEO Multi-Agent OS (Módulo 3)

Cuando el usuario pida desde OpenClaw ejecutar tareas corporativas, enviar comunicaciones por WhatsApp/correo (Lisa) o investigar competencia por web scraping (Michael):

1. Envía una petición `POST` a `http://127.0.0.1:8000/api/openclaw/webhook` con JSON:
   ```json
   {
     "session_id": "openclaw-cli",
     "command": "<instrucción del usuario>",
     "target_agent": "ceo"
   }
   ```
2. Consulta el estado de la pasarela en `GET http://127.0.0.1:8000/api/openclaw/status`.
3. Si `hitl_required` es `true`, notifica al usuario que el CEO ha iniciado una llamada/alerta de WhatsApp para confirmación humana.
