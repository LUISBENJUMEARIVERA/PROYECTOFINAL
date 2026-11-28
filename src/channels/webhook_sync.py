"""Vigía del webhook de WhatsApp.

El túnel gratuito de Cloudflare cambia de URL en cada reinicio. Si Meta se queda apuntando a una URL
vieja, los mensajes se pierden sin que nadie se entere. Este hilo compara cada 60 s la URL registrada
en Meta con la del túnel actual (`data/runtime/public_url.txt`) y, si no coinciden, la vuelve a
registrar con el token de app (APP_ID|APP_SECRET), reintentando hasta lograrlo.
"""

import threading
import time

import httpx

from src.config import settings
from src.observability import log_info, log_warn

GRAPH = "https://graph.facebook.com/v21.0"


def _current_tunnel() -> str:
    try:
        return (settings.runtime_dir / "public_url.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _registered_url() -> str:
    resp = httpx.get(
        f"{GRAPH}/{settings.whatsapp_phone_number_id}",
        params={"access_token": settings.whatsapp_api_token, "fields": "webhook_configuration"},
        timeout=15,
    ).json()
    return resp.get("webhook_configuration", {}).get("application", "")


def sync_once() -> bool:
    """Devuelve True si el webhook quedó (o ya estaba) apuntando al túnel actual."""
    tunnel = _current_tunnel()
    if not tunnel:
        return False
    target = f"{tunnel}/webhook/whatsapp"
    if _registered_url() == target:
        return True
    try:
        if httpx.get(f"{tunnel}/health", timeout=10).status_code != 200:
            return False  # el túnel aún no propaga: Meta fallaría la verificación
    except httpx.HTTPError:
        return False
    resp = httpx.post(
        f"{GRAPH}/{settings.whatsapp_app_id}/subscriptions",
        params={"access_token": f"{settings.whatsapp_app_id}|{settings.whatsapp_app_secret}"},
        data={"object": "whatsapp_business_account", "callback_url": target,
              "verify_token": settings.whatsapp_verify_token, "fields": "messages"},
        timeout=30,
    )
    if resp.status_code == 200:
        log_info(f"Webhook de WhatsApp re-registrado en Meta → {target}")
        return True
    log_warn(f"Meta no aceptó el webhook todavía ({resp.text[:120]}); reintento.")
    return False


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            ok = sync_once()
        except Exception as exc:  # noqa: BLE001 — la red falla; se reintenta
            ok = False
            log_warn(f"Vigía del webhook: {type(exc).__name__}")
        stop.wait(60 if ok else 10)


def start_watchdog() -> threading.Event | None:
    if not (settings.whatsapp_live and settings.whatsapp_app_id and settings.whatsapp_app_secret):
        return None
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="webhook-watchdog", daemon=True).start()
    return stop
