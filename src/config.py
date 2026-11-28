"""Configuración centralizada con Pydantic Settings."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    llm_model: str = "ollama:llama3.2"
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Persistence
    database_url: str = ""

    # WhatsApp
    whatsapp_simulation_mode: bool = True
    whatsapp_verify_token: str = "tq_modulo3_verify_token"
    whatsapp_api_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v21.0"
    owner_whatsapp_number: str = "+573000000000"

    # Email
    email_simulation_mode: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # OpenClaw
    openclaw_enabled: bool = True
    openclaw_gateway_url: str = "http://127.0.0.1:18789"
    openclaw_gateway_token: str = ""

    # Paths
    knowledge_base_path: Path = ROOT_DIR / "data" / "knowledge_base.txt"
    conversations_log_path: Path = ROOT_DIR / "data" / "conversations_log.jsonl"


settings = Settings()
