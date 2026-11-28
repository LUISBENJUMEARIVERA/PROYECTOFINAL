"""Bot de Telegram por *long polling* (canal de respaldo).

Ventaja para la demo: no necesita URL pública ni túnel. El servidor le pregunta a
Telegram por mensajes nuevos cada pocos segundos, así funciona incluso detrás del
wifi de la universidad. Usa el mismo agente y la misma memoria que WhatsApp.
"""

import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

from src.config import settings
from src.observability import log_info, log_warn

TELEGRAM_MAX_CHARS = 4096
_API = "https://api.telegram.org/bot{token}/{method}"

# handler(chat_id, text, user_display_name) — lo registra src/channels/router.py
MessageHandler = Callable[[str, str, str], None]


def _call(method: str, http_timeout: float = 15.0, **payload: Any) -> dict[str, Any]:
    resp = httpx.post(
        _API.format(token=settings.telegram_bot_token, method=method), json=payload, timeout=http_timeout
    )
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", f"HTTP {resp.status_code}"))
    return data


def send_message(chat_id: str, text: str) -> dict[str, Any]:
    """Envía texto con formato *negrita* de Markdown; si Telegram lo rechaza, reenvía plano."""
    record: dict[str, Any] = {"to": f"tg:{chat_id}", "body": text, "status": "sent_live"}
    if not settings.telegram_live:
        record["status"] = "sent_simulated"
        return record
    chunks = [text[i : i + TELEGRAM_MAX_CHARS] for i in range(0, len(text), TELEGRAM_MAX_CHARS)] or [""]
    try:
        for chunk in chunks:
            try:
                _call("sendMessage", chat_id=chat_id, text=chunk, parse_mode="Markdown")
            except RuntimeError:
                _call("sendMessage", chat_id=chat_id, text=chunk)
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = str(exc)
    return record


def send_photo(chat_id: str, image: bytes, caption: str = "") -> dict[str, Any]:
    if not settings.telegram_live:
        return {"status": "sent_simulated"}
    try:
        resp = httpx.post(
            _API.format(token=settings.telegram_bot_token, method="sendPhoto"),
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"photo": ("oficina.jpg", image, "image/jpeg")},
            timeout=30,
        )
        return {"status": "sent_live" if resp.json().get("ok") else "error", "error": resp.text[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "error": str(exc)}


def send_video(chat_id: str, video: bytes, caption: str = "") -> dict[str, Any]:
    if not settings.telegram_live:
        return {"status": "sent_simulated"}
    try:
        resp = httpx.post(
            _API.format(token=settings.telegram_bot_token, method="sendVideo"),
            data={"chat_id": chat_id, "caption": caption[:1000], "supports_streaming": "true"},
            files={"video": ("reel.mp4", video, "video/mp4")},
            timeout=120,
        )
        return {"status": "sent_live" if resp.json().get("ok") else "error", "error": resp.text[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "error": str(exc)}


def send_typing(chat_id: str) -> None:
    if not settings.telegram_live:
        return
    try:
        _call("sendChatAction", http_timeout=5.0, chat_id=chat_id, action="typing")
    except Exception:  # noqa: BLE001
        pass


class TelegramPoller:
    """Hilo de fondo que recibe mensajes con `getUpdates` y los entrega al handler."""

    def __init__(self, handler: MessageHandler) -> None:
        self.handler = handler
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._offset = 0
        self.bot_username = ""

    def start(self) -> None:
        if not settings.telegram_live:
            return
        self._thread = threading.Thread(target=self._run, name="telegram-poller", daemon=True)
        self._thread.start()

    def _connect(self) -> None:
        """Identifica el bot y borra cualquier webhook previo (si existe, getUpdates no funciona)."""
        me = _call("getMe")["result"]
        self.bot_username = me.get("username", "")
        _call("deleteWebhook", drop_pending_updates=False)
        log_info(f"Telegram activo por long polling: https://t.me/{self.bot_username}")

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        backoff, failures = 1.0, 0
        while not self._stop.is_set():
            try:
                if not self.bot_username:  # si la red falló al arrancar, se reintenta aquí
                    self._connect()
                # Long polling: Telegram retiene la petición hasta 25 s si no hay mensajes.
                data = _call(
                    "getUpdates",
                    http_timeout=35.0,
                    offset=self._offset,
                    timeout=25,
                    allowed_updates=["message"],
                )
                backoff, failures = 1.0, 0
                for update in data.get("result", []):
                    self._offset = update["update_id"] + 1
                    msg = update.get("message") or {}
                    chat_id = str(msg.get("chat", {}).get("id", ""))
                    if not chat_id:
                        continue
                    text = msg.get("text") or msg.get("caption") or ""
                    name = msg.get("from", {}).get("first_name", "")
                    # Cada mensaje en su propio hilo: un usuario lento no bloquea a otro.
                    threading.Thread(
                        target=self._safe_handle, args=(chat_id, text, name), daemon=True
                    ).start()
            except httpx.ReadTimeout:
                continue  # normal en long polling con redes lentas: se reintenta sin ruido en la terminal
            except Exception as exc:  # noqa: BLE001
                failures += 1
                if failures >= 3:  # un corte aislado de red se recupera solo; solo se avisa si persiste
                    log_warn(f"Telegram polling: {type(exc).__name__}: {exc}; reintento en {backoff:.0f}s")
                time.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

    def _safe_handle(self, chat_id: str, text: str, name: str) -> None:
        try:
            self.handler(chat_id, text, name)
        except Exception as exc:  # noqa: BLE001
            log_warn(f"Error procesando mensaje de Telegram: {exc}")
            send_message(chat_id, "Tuve un problema procesando tu mensaje. ¿Me lo repites, por favor?")
