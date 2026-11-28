"""Auto-extensión: el agente aprende herramientas nuevas en caliente.

Flujo completo
  1. Un usuario pide algo que ninguna herramienta cubre → el LLM llama `request_new_capability`.
  2. El dueño recibe la solicitud en Telegram y responde `CREAR <ID>` (nadie más puede activarla).
  3. Un modelo constructor (Gemini, o Claude Code si está instalado) escribe una herramienta LangChain
     nueva en `src/tools/generated/<nombre>.py` siguiendo un contrato estricto.
  4. **Inspección de seguridad** (AST): solo se permiten imports de una lista blanca; se prohíben
     `open`, `eval`, `exec`, `__import__`, acceso a atributos dunder, `os`, `subprocess`, `socket`, etc.
  5. Se importa, se verifica que sea un `BaseTool` con `args_schema` y nombre único.
  6. Se reconstruye el agente con la herramienta nueva **sin reiniciar el servidor** y se vuelve a
     ejecutar la petición original del usuario, que recibe la respuesta por su canal.

Riesgo aceptado explícitamente por el dueño del proyecto: el código generado corre dentro del servidor.
Las dos cerraduras (aprobación del dueño + inspección AST) reducen, no eliminan, ese riesgo.
"""

import ast
import importlib.util
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from langchain_core.tools import BaseTool

from src.config import ROOT_DIR, settings
from src.observability import log_info, log_warn

GENERATED_DIR = ROOT_DIR / "src" / "tools" / "generated"
REQUESTS_PATH = settings.runtime_dir / "capability_requests.jsonl"

ALLOWED_IMPORTS = {
    "langchain_core.tools", "pydantic", "typing", "datetime", "math", "statistics", "json", "re",
    "random", "decimal", "fractions", "itertools", "collections", "string", "textwrap", "zoneinfo",
    "calendar", "uuid", "httpx", "urllib.parse", "src.rag.vector_store",
}
FORBIDDEN_NAMES = {
    "open", "eval", "exec", "compile", "__import__", "globals", "locals", "vars", "getattr", "setattr",
    "delattr", "input", "breakpoint", "memoryview", "exit", "quit",
}

CONTRACT = '''Escribe UN archivo Python con UNA herramienta LangChain nueva para un agente corporativo de
Tecnoquímicas S.A. (farmacéutica colombiana). Requisitos OBLIGATORIOS:
- `from langchain_core.tools import tool` y `from pydantic import BaseModel, Field`.
- Una clase `<Nombre>Input(BaseModel)` con Fields descritos en español (tipos simples).
- Una función decorada con `@tool(args_schema=<Nombre>Input)`, nombre en snake_case, docstring en español
  que explique CUÁNDO usarla. Debe devolver `str`.
- Envuelve la lógica en try/except y ante fallos devuelve "ERROR_HERRAMIENTA: <motivo>" (nunca lances excepciones).
- Solo puedes importar: {allowed}.
- PROHIBIDO: archivos, sistema operativo, procesos, sockets, eval/exec, getattr, atributos con doble guion bajo.
- Si necesitas datos de TQ, usa `from src.rag.vector_store import knowledge_base` y `knowledge_base.search(texto, k=3)`.
- Si la tarea requiere un servicio externo que no tienes (calendario, pagos, ERP), simula de forma HONESTA:
  calcula/organiza lo posible y deja claro en el texto devuelto qué parte es simulada.
- No uses APIs que requieran llaves. Puedes usar APIs públicas sin llave con httpx (timeout=10).
Responde SOLO con el código, sin explicaciones ni ``` .

Capacidad pedida: {capability}
Lo que necesitaba el usuario: {need}'''

_lock = threading.Lock()


# ------------------------------------------------------------------ solicitudes
def _load_requests() -> list[dict[str, Any]]:
    if not REQUESTS_PATH.exists():
        return []
    return [json.loads(line) for line in REQUESTS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def get_request(req_id: str) -> dict[str, Any] | None:
    return next((r for r in _load_requests() if r["id"] == req_id.upper()), None)


def _update_request(req_id: str, **changes: Any) -> None:
    rows = _load_requests()
    for r in rows:
        if r["id"] == req_id:
            r.update(changes)
    REQUESTS_PATH.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# ------------------------------------------------------------------ inspección
def inspect_code(code: str) -> list[str]:
    """Devuelve la lista de violaciones de seguridad (vacía = aprobado)."""
    problems: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"sintaxis inválida: {exc}"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append(f"import no permitido: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "") not in ALLOWED_IMPORTS:
                problems.append(f"import no permitido: {node.module}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            problems.append(f"uso prohibido: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            problems.append(f"atributo dunder prohibido: {node.attr}")
    if "@tool" not in code:
        problems.append("no define ninguna función con @tool")
    return problems


def _load_module_tools(path: Path) -> list[BaseTool]:
    spec = importlib.util.spec_from_file_location(f"src.tools.generated.{path.stem}", path)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return [v for v in vars(module).values() if isinstance(v, BaseTool) and v.args_schema is not None]


def load_generated_tools(existing_names: set[str]) -> list[BaseTool]:
    """Carga al arrancar las herramientas generadas en sesiones anteriores (re-inspeccionadas)."""
    tools: list[BaseTool] = []
    for path in sorted(GENERATED_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue
        problems = inspect_code(path.read_text(encoding="utf-8"))
        if problems:
            log_warn(f"Herramienta generada {path.name} rechazada: {problems[:3]}")
            continue
        try:
            for t in _load_module_tools(path):
                if t.name not in existing_names:
                    tools.append(t)
                    existing_names.add(t.name)
        except Exception as exc:  # noqa: BLE001
            log_warn(f"No se pudo cargar {path.name}: {exc}")
    if tools:
        log_info(f"Herramientas aprendidas cargadas: {[t.name for t in tools]}")
    return tools


# ------------------------------------------------------------------ construcción
def _strip_fences(text: str) -> str:
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip() + "\n"


def _write_with_builder(prompt: str) -> tuple[str, str]:
    """Devuelve (código, nombre_del_constructor). Claude Code si está instalado; si no, Gemini."""
    claude = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    if Path(claude).exists():
        try:
            # Claude Code en modo no interactivo: puede LEER el repo para imitar el estilo de las herramientas
            # existentes, pero no puede editar archivos ni ejecutar comandos (eso lo hace este módulo tras inspeccionar).
            proc = subprocess.run(  # noqa: S603
                [claude, "-p", "--output-format", "text",
                 "--allowedTools", "Read,Glob,Grep",
                 "--disallowedTools", "Bash,Edit,Write,NotebookEdit,WebFetch,WebSearch,Task"],
                input=prompt + "\n\nPuedes leer src/tools/ para imitar el estilo. Devuelve SOLO el código final.",
                capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=str(ROOT_DIR),
            )
            if proc.returncode == 0 and "@tool" in proc.stdout:
                return _strip_fences(proc.stdout), "Claude Code"
            log_warn(f"Claude Code no disponible ({(proc.stdout or proc.stderr).strip()[:80]}); uso Gemini.")
        except Exception as exc:  # noqa: BLE001
            log_warn(f"Claude Code falló ({type(exc).__name__}); uso Gemini.")
    from langchain.chat_models import init_chat_model

    llm = init_chat_model(settings.builder_model, google_api_key=settings.google_key, temperature=0.1, timeout=120)
    msg = llm.invoke(prompt)
    text = msg.text if isinstance(getattr(msg, "text", None), str) else str(msg.content)
    return _strip_fences(text), settings.builder_model.split(":", 1)[-1]


def build_capability(req_id: str, existing_names: set[str]) -> tuple[bool, str, list[BaseTool]]:
    """Genera, inspecciona y carga la herramienta. Devuelve (ok, mensaje, herramientas_nuevas)."""
    req = get_request(req_id)
    if not req:
        return False, f"No existe la solicitud {req_id}.", []
    with _lock:
        prompt = CONTRACT.format(allowed=", ".join(sorted(ALLOWED_IMPORTS)), capability=req["capability"], need=req["user_need"])
        last_problems: list[str] = []
        for attempt in range(2):  # un reintento con la lista de problemas
            full_prompt = prompt if not last_problems else prompt + f"\n\nTu intento anterior fue RECHAZADO por: {last_problems}. Corrígelo."
            try:
                code, builder = _write_with_builder(full_prompt)
            except Exception as exc:  # noqa: BLE001
                return False, f"El constructor falló: {type(exc).__name__}: {exc}", []
            last_problems = inspect_code(code)
            if last_problems:
                log_warn(f"Inspección rechazó el intento {attempt + 1}: {last_problems[:3]}")
                continue
            GENERATED_DIR.mkdir(parents=True, exist_ok=True)
            path = GENERATED_DIR / f"cap_{req_id.lower()}.py"
            path.write_text(f'"""Herramienta generada por {builder} para la solicitud {req_id}."""\n' + code, encoding="utf-8")
            try:
                tools = [t for t in _load_module_tools(path) if t.name not in existing_names]
            except Exception as exc:  # noqa: BLE001
                path.unlink(missing_ok=True)
                last_problems = [f"no importa: {type(exc).__name__}: {exc}"]
                continue
            if not tools:
                path.unlink(missing_ok=True)
                last_problems = ["no expone ninguna herramienta nueva con args_schema"]
                continue
            _update_request(req_id, status="construida", tools=[t.name for t in tools], builder=builder)
            return True, f"{builder} construyó {[t.name for t in tools]} ({len(code.splitlines())} líneas)", tools
        _update_request(req_id, status="rechazada", problems=last_problems)
        return False, f"La inspección de seguridad rechazó el código: {last_problems[:3]}", []
