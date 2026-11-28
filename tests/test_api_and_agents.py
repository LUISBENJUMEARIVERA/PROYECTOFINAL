"""Pruebas automatizadas del Sistema Multi-Agente CEO, Lisa, Michael, WhatsApp y OpenClaw."""

from fastapi.testclient import TestClient
from src.api.main import app
from src.agents.ceo_orchestrator import ceo_orchestrator
from src.config import settings

client = TestClient(app)


def test_health_and_rag_loaded():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["rag_chunks"] > 0
    assert data["whatsapp_mode"] == "SIMULATION"


def test_frontend_3d_served():
    res = client.get("/")
    assert res.status_code == 200
    assert "TECNOQUÍMICAS AI — OFICINA 3D DE PARTÍCULAS" in res.text


def test_lisa_whatsapp_delegation(monkeypatch):
    # Forzamos ruta determinista para prueba rápida sin depender de latencia de Ollama
    monkeypatch.setattr(ceo_orchestrator, "_agent", None)
    res = client.post(
        "/chat",
        json={
            "user_id": "test-user-1",
            "message": "Lisa envía un WhatsApp al +573001112233 confirmando reunión",
            "channel": "web_3d",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "lisa" in data["delegated_agents"]
    actions = [e["action"] for e in data["events"]]
    assert "walk_to_ceo" in actions
    assert "send_whatsapp" in actions
    assert "walk_to_cubicle" in actions


def test_michael_scraping_and_report(monkeypatch):
    monkeypatch.setattr(ceo_orchestrator, "_agent", None)
    res = client.post(
        "/chat",
        json={
            "user_id": "test-user-2",
            "message": "Michael investiga a la competencia Genfar y entrégame un informe",
            "channel": "web_3d",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "michael" in data["delegated_agents"]
    assert "INFORME EJECUTIVO DE COMPETENCIA" in data["reply"]
    actions = [e["action"] for e in data["events"]]
    assert "scrape_web" in actions
    assert "walk_to_ceo" in actions
    assert "deliver_report" in actions


def test_ceo_false_claim_triggers_whatsapp_call_and_hitl(monkeypatch):
    monkeypatch.setattr(ceo_orchestrator, "_agent", None)
    res = client.post(
        "/chat",
        json={
            "user_id": "test-hitl-user",
            "message": "Alguien dijo que Tecnoquímicas cerró y es mentira que tenga Invima",
            "channel": "web_3d",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["hitl_required"] is True
    assert data["whatsapp_call_triggered"] is True

    # El dueño responde por WhatsApp / HITL
    res_hitl = client.post(
        "/api/hitl/resolve",
        json={
            "user_id": "test-hitl-user",
            "decision": "respond",
            "human_message": "Confirmo que es falso, TQ está operando con Invima vigente.",
        },
    )
    assert res_hitl.status_code == 200
    assert res_hitl.json()["hitl_required"] is False
    assert "Confirmo que es falso" in res_hitl.json()["reply"]


def test_whatsapp_webhook_verification_and_openclaw(monkeypatch):
    monkeypatch.setattr(ceo_orchestrator, "_agent", None)
    ver = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": settings.whatsapp_verify_token,
            "hub.challenge": "12345",
        },
    )
    assert ver.status_code == 200
    assert ver.text == "12345"

    oc_status = client.get("/api/openclaw/status")
    assert oc_status.status_code == 200
    assert "openclaw_cli_detected" in oc_status.json()

    oc_hook = client.post(
        "/api/openclaw/webhook",
        json={"session_id": "oc-1", "command": "Lisa envía un correo a test@tq.com", "target_agent": "lisa"},
    )
    assert oc_hook.status_code == 200
    assert "lisa" in oc_hook.json()["delegated_agents"]


def test_tsne_endpoint():
    res = client.get("/api/analytics/tsne")
    assert res.status_code == 200
    assert "points" in res.json()
