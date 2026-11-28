"""Herramientas de Michael (Inteligencia Competitiva): web scraping e informe comparativo."""

import ipaddress
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from langchain_core.tools import tool

from src.events import event_bus
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, CompetitorReportInput, ScrapeCompetitorInput

# Sitios oficiales conocidos, para que el LLM no invente URLs.
KNOWN_COMPETITORS = {
    "genfar": "https://www.genfar.com",
    "lafrancol": "https://www.lafrancol.com",
    "procaps": "https://www.procapslaboratorios.com",
    "tecnoquimicas": "https://www.tqconfiable.com",
}


def _is_public_url(url: str) -> bool:
    """Evita SSRF: Michael solo puede visitar sitios públicos de internet, nunca la red interna."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        for info in socket.getaddrinfo(parsed.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except socket.gaierror:
        return False
    return True


@tool(args_schema=ScrapeCompetitorInput)
def scrape_competitor_website(competitor_name: str, target_url: str, focus_topic: str = "portafolio") -> str:
    """Michael: visita el sitio web público de un competidor y extrae título, descripción, encabezados y
    párrafos. Sitios oficiales: Genfar https://www.genfar.com · Lafrancol https://www.lafrancol.com ·
    Procaps https://www.procapslaboratorios.com. Después usa generate_competitor_report."""
    event_bus.record_reasoning("michael", "SCRAPING DOM", f"{competitor_name} ({target_url}) — '{focus_topic}'.")
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="michael",
            action="scrape_web",
            detail=f"Michael hace web scraping de {competitor_name} ({target_url})…",
            payload={"competitor": competitor_name, "url": target_url, "topic": focus_topic},
        )
    )
    if not _is_public_url(target_url):
        return f"ERROR_HERRAMIENTA: la URL {target_url} no es un sitio público válido. No se visitó."
    try:
        resp = httpx.get(
            target_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; TQCompetitiveIntelBot/1.0; proyecto académico)"},
            timeout=10.0,
            follow_redirects=True,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else "Sin título"
        meta = soup.find("meta", attrs={"name": "description"})
        meta_desc = str(meta["content"]).strip() if meta and meta.get("content") else "N/A"
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])[:12] if h.get_text(strip=True)]
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p") if len(p.get_text(strip=True)) > 50][:5]
        return (
            f"SCRAPING_OK {competitor_name} ({resp.url}):\n"
            f"- Título: {title}\n- Descripción: {meta_desc}\n"
            f"- Encabezados: {' | '.join(headings) or 'N/A'}\n"
            f"- Extractos: {' || '.join(p[:300] for p in paragraphs) or 'N/A'}"
        )
    except Exception as exc:  # noqa: BLE001
        return (
            f"ERROR_HERRAMIENTA: no pude acceder a {target_url} ({type(exc).__name__}). "
            "Dile al usuario con cortesía que el sitio no respondió y ofrece intentarlo más tarde. "
            "NO inventes datos del competidor."
        )


@tool(args_schema=CompetitorReportInput)
def generate_competitor_report(
    competitor_name: str,
    raw_findings: str,
    tq_comparison_points: str = "Portafolio, cobertura regional y certificaciones",
) -> str:
    """Michael: arma el informe comparativo competidor vs. Tecnoquímicas con los hallazgos del scraping
    y la base auditada de TQ, lo archiva y lo entrega caminando al escritorio del CEO."""
    event_bus.emit_sync(
        AgentVisualEvent(agent="michael", action="walk_to_ceo", detail=f"Michael lleva el informe de {competitor_name}.")
    )
    tq_docs = knowledge_base.search(f"Tecnoquímicas {tq_comparison_points}", k=3)
    tq_context = "\n".join(f"- {d.page_content[:280]}" for d in tq_docs) or "- (sin fragmentos auditados)"
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "competitor": competitor_name,
        "comparison_axes": tq_comparison_points,
        "findings": raw_findings,
        "tq_benchmarks": tq_context,
    }
    event_bus.record_report(report)
    event_bus.emit_sync(
        AgentVisualEvent(agent="michael", action="deliver_report", detail=f"Informe de {competitor_name} entregado.", payload=report)
    )
    event_bus.emit_sync(AgentVisualEvent(agent="michael", action="walk_to_cubicle", detail="Michael regresa a su cubículo."))
    return (
        f"INFORME_ARCHIVADO: {competitor_name.upper()} vs TECNOQUÍMICAS\n"
        f"Ejes: {tq_comparison_points}\n\nHallazgos del competidor:\n{raw_findings}\n\n"
        f"Referencia auditada de TQ:\n{tq_context}\n\n"
        "Resume esto para el usuario en máximo 6 viñetas, sin inventar cifras."
    )
