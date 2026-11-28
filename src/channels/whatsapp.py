"""Cliente mínimo de WhatsApp Cloud API (Meta Graph API).

Se usa en tres lugares:
  * para responderle al usuario que escribió al bot (webhook),
  * para que Lisa envíe mensajes (herramienta `send_whatsapp_message`),
  * para pedirle aprobaciones al dueño (Human-in-the-Loop).

En modo simulación no llama a Meta: registra el mensaje y lo muestra en la consola.
"""

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any

import httpx

from src.config import settings

WHATSAPP_MAX_CHARS = 4096


def normalize_phone(phone: str) -> str:
    """'+57 300-123 4567' → '573001234567' (formato que exige Meta)."""
    return "".join(c for c in phone if c.isdigit())


def _graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.whatsapp_api_version}/{settings.whatsapp_phone_number_id}/{path}"


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.whatsapp_api_token}", "Content-Type": "application/json"}


def split_message(text: str, limit: int = WHATSAPP_MAX_CHARS) -> list[str]:
    """Parte respuestas largas respetando saltos de línea (WhatsApp limita a 4096)."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit and current:
            parts.append(current)
            current = ""
        while len(line) > limit:
            parts.append(line[:limit])
            line = line[limit:]
        current += line
    if current:
        parts.append(current)
    return parts


def send_text(to: str, body: str) -> dict[str, Any]:
    """Envía texto. Devuelve un registro con estado `sent_live`, `sent_simulated` o `error`."""
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "to": to,
        "body": body,
        "mode": "PRODUCTION_META_CLOUD_API" if settings.whatsapp_live else "SIMULATED",
        "status": "sent_simulated",
    }
    if not settings.whatsapp_live:
        return record
    try:
        for chunk in split_message(body):
            resp = httpx.post(
                _graph_url("messages"),
                headers=_headers(),
                json={
                    "messaging_product": "whatsapp",
                    "to": normalize_phone(to),
                    "type": "text",
                    "text": {"body": chunk, "preview_url": False},
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            record["api_response"] = resp.json()
        record["status"] = "sent_live"
    except httpx.HTTPStatusError as exc:
        record["status"] = "error"
        record["error"] = f"HTTP {exc.response.status_code}: {exc.response.text[:300]}"
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {exc}"
    return record


def download_media(media_id: str) -> tuple[bytes, str]:
    """Descarga un archivo recibido (p. ej. nota de voz). Devuelve (bytes, mime_type)."""
    meta = httpx.get(
        f"https://graph.facebook.com/{settings.whatsapp_api_version}/{media_id}", headers=_headers(), timeout=15
    ).json()
    resp = httpx.get(meta["url"], headers={"Authorization": f"Bearer {settings.whatsapp_api_token}"}, timeout=30)
    resp.raise_for_status()
    return resp.content, meta.get("mime_type", "audio/ogg")


def send_image(to: str, image: bytes, caption: str = "", mime_type: str = "image/jpeg") -> dict[str, Any]:
    """Sube una imagen a Meta y la envía con pie de foto."""
    record: dict[str, Any] = {"to": to, "body": f"[foto] {caption}", "status": "sent_simulated"}
    if not settings.whatsapp_live:
        return record
    try:
        up = httpx.post(
            _graph_url("media"),
            headers={"Authorization": f"Bearer {settings.whatsapp_api_token}"},
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": ("oficina.jpg", image, mime_type)},
            timeout=30,
        )
        up.raise_for_status()
        resp = httpx.post(
            _graph_url("messages"),
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": normalize_phone(to), "type": "image",
                  "image": {"id": up.json()["id"], "caption": caption[:1000]}},
            timeout=15,
        )
        resp.raise_for_status()
        record["status"] = "sent_live"
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = str(exc)[:200]
    return record


def send_video(to: str, video: bytes, caption: str = "") -> dict[str, Any]:
    """Sube un MP4 (máx. 16 MB en WhatsApp) y lo envía con pie de video."""
    record: dict[str, Any] = {"to": to, "body": f"[video] {caption}", "status": "sent_simulated"}
    if not settings.whatsapp_live:
        return record
    try:
        up = httpx.post(
            _graph_url("media"),
            headers={"Authorization": f"Bearer {settings.whatsapp_api_token}"},
            data={"messaging_product": "whatsapp", "type": "video/mp4"},
            files={"file": ("reel.mp4", video, "video/mp4")},
            timeout=90,
        )
        up.raise_for_status()
        resp = httpx.post(
            _graph_url("messages"),
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": normalize_phone(to), "type": "video",
                  "video": {"id": up.json()["id"], "caption": caption[:1000]}},
            timeout=20,
        )
        resp.raise_for_status()
        record["status"] = "sent_live"
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = str(exc)[:200]
    return record


def send_audio(to: str, audio: bytes, mime_type: str = "audio/mpeg") -> dict[str, Any]:
    """Sube un audio a Meta y lo envía (la respuesta hablada del CEO)."""
    record: dict[str, Any] = {"to": to, "body": "[nota de voz]", "status": "sent_simulated"}
    if not settings.whatsapp_live:
        return record
    try:
        up = httpx.post(
            _graph_url("media"),
            headers={"Authorization": f"Bearer {settings.whatsapp_api_token}"},
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": ("respuesta.mp3", audio, mime_type)},
            timeout=30,
        )
        up.raise_for_status()
        resp = httpx.post(
            _graph_url("messages"),
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": normalize_phone(to), "type": "audio", "audio": {"id": up.json()["id"]}},
            timeout=15,
        )
        resp.raise_for_status()
        record["status"] = "sent_live"
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = str(exc)[:200]
    return record


def mark_read_and_typing(message_id: str) -> None:
    """Marca el mensaje como leído (✓✓ azul) y muestra 'escribiendo…' mientras el agente piensa."""
    if not settings.whatsapp_live or not message_id:
        return
    try:
        httpx.post(
            _graph_url("messages"),
            headers=_headers(),
            json={
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": message_id,
                "typing_indicator": {"type": "text"},
            },
            timeout=8.0,
        )
    except Exception:  # noqa: BLE001 — es solo cosmético, nunca debe tumbar el flujo
        pass


def verify_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Valida `X-Hub-Signature-256` con el App Secret: garantiza que el POST viene de Meta.

    Si no hay App Secret configurado se acepta (modo desarrollo) y se avisa al arrancar.
    """
    if not settings.whatsapp_app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(settings.whatsapp_app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.removeprefix("sha256="))
