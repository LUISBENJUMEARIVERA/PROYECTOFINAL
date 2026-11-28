"""Configuración centralizada con Pydantic Settings.

Todas las credenciales se leen del archivo `.env` (nunca se sube a Git).
Si una credencial falta, el módulo correspondiente entra en modo simulación
en lugar de fallar, para que el sistema siempre arranque.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM (LangChain init_chat_model) -----------------------------------
    # Formato "<proveedor>:<modelo>". Ej: google_genai:gemini-3.5-flash,
    # openai:gpt-4o-mini, ollama:qwen2.5:7b
    # gemini-3.5-flash: ~1.7 s por decisión con tool calling (medido el 27/11/2026).
    llm_model: str = "google_genai:gemini-3.5-flash"
    # Modelo de respaldo si el principal falla (cuota, caída del proveedor): ~0.9 s.
    llm_fallback_model: str = "google_genai:gemini-3.5-flash-lite"
    llm_temperature: float = 0.2
    google_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    embeddings_model: str = "models/gemini-embedding-001"
    # Modelo que escribe herramientas nuevas (auto-extensión). Si `claude` (Claude Code CLI) está
    # instalado, se usa Claude en su lugar.
    builder_model: str = "google_genai:gemini-3.8-flash"
    # Generación de imágenes (Nano Banana / Gemini Image): ~8 s por imagen.
    image_model: str = "gemini-3.1-flash-image"

    # --- Persistencia (PostgresSaver + registro de conversaciones) ----------
    database_url: str = ""

    # --- WhatsApp Cloud API (Meta) ------------------------------------------
    whatsapp_simulation_mode: bool = True
    whatsapp_verify_token: str = "tq_modulo3_verify_token"
    whatsapp_api_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_app_id: str = ""  # para que scripts/tunnel.py actualice el webhook en Meta solo
    whatsapp_api_version: str = "v21.0"
    # Número del dueño humano: recibe las aprobaciones Human-in-the-Loop.
    owner_whatsapp_number: str = ""

    # --- Instagram (Lisa publica posts; usa el mismo token de Meta) ---------
    instagram_account_id: str = ""

    # --- Telegram (canal de respaldo, long polling: no requiere URL pública) -
    telegram_bot_token: str = ""
    owner_telegram_chat_id: str = ""

    # --- Correo (Lisa) -------------------------------------------------------
    email_simulation_mode: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # --- OpenClaw Gateway ----------------------------------------------------
    openclaw_enabled: bool = False
    openclaw_gateway_url: str = "http://127.0.0.1:18789"
    openclaw_gateway_token: str = ""

    # --- Rutas ----------------------------------------------------------------
    knowledge_base_path: Path = ROOT_DIR / "data" / "knowledge_base.txt"
    conversations_log_path: Path = ROOT_DIR / "data" / "conversations_log.jsonl"
    runtime_dir: Path = ROOT_DIR / "data" / "runtime"

    # --- Propiedades derivadas -----------------------------------------------
    @property
    def google_key(self) -> str:
        """LangChain y google-genai aceptan GOOGLE_API_KEY o GEMINI_API_KEY."""
        return self.google_api_key or self.gemini_api_key

    @property
    def whatsapp_live(self) -> bool:
        """True solo si hay credenciales reales y la simulación está apagada."""
        return (not self.whatsapp_simulation_mode) and bool(
            self.whatsapp_api_token and self.whatsapp_phone_number_id
        )

    @property
    def telegram_live(self) -> bool:
        return bool(self.telegram_bot_token)


settings = Settings()
