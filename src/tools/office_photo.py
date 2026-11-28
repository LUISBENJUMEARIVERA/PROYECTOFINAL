"""Herramienta: enviar una foto EN VIVO de la oficina 3D por el canal del usuario.

Cómo funciona:
  1. La herramienta emite el evento `capture_snapshot` por WebSocket.
  2. La pestaña abierta de la oficina 3D renderiza el cuadro actual (Three.js) y lo sube a
     `POST /api/office/snapshot`.
  3. La herramienta recibe la imagen (espera hasta 8 s) y la envía como foto por WhatsApp o Telegram.
Si ninguna pestaña de la oficina está abierta, lo dice con honestidad.
"""

import base64
import threading
import uuid

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.channels import telegram, whatsapp
from src.events import current_requester, event_bus
from src.schemas import AgentVisualEvent

_pending: dict[str, dict] = {}


class OfficePhotoInput(BaseModel):
    caption: str = Field(default="Así se ve ahora la oficina 3D de TQ 🏢", max_length=300, description="Texto corto que acompaña la foto.")


def receive_snapshot(snap_id: str, data_url: str) -> bool:
    """Lo llama el endpoint cuando el navegador sube la captura."""
    slot = _pending.get(snap_id)
    if not slot or "," not in data_url:
        return False
    slot["image"] = base64.b64decode(data_url.split(",", 1)[1])
    slot["event"].set()
    return True


@tool(args_schema=OfficePhotoInput)
def send_office_photo(caption: str = "Así se ve ahora la oficina 3D de TQ 🏢") -> str:
    """Toma una foto EN VIVO de la oficina 3D (los agentes, pisos y pantallas tal como están ahora) y se la envía
    al usuario como imagen por su chat. Úsala cuando pida 'una foto', 'muéstrame', 'qué estás haciendo', 'captura'."""
    req = current_requester.get() or {}
    channel, user_id = req.get("channel", ""), req.get("user_id", "")
    snap_id = uuid.uuid4().hex[:10]
    slot = {"event": threading.Event(), "image": None}
    _pending[snap_id] = slot
    event_bus.emit_sync(AgentVisualEvent(agent="ceo", action="capture_snapshot", detail="", payload={"id": snap_id}))
    got = slot["event"].wait(timeout=8)
    _pending.pop(snap_id, None)
    if not got or not slot["image"]:
        return (
            "ERROR_HERRAMIENTA: no hay ninguna pestaña de la oficina 3D abierta para tomar la foto. "
            "Explícalo con amabilidad y ofrece describir lo que está pasando."
        )
    image: bytes = slot["image"]
    if channel == "whatsapp":
        rec = whatsapp.send_image(user_id, image, caption)
    elif channel == "telegram":
        rec = telegram.send_photo(user_id, image, caption)
    else:
        return "FOTO_TOMADA: el usuario está en la consola web y ya ve la oficina en pantalla; no hace falta enviarla."
    if rec.get("status") == "error":
        return f"ERROR_HERRAMIENTA: la foto se tomó pero no se pudo enviar ({rec.get('error', '')[:120]})."
    return "FOTO_ENVIADA: el usuario ya recibió la imagen en su chat. Coméntale brevemente qué se ve (no digas que no puedes enviar fotos)."
