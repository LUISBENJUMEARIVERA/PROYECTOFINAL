"""Abre un túnel HTTPS público con cloudflared y muestra la URL del webhook de WhatsApp.

Uso:  uv run python scripts/tunnel.py 8000

Meta exige una URL HTTPS pública para el webhook. El "quick tunnel" de Cloudflare
la da gratis y sin cuenta, pero CAMBIA cada vez que se reinicia: hay que pegarla de
nuevo en developers.facebook.com → WhatsApp → Configuration → Webhook.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import settings  # noqa: E402

port = sys.argv[1] if len(sys.argv) > 1 else "8000"
exe = shutil.which("cloudflared") or r"C:\Program Files (x86)\cloudflared\cloudflared.exe"
if not Path(exe).exists() and not shutil.which("cloudflared"):
    print("No encontré cloudflared. Instálalo con:  winget install --id Cloudflare.cloudflared")
    sys.exit(1)

proc = subprocess.Popen(
    [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding="utf-8",
    errors="replace",
)
url = None
assert proc.stdout is not None
for line in proc.stdout:
    if url is None:
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
        if m:
            url = m.group(0)
            webhook = f"{url}/webhook/whatsapp"
            (settings.runtime_dir).mkdir(parents=True, exist_ok=True)
            (settings.runtime_dir / "public_url.txt").write_text(url, encoding="utf-8")
            try:
                subprocess.run("clip", input=webhook, text=True, check=False)
            except Exception:  # noqa: BLE001
                pass
            print("\n" + "=" * 70)
            print("  TÚNEL PÚBLICO LISTO")
            print(f"  Callback URL (ya copiada al portapapeles):\n    {webhook}")
            print(f"  Verify token:\n    {settings.whatsapp_verify_token}")
            print(f"  Consola pública:\n    {url}/consola")
            print("  Pégalos en Meta → WhatsApp → Configuration → Webhook → Edit,")
            print("  y suscribe el campo 'messages'.")
            print("=" * 70 + "\n", flush=True)
proc.wait()
