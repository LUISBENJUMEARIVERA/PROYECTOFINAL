"""Herramienta de Lisa: publicar en Instagram (Instagram Graph API · Content Publishing).

Flujo de la API de Meta:
  1. POST /{ig-user-id}/media         (image_url pública + caption) → id del contenedor
  2. GET  /{container}?fields=status_code  hasta que esté FINISHED
  3. POST /{ig-user-id}/media_publish (creation_id)            → id de la publicación

Instagram descarga la imagen desde una URL pública. Si no viene una, Lisa genera una tarjeta
1080×1080 con el titular y la sirve en `/media/<archivo>.jpg` a través del túnel HTTPS.

Es una acción PÚBLICA en nombre de la empresa: está protegida por HumanInTheLoopMiddleware
(el dueño la aprueba en Telegram antes de que se ejecute). Además, el código agrega siempre una
nota de demostración académica al pie, porque la cuenta no es oficial de Tecnoquímicas.
"""

import textwrap
import time
import uuid
from pathlib import Path

import httpx
from langchain_core.tools import tool
from PIL import Image, ImageDraw, ImageFont

from src.config import settings
from src.events import event_bus
from src.schemas import AgentVisualEvent, InstagramPostInput

MEDIA_DIR = settings.runtime_dir / "media"
DISCLAIMER = "\n\n— Publicación de demostración de un proyecto académico (UAO). No es un comunicado oficial de Tecnoquímicas S.A."
GRAPH = "https://graph.facebook.com/v21.0"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("arialbd.ttf" if bold else "arial.ttf")):
        try:
            return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_card(headline: str) -> Path:
    """Tarjeta cuadrada con degradado azul–turquesa, titular y firma."""
    w = h = 1080
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):  # degradado vertical #0b1f3a → #0e7c7b
        t = y / h
        color = (int(11 + (14 - 11) * t), int(31 + (124 - 31) * t), int(58 + (123 - 58) * t))
        for x in range(w):
            px[x, y] = color
    d = ImageDraw.Draw(img)
    d.rectangle([80, 120, 200, 132], fill=(0, 229, 188))
    d.text((80, 160), "TECNOQUÍMICAS · CEO VIRTUAL", font=_font(34, True), fill=(180, 240, 230))
    y = 300
    for line in textwrap.wrap(headline, width=22)[:6]:
        d.text((80, y), line, font=_font(78, True), fill=(255, 255, 255))
        y += 96
    d.text((80, h - 150), "Demo académica · Agente LangChain + Gemini", font=_font(30), fill=(200, 230, 225))
    d.text((80, h - 105), "Universidad Autónoma de Occidente", font=_font(30), fill=(200, 230, 225))
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = MEDIA_DIR / f"{uuid.uuid4().hex[:12]}.jpg"
    img.save(path, "JPEG", quality=92)
    return path


def _public_base_url() -> str:
    try:
        return (settings.runtime_dir / "public_url.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@tool(args_schema=InstagramPostInput)
def publish_instagram_post(headline: str, caption: str, image_url: str = "") -> str:
    """Lisa: publica un post en la cuenta de Instagram de la empresa (imagen + texto). Si no hay imagen,
    diseña una tarjeta con el titular. Requiere aprobación del dueño. Escribe un caption cercano, con
    emojis moderados y 3–5 hashtags; nunca inventes datos de productos fuera de la base auditada."""
    _walk = lambda action, detail, payload=None: event_bus.emit_sync(  # noqa: E731
        AgentVisualEvent(agent="lisa", action=action, detail=detail, payload=payload or {})
    )
    _walk("walk_to_ceo", "Lisa prepara la publicación de Instagram.")
    if not image_url:
        base = _public_base_url()
        if not base:
            return "ERROR_HERRAMIENTA: no hay túnel público activo para servir la imagen a Instagram. Pide reintentar en un minuto."
        image_url = f"{base}/media/{render_card(headline).name}"
    full_caption = (caption.strip() + DISCLAIMER)[:2200]

    if not (settings.instagram_account_id and settings.whatsapp_api_token):
        _walk("walk_to_cubicle", "Lisa regresa a su cubículo.")
        return f"INSTAGRAM_SIMULADO: no hay cuenta configurada; la imagen quedó en {image_url}. NO se publicó nada. Díselo al usuario."

    params = {"access_token": settings.whatsapp_api_token}
    ig = settings.instagram_account_id
    try:
        r = httpx.post(f"{GRAPH}/{ig}/media", params=params, data={"image_url": image_url, "caption": full_caption}, timeout=60)
        r.raise_for_status()
        container = r.json()["id"]
        for _ in range(20):  # Instagram procesa la imagen de forma asíncrona
            status = httpx.get(f"{GRAPH}/{container}", params={**params, "fields": "status_code"}, timeout=20).json()
            if status.get("status_code") == "FINISHED":
                break
            if status.get("status_code") == "ERROR":
                raise RuntimeError("Instagram no pudo procesar la imagen")
            time.sleep(2)
        r = httpx.post(f"{GRAPH}/{ig}/media_publish", params=params, data={"creation_id": container}, timeout=60)
        r.raise_for_status()
        media_id = r.json()["id"]
        permalink = httpx.get(f"{GRAPH}/{media_id}", params={**params, "fields": "permalink"}, timeout=20).json().get("permalink", "")
    except httpx.HTTPStatusError as exc:
        _walk("walk_to_cubicle", "Lisa regresa a su cubículo tras un error de Instagram.")
        return f"ERROR_HERRAMIENTA: Instagram rechazó la publicación ({exc.response.text[:200]}). Discúlpate y ofrece reintentar."
    except Exception as exc:  # noqa: BLE001
        _walk("walk_to_cubicle", "Lisa regresa a su cubículo tras un error de Instagram.")
        return f"ERROR_HERRAMIENTA: no se pudo publicar en Instagram ({type(exc).__name__}: {exc}). Discúlpate y ofrece reintentar."

    _walk("deliver_report", f"Lisa publicó en Instagram: {permalink}", {"permalink": permalink, "image_url": image_url})
    _walk("walk_to_cubicle", "Lisa regresa a su cubículo de Comunicaciones.")
    return f"INSTAGRAM_PUBLICADO de verdad: {permalink} — comparte este enlace con el usuario."
