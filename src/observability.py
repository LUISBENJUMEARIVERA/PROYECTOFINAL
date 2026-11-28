"""Logs legibles en la terminal para explicar el sistema "tras bambalinas".

Durante la sustentación la terminal muestra, en colores, cada paso de un mensaje:

    [WA  ←] +57300…  "¿Qué plantas tiene TQ?"
    [LLM  ] gemini-2.5-flash decidió: query_corporate_knowledge(query="plantas")
    [TOOL ✓] query_corporate_knowledge  → 4 fragmentos (312 ms)
    [WA  →] +57300…  "TQ tiene plantas en Cali, Jamundí…"   2.1 s

Cada paso también se envía a la consola web `/consola` por WebSocket.
"""

import logging
import os
import sys

from src.events import event_bus

_COLORS = {
    "in": "\033[96m",  # cian: mensaje entrante
    "out": "\033[92m",  # verde: respuesta saliente
    "llm": "\033[95m",  # magenta: decisión del modelo
    "tool": "\033[93m",  # amarillo: ejecución de herramienta
    "hitl": "\033[91m",  # rojo: pausa humana
    "warn": "\033[33m",
    "dim": "\033[90m",
}
_RESET = "\033[0m"

if os.name == "nt":  # habilita colores ANSI y tildes en la consola de Windows
    os.system("")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass

logger = logging.getLogger("tq")
if not logger.handlers:
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
    logger.addHandler(_h)
    try:  # también a archivo (sin colores) para diagnosticar cuando el servidor corre en otra ventana
        import re as _re
        from src.config import settings as _settings

        _settings.runtime_dir.mkdir(parents=True, exist_ok=True)
        _fh = logging.FileHandler(_settings.runtime_dir / "server.log", encoding="utf-8")

        class _NoColor(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                return _re.sub(r"\x1b\[[0-9;]*m", "", super().format(record))

        _fh.setFormatter(_NoColor("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(_fh)
    except Exception:  # noqa: BLE001
        pass
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _short(text: object, n: int = 110) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def mask_id(user_id: str) -> str:
    """Oculta parte del número en pantalla (la demo se proyecta en público)."""
    digits = "".join(c for c in user_id if c.isdigit())
    if len(digits) >= 8:
        return f"…{digits[-4:]}"
    return user_id


def _log(color: str, tag: str, msg: str) -> None:
    logger.info(f"{_COLORS[color]}[{tag:<6}]{_RESET} {msg}")


def log_inbound(channel: str, user_id: str, text: str) -> None:
    _log("in", f"{channel[:3].upper()} ←", f"{mask_id(user_id)}  \"{_short(text)}\"")
    event_bus.trace("inbound", channel=channel, user=mask_id(user_id), text=text)


def log_outbound(channel: str, user_id: str, text: str, latency_ms: int) -> None:
    _log(
        "out",
        f"{channel[:3].upper()} →",
        f"{mask_id(user_id)}  \"{_short(text)}\"  {_COLORS['dim']}{latency_ms} ms{_RESET}",
    )
    event_bus.trace("outbound", channel=channel, user=mask_id(user_id), text=text, latency_ms=latency_ms)


def log_llm_decision(model: str, tool_name: str, args: dict) -> None:
    arg_txt = ", ".join(f"{k}={_short(v, 40)!r}" for k, v in args.items())
    _log("llm", "LLM", f"{model} decidió: {tool_name}({arg_txt})")
    event_bus.trace("tool_call", model=model, tool=tool_name, args=args)


def log_llm_answer(model: str, latency_ms: int) -> None:
    _log("llm", "LLM", f"{model} redactó la respuesta final {_COLORS['dim']}({latency_ms} ms){_RESET}")


def log_tool_result(tool_name: str, result: str, ok: bool = True) -> None:
    mark = "✓" if ok else "✗"
    _log("tool", f"TOOL {mark}", f"{tool_name} → {_short(result, 90)}")
    event_bus.trace("tool_result", tool=tool_name, ok=ok, result=_short(result, 400))


def log_hitl(msg: str, **data: object) -> None:
    _log("hitl", "HITL ⏸", msg)
    event_bus.trace("hitl", message=msg, **data)


def log_warn(msg: str) -> None:
    _log("warn", "WARN", msg)
    event_bus.trace("warning", message=msg)


def log_info(msg: str) -> None:
    _log("dim", "INFO", msg)
