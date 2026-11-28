"""Estudio creativo de Lisa: imágenes con Gemini Image (Nano Banana) y reels narrados.

- `create_marketing_image`: Gemini genera una imagen publicitaria, se guarda en /media (pública por el
  túnel) y se envía al usuario. Si luego pide publicarla, Lisa usa `publish_instagram_post` con esa URL.
- `create_promo_video`: reel de ~20 s. Gemini escribe un guion de 3 escenas → Gemini Image crea cada
  escena → voz neuronal colombiana narra → ffmpeg (incluido vía imageio-ffmpeg) arma el video con
  movimiento de cámara (zoom lento) → se envía como video por WhatsApp/Telegram. Corre en segundo plano.

Nota: la cuenta de Google del proyecto no tiene acceso a Veo (video generativo); por eso el video se
compone a partir de imágenes generadas + narración, todo con la misma API key de Gemini.
"""

import io
import json
import math
import re
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

import imageio_ffmpeg
from google import genai
from google.genai import types
from langchain_core.tools import tool
from PIL import Image
from pydantic import BaseModel, Field

from src.channels import telegram, whatsapp
from src.config import settings
from src.events import current_requester, event_bus
from src.observability import log_info, log_warn
from src.schemas import AgentVisualEvent

MEDIA_DIR = settings.runtime_dir / "media"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
STYLE_GUARD = (
    " Estilo publicitario profesional, alta calidad. No incluyas logotipos ni marcas registradas reales; "
    "si hay texto, que sea mínimo y en español."
)


_CLIENT: genai.Client | None = None


def _client() -> genai.Client:
    """Cliente único: si se crea y se descarta en la misma línea, el SDK cierra la conexión antes de usarla."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = genai.Client(api_key=settings.google_key)
    return _CLIENT


def generate_image(prompt: str) -> bytes:
    """Genera una imagen y la devuelve como JPEG cuadrado 1080×1080."""
    resp = _client().models.generate_content(
        model=settings.image_model,
        contents=prompt + STYLE_GUARD,
        config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
    )
    for part in resp.candidates[0].content.parts:
        if part.inline_data and part.inline_data.data:
            img = Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
            side = min(img.size)
            left, top = (img.width - side) // 2, (img.height - side) // 2
            img = img.crop((left, top, left + side, top + side)).resize((1080, 1080))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=90)
            return buf.getvalue()
    raise RuntimeError("Gemini no devolvió imagen (posible filtro de seguridad).")


def _save_media(data: bytes) -> tuple[Path, str]:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = MEDIA_DIR / f"{uuid.uuid4().hex[:12]}.jpg"
    path.write_bytes(data)
    try:
        base = (settings.runtime_dir / "public_url.txt").read_text(encoding="utf-8").strip()
    except OSError:
        base = ""
    return path, f"{base}/media/{path.name}" if base else ""


def _send_image(channel: str, user_id: str, data: bytes, caption: str) -> dict:
    if channel == "whatsapp":
        return whatsapp.send_image(user_id, data, caption)
    if channel == "telegram":
        return telegram.send_photo(user_id, data, caption)
    return {"status": "returned_in_http_response"}


# ------------------------------------------------------------------- imagen
class MarketingImageInput(BaseModel):
    prompt: str = Field(..., min_length=10, max_length=800, description="Descripción visual detallada de la imagen a crear.")
    caption: str = Field(default="", max_length=300, description="Texto corto que acompaña la imagen en el chat.")


@tool(args_schema=MarketingImageInput)
def create_marketing_image(prompt: str, caption: str = "") -> str:
    """Lisa: DISEÑA una imagen publicitaria con IA (Gemini Image / Nano Banana) a partir de una descripción y se
    la envía al usuario por su chat. Úsala para 'haz un diseño', 'crea una imagen/post/pieza gráfica'.
    No publica nada: si después piden publicarla, usa publish_instagram_post con la image_url devuelta."""
    req = current_requester.get() or {}
    event_bus.emit_sync(AgentVisualEvent(agent="lisa", action="walk_to_ceo", detail="Lisa diseña una pieza gráfica con IA."))
    try:
        data = generate_image(prompt)
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: no se pudo generar la imagen ({type(exc).__name__}: {str(exc)[:150]}). Ofrece reintentar con otra descripción."
    _, url = _save_media(data)
    rec = _send_image(req.get("channel", ""), req.get("user_id", ""), data, caption or "🎨 Diseño creado por Lisa con IA")
    event_bus.emit_sync(AgentVisualEvent(agent="lisa", action="deliver_report", detail="Lisa entregó el diseño.", payload={"image_url": url}))
    if rec.get("status") == "error":
        return f"ERROR_HERRAMIENTA: la imagen se creó ({url}) pero no se pudo enviar por el chat."
    return f"IMAGEN_CREADA y ENVIADA al usuario. image_url={url} (úsala con publish_instagram_post si pide publicarla). No digas que no puedes enviar imágenes."


# -------------------------------------------------------------------- video
class PromoVideoInput(BaseModel):
    topic: str = Field(..., min_length=5, max_length=400, description="Tema o mensaje del video promocional.")


def _script(topic: str) -> list[dict]:
    prompt = (
        "Eres director creativo. Escribe el guion de un reel vertical-cuadrado de ~20 segundos para Tecnoquímicas S.A. "
        f"sobre: {topic}. Devuelve SOLO un JSON: lista de exactamente 3 objetos con las claves "
        '"narration" (frase en español colombiano, máximo 22 palabras, sin inventar cifras) y '
        '"image_prompt" (descripción visual detallada en español de la escena, sin logos reales).'
    )
    resp = _client().models.generate_content(model=settings.llm_model.split(":", 1)[-1], contents=prompt)
    text = re.sub(r"^```(?:json)?|```$", "", (resp.text or "").strip(), flags=re.MULTILINE).strip()
    scenes = json.loads(text)
    return [s for s in scenes if s.get("narration") and s.get("image_prompt")][:3]


def _duration(path: Path) -> float:
    out = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 5.0


def _render_video(topic: str, work: Path) -> Path:
    from src.channels.voice import synthesize

    segments = []
    for i, scene in enumerate(_script(topic)):
        img, audio, seg = work / f"s{i}.jpg", work / f"s{i}.mp3", work / f"s{i}.mp4"
        img.write_bytes(generate_image(scene["image_prompt"]))
        audio.write_bytes(synthesize(scene["narration"]))
        frames = math.ceil((_duration(audio) + 0.5) * 25)
        zoom = "z='min(zoom+0.0009,1.18)'" if i % 2 == 0 else "z='if(eq(on,1),1.18,max(zoom-0.0009,1.0))'"
        subprocess.run(
            [FFMPEG, "-y", "-loglevel", "error", "-i", str(img), "-i", str(audio), "-filter_complex",
             f"[0:v]scale=2160:2160,zoompan={zoom}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1080:fps=25,format=yuv420p[v]",
             "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
             "-c:a", "aac", "-b:a", "128k", "-af", "apad=pad_dur=0.5", "-t", f"{frames / 25:.2f}", str(seg)],
            check=True,
        )
        segments.append(seg)
    concat = work / "list.txt"
    concat.write_text("".join(f"file '{s.as_posix()}'\n" for s in segments), encoding="utf-8")
    final = work / "reel.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                    "-c", "copy", "-movflags", "+faststart", str(final)], check=True)
    return final


def _produce_and_send(topic: str, channel: str, user_id: str) -> None:
    try:
        with tempfile.TemporaryDirectory(prefix="tq_reel_") as tmp:
            video = _render_video(topic, Path(tmp))
            data = video.read_bytes()
            log_info(f"🎬 Reel listo ({len(data) // 1024} KB) — enviando por {channel}")
            caption = f"🎬 Reel creado por Lisa con IA: {topic[:120]}"
            if channel == "whatsapp":
                rec = whatsapp.send_video(user_id, data, caption)
            elif channel == "telegram":
                rec = telegram.send_video(user_id, data, caption)
            else:
                (MEDIA_DIR / "ultimo_reel.mp4").write_bytes(data)
                rec = {"status": "sent_live"}
            if rec.get("status") == "error":
                log_warn(f"No se pudo enviar el reel: {rec.get('error')}")
    except Exception as exc:  # noqa: BLE001
        log_warn(f"Falló la producción del reel: {type(exc).__name__}: {exc}")
        if channel == "whatsapp":
            whatsapp.send_text(user_id, "😔 No logré terminar el video esta vez. ¿Lo intentamos de nuevo con otro tema?")
        elif channel == "telegram":
            telegram.send_message(user_id, "😔 No logré terminar el video esta vez. ¿Lo intentamos de nuevo?")


@tool(args_schema=PromoVideoInput)
def create_promo_video(topic: str) -> str:
    """Lisa: PRODUCE un video corto (reel de ~20 s) con IA: guion de 3 escenas, imágenes generadas, narración con
    voz colombiana y movimiento de cámara. Tarda 1–2 minutos y se envía solo por el chat cuando esté listo.
    Úsala para 'haz un video', 'crea un reel', 'un comercial'."""
    req = current_requester.get() or {}
    event_bus.emit_sync(AgentVisualEvent(agent="lisa", action="walk_to_cubicle", detail="Lisa entra al estudio a producir un reel."))
    threading.Thread(target=_produce_and_send, args=(topic, req.get("channel", ""), req.get("user_id", "")), daemon=True).start()
    return "VIDEO_EN_PRODUCCION: dile al usuario que Lisa está produciendo el reel y que le llegará por este chat en 1–2 minutos."
