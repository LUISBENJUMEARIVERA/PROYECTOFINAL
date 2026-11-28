"""Notas de voz: transcripción con Gemini (audio nativo) y respuesta hablada con voz neuronal.

Entrada:  nota de voz de WhatsApp (OGG/Opus) → Gemini la transcribe → el agente la procesa como texto.
Salida:   la respuesta del agente → edge-tts (voz colombiana) → MP3 → se envía como audio por WhatsApp.
"""

import asyncio
import re

import edge_tts
from google import genai
from google.genai import types

from src.config import settings

VOICE = "es-CO-GonzaloNeural"
MAX_TTS_CHARS = 700


def transcribe(audio: bytes, mime_type: str) -> str:
    """Transcripción literal en español con Gemini (entiende audio sin pasar por otro servicio)."""
    client = genai.Client(api_key=settings.google_key)
    model = settings.llm_model.split(":", 1)[-1] if settings.llm_model.startswith("google_genai:") else "gemini-3.5-flash"
    resp = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=audio, mime_type=mime_type.split(";")[0]),
            "Transcribe literalmente este audio en español. Devuelve SOLO el texto transcrito, sin comillas ni comentarios.",
        ],
    )
    return (resp.text or "").strip()


def _speakable(text: str) -> str:
    """Quita formato de chat (asteriscos, viñetas, enlaces largos) para que suene natural."""
    text = re.sub(r"https?://\S+", "el enlace que te envié por escrito", text)
    text = re.sub(r"[*_~`#•]", "", text)
    text = re.sub(r"\n+", ". ", text)
    if len(text) > MAX_TTS_CHARS:
        cut = text[:MAX_TTS_CHARS]
        text = cut[: cut.rfind(".") + 1] or cut
        text += " Te dejo el detalle completo por escrito."
    return text


def synthesize(text: str) -> bytes:
    """Convierte la respuesta en MP3 con voz neuronal colombiana."""

    async def _run() -> bytes:
        audio = bytearray()
        async for chunk in edge_tts.Communicate(_speakable(text), voice=VOICE, rate="+6%").stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        return bytes(audio)

    return asyncio.run(_run())
