"""Aprobaciones Human-in-the-Loop pendientes.

Flujo:
  1. Un usuario (p. ej. el profesor por WhatsApp) pide: "envíale un correo a compras@x.com…".
  2. El LLM decide llamar `send_email_message`. `HumanInTheLoopMiddleware` PAUSA el grafo
     antes de ejecutar la herramienta (interrupt de LangGraph, guardado en PostgresSaver).
  3. Aquí se registra la pausa con un código corto (ej. `K7Q2`) y se avisa al dueño.
  4. El dueño responde "SI K7Q2" o "NO K7Q2 motivo" desde su WhatsApp/Telegram o la consola.
  5. El orquestador reanuda el grafo con `Command(resume=...)` y le entrega la respuesta
     final al usuario original por su canal.
"""

import re
import secrets
import string
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any

_ALPHABET = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"

_APPROVE_WORDS = r"si|sí|ok|okay|dale|apruebo|aprobar|aprobado|aprueba|autorizo|autorizado|procede|approve|yes|✅|👍"
_REJECT_WORDS = r"no|rechazo|rechazar|rechazado|niego|denegado|cancela|cancelar|reject|❌|👎"
_DECISION_RE = re.compile(
    rf"^\s*(?P<word>{_APPROVE_WORDS}|{_REJECT_WORDS})\b[\s,.:!-]*(?P<code>[A-Z2-9]{{4}})?\b[\s,.:-]*(?P<comment>.*)$",
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class PendingApproval:
    code: str
    thread_id: str
    channel: str
    user_id: str
    actions: list[dict[str, Any]]  # [{"name": tool, "args": {...}}] en el orden del interrupt
    requested_by: str = ""
    created_at: float = field(default_factory=time.time)

    def summary(self) -> str:
        lines = []
        for a in self.actions:
            args = a.get("args", {})
            if a["name"] == "send_email_message":
                lines.append(
                    f"📧 Correo a {args.get('recipient_email')}\n   Asunto: {args.get('subject')}\n"
                    f"   Texto: {str(args.get('body', ''))[:300]}"
                )
            elif a["name"] == "send_whatsapp_message":
                lines.append(f"💬 WhatsApp a {args.get('recipient_phone')}\n   Texto: {str(args.get('message_body', ''))[:300]}")
            elif a["name"] == "publish_instagram_post":
                lines.append(
                    f"📸 Post PÚBLICO en Instagram\n   Titular: {args.get('headline')}\n"
                    f"   Texto: {str(args.get('caption', ''))[:400]}"
                )
            else:
                lines.append(f"⚙️ {a['name']}({args})")
        return "\n".join(lines)


class ApprovalStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, PendingApproval] = {}

    def create(self, **kwargs: Any) -> PendingApproval:
        with self._lock:
            code = "".join(secrets.choice(_ALPHABET) for _ in range(4))
            while code in self._items:
                code = "".join(secrets.choice(_ALPHABET) for _ in range(4))
            item = PendingApproval(code=code, **kwargs)
            self._items[code] = item
            return item

    def pop(self, code: str) -> PendingApproval | None:
        with self._lock:
            return self._items.pop(code.upper(), None)

    def pop_for_thread(self, thread_id: str) -> PendingApproval | None:
        with self._lock:
            for code, item in list(self._items.items()):
                if item.thread_id == thread_id:
                    return self._items.pop(code)
        return None

    def has_pending_for_thread(self, thread_id: str) -> bool:
        with self._lock:
            return any(i.thread_id == thread_id for i in self._items.values())

    def only_code(self) -> str | None:
        """Si hay exactamente una aprobación pendiente, el dueño puede responder solo 'sí'."""
        with self._lock:
            return next(iter(self._items)) if len(self._items) == 1 else None

    def codes(self) -> set[str]:
        with self._lock:
            return set(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def as_dict(self) -> dict[str, Any]:
        with self._lock:
            return {c: asdict(i) for c, i in self._items.items()}


def parse_owner_decision(text: str, known_codes: set[str] | None = None) -> tuple[str, str | None, str] | None:
    """'SI K7Q2' → ('approve', 'K7Q2', '') · 'no, muy agresivo' → ('reject', None, 'muy agresivo').

    Una palabra de 4 letras que no sea un código pendiente (ej. 'no esta bien') se trata
    como parte del comentario, no como código.
    """
    m = _DECISION_RE.match(text.strip())
    if not m:
        return None
    word = m["word"].lower()
    decision = "approve" if re.fullmatch(_APPROVE_WORDS, word, re.IGNORECASE) else "reject"
    code = m["code"].upper() if m["code"] else None
    comment = (m["comment"] or "").strip()
    if code and known_codes is not None and code not in known_codes:
        comment = f"{m['code']} {comment}".strip()
        code = None
    return decision, code, comment


approvals = ApprovalStore()
