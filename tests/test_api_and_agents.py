"""Pruebas automatizadas: Function Calling, HITL, memoria, canales y manejo de errores.

Se usa un modelo de chat FALSO con respuestas guionadas (incluidas llamadas a herramientas),
así las pruebas son deterministas, gratis y no dependen de internet. Lo que se prueba es
nuestro código: el grafo de `create_agent`, los middlewares, las herramientas y los canales.
"""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from src.agents.approvals import approvals, parse_owner_decision
from src.agents.ceo_orchestrator import ceo_orchestrator
from src.api.main import app
from src.config import settings
from src.events import event_bus
from src.schemas import SendEmailInput, SendWhatsAppInput


class ScriptedModel(GenericFakeChatModel):
    """Modelo falso que acepta herramientas (create_agent llama bind_tools)."""

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001, ARG002
        return self


def tool_call(name: str, args: dict, call_id: str = "call_1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}])


def use_script(*messages: AIMessage) -> None:
    ceo_orchestrator._build_agent(model_override=ScriptedModel(messages=iter(messages)))


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _clean_approvals():
    for code in list(approvals.codes()):
        approvals.pop(code)
    yield


# ------------------------------------------------------------------ API básica
def test_health_reports_components(client):
    data = client.get("/health").json()
    assert data["rag_chunks"] > 0
    assert data["whatsapp"] == "SIMULACIÓN"
    assert "memory" in data


def test_frontends_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/consola").status_code == 200


# -------------------------------------------------------------- Function Calling
def test_llm_decides_rag_tool_and_answers_with_it(client):
    use_script(
        tool_call("query_corporate_knowledge", {"query": "plantas de producción"}),
        AIMessage(content="TQ tiene plantas en Colombia y El Salvador."),
    )
    res = client.post("/chat", json={"user_id": "u-rag", "message": "¿Dónde tienen plantas?", "channel": "api"})
    data = res.json()
    assert res.status_code == 200
    assert data["engine"] == "langchain_agent"
    assert [t["name"] for t in data["tool_calls"]] == ["query_corporate_knowledge"]
    assert data["tool_calls"][0]["status"] == "ok"
    assert "Fuente" in data["tool_calls"][0]["result_preview"]
    assert "El Salvador" in data["reply"]


def test_memory_is_kept_per_thread(client):
    use_script(AIMessage(content="Hola Andrea."), AIMessage(content="Te llamas Andrea."))
    client.post("/chat", json={"user_id": "u-mem", "message": "Soy Andrea", "channel": "api"})
    client.post("/chat", json={"user_id": "u-mem", "message": "¿Cómo me llamo?", "channel": "api"})
    state = ceo_orchestrator._agent.get_state({"configurable": {"thread_id": "api:u-mem"}})
    humans = [m.content for m in state.values["messages"] if m.type == "human"]
    assert humans == ["Soy Andrea", "¿Cómo me llamo?"]


def test_tool_error_is_reported_politely_not_raised(client):
    use_script(
        tool_call("scrape_competitor_website", {"competitor_name": "X", "target_url": "http://127.0.0.1:8000/admin"}),
        AIMessage(content="En este momento no pude acceder a ese sitio, pero puedo ayudarte con otra cosa."),
    )
    data = client.post("/chat", json={"user_id": "u-err", "message": "Investiga X", "channel": "api"}).json()
    assert data["tool_calls"][0]["status"] == "error"  # SSRF bloqueado: URL interna
    assert "no pude" in data["reply"]


# ----------------------------------------------------------- Human-in-the-Loop
EMAIL_ARGS = {"recipient_email": "compras@cliente.com", "subject": "Visita", "body": "Mañana pasa el representante."}


def test_hitl_pauses_external_email_until_owner_approves(client):
    use_script(tool_call("send_email_message", EMAIL_ARGS), AIMessage(content="Correo enviado."))
    sent_before = len(event_bus.snapshot_logs()["email_outbox"])

    data = client.post("/chat", json={"user_id": "u-hitl", "message": "Envía el correo", "channel": "api"}).json()
    assert data["hitl_required"] is True and data["hitl_code"]
    assert len(event_bus.snapshot_logs()["email_outbox"]) == sent_before  # no se envió nada aún

    res = client.post("/api/hitl/resolve", json={"code": data["hitl_code"], "decision": "approve"}).json()
    assert res["reply"] == "Correo enviado."
    assert len(event_bus.snapshot_logs()["email_outbox"]) == sent_before + 1
    assert len(approvals) == 0


def test_hitl_reject_never_executes_the_tool(client):
    use_script(tool_call("send_email_message", EMAIL_ARGS), AIMessage(content="El director no aprobó el envío."))
    sent_before = len(event_bus.snapshot_logs()["email_outbox"])
    data = client.post("/chat", json={"user_id": "u-rej", "message": "Envía el correo", "channel": "api"}).json()
    client.post("/api/hitl/resolve", json={"code": data["hitl_code"], "decision": "reject", "human_message": "tono"})
    assert len(event_bus.snapshot_logs()["email_outbox"]) == sent_before


def test_owner_approves_from_whatsapp_and_user_gets_answer(client):
    use_script(tool_call("send_email_message", EMAIL_ARGS), AIMessage(content="Listo, correo enviado."))
    first = client.post("/api/whatsapp/simulate", json={"from_phone": "+573001112233", "message": "Envía el correo"}).json()
    assert "código" in first["reply"]
    code = next(iter(approvals.codes()))

    owner = client.post("/api/whatsapp/simulate", json={"message": f"SI {code}", "is_owner_reply": True}).json()
    assert "Decisión registrada" in owner["reply"]
    outbox = event_bus.snapshot_logs()["whatsapp_outbox"]
    assert any(r["to"] == "+573001112233" and r["body"] == "Listo, correo enviado." for r in outbox)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SI K7Q2", ("approve", "K7Q2", "")),
        ("sí", ("approve", None, "")),
        ("no K7Q2 el tono es muy agresivo", ("reject", "K7Q2", "el tono es muy agresivo")),
        ("no esta bien", ("reject", None, "esta bien")),
        ("¿qué marcas tienen?", None),
    ],
)
def test_parse_owner_decision(text, expected):
    assert parse_owner_decision(text, {"K7Q2"}) == expected


# ------------------------------------------------------------- Esquemas Pydantic
def test_tool_schemas_reject_malformed_arguments():
    with pytest.raises(ValidationError):
        SendEmailInput(recipient_email="no-es-un-correo", subject="Hola", body="Cuerpo largo")
    with pytest.raises(ValidationError):
        SendWhatsAppInput(recipient_phone="llámame", message_body="hola")


# ------------------------------------------------------------------- Resiliencia
def test_degraded_mode_answers_from_rag_without_llm(client):
    ceo_orchestrator._agent = None
    data = client.post("/chat", json={"user_id": "u-deg", "message": "requisitos distribuidor", "channel": "api"}).json()
    assert data["engine"] == "degraded_fallback"
    assert "018000 523339" in data["reply"]


# ------------------------------------------------------------- Webhook WhatsApp
def _wa_payload(msg_id: str, text: str) -> dict:
    return {
        "entry": [{"changes": [{"value": {
            "contacts": [{"wa_id": "573001234567", "profile": {"name": "Profe"}}],
            "messages": [{"id": msg_id, "from": "573001234567", "type": "text", "text": {"body": text}}],
        }}]}]
    }


def test_whatsapp_webhook_verification(client):
    ok = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": settings.whatsapp_verify_token, "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    bad = client.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "1"})
    assert bad.status_code == 403


def test_whatsapp_webhook_replies_and_deduplicates(client):
    use_script(AIMessage(content="¡Hola profe!"))
    payload = _wa_payload("wamid.TEST1", "Hola")
    assert client.post("/webhook/whatsapp", json=payload).json()["queued"] == 1
    assert client.post("/webhook/whatsapp", json=payload).json()["queued"] == 0  # reintento de Meta ignorado
    outbox = event_bus.snapshot_logs()["whatsapp_outbox"]
    assert any(r["to"] == "+573001234567" and r["body"] == "¡Hola profe!" for r in outbox)


def test_whatsapp_webhook_rejects_bad_signature(client, monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_app_secret", "s3cr3t")
    body = json.dumps(_wa_payload("wamid.TEST2", "Hola")).encode()
    bad = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=deadbeef"})
    assert bad.status_code == 401
    good_sig = "sha256=" + hmac.new(b"s3cr3t", body, hashlib.sha256).hexdigest()
    use_script(AIMessage(content="ok"))
    good = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": good_sig})
    assert good.status_code == 200


def test_shutdown_blocked_through_tunnel(client):
    res = client.post("/api/system/shutdown", headers={"cf-connecting-ip": "1.2.3.4"})
    assert res.status_code == 403


# ------------------------------------------------------- Auto-extensión (seguridad)
def test_self_extend_inspection_blocks_dangerous_code():
    from src.agents.self_extend import inspect_code

    safe = (
        "from langchain_core.tools import tool\nfrom pydantic import BaseModel, Field\nimport httpx\n"
        "class AInput(BaseModel):\n    x: int = Field(..., description='n')\n"
        "@tool(args_schema=AInput)\ndef doble(x: int) -> str:\n    '''Duplica.'''\n    return str(x * 2)\n"
    )
    assert inspect_code(safe) == []
    for evil in (
        "import os\n@tool\ndef f(): os.system('dir')",
        "import subprocess\n@tool\ndef f(): pass",
        "@tool\ndef f(): return open('C:/secret.txt').read()",
        "@tool\ndef f(): return eval('1+1')",
        "@tool\ndef f(): return ().__class__.__bases__",
        "from pathlib import Path\n@tool\ndef f(): pass",
    ):
        assert inspect_code(evil), evil
