"""Configuración de pruebas: aisladas de internet, de Gemini y de la base de datos real.

Las variables se fijan ANTES de importar `src`, porque `Settings` se lee al importar.
"""

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="tq_tests_")
os.environ.update(
    {
        "GOOGLE_API_KEY": "",
        "GEMINI_API_KEY": "",
        "DATABASE_URL": "",
        "TELEGRAM_BOT_TOKEN": "",
        "WHATSAPP_SIMULATION_MODE": "true",
        "WHATSAPP_API_TOKEN": "",
        "WHATSAPP_APP_SECRET": "",
        "OWNER_WHATSAPP_NUMBER": "+573009998877",
        "OWNER_TELEGRAM_CHAT_ID": "",
        "EMAIL_SIMULATION_MODE": "true",
        "OPENCLAW_ENABLED": "false",
        "CONVERSATIONS_LOG_PATH": os.path.join(_TMP, "turns.jsonl"),
        "RUNTIME_DIR": _TMP,
    }
)
