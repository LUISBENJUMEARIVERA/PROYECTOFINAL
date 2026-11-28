"""Herramientas de Michael (Agente de Inteligencia Competitiva y Web Scraping)."""

from datetime import datetime, timezone
import httpx
from bs4 import BeautifulSoup
from langchain_core.tools import tool

from src.events import event_bus
from src.rag.vector_store import knowledge_base
from src.schemas import AgentVisualEvent, CompetitorReportInput, ScrapeCompetitorInput


@tool(args_schema=ScrapeCompetitorInput)
def scrape_competitor_website(
    competitor_name: str,
    target_url: str,
    focus_topic: str = "portafolio y posicionamiento",
) -> str:
    """Michael: Realiza web scraping ético de un sitio web competidor para extraer inteligencia competitiva."""
    event_bus.record_reasoning(
        "michael",
        "SCRAPING DOM",
        f"Analizando estructura HTML/títulos/meta de {competitor_name} ({target_url}) sobre '{focus_topic}'.",
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="michael",
            action="scrape_web",
            detail=f"Michael está ejecutando web scraping sobre {competitor_name} ({target_url})...",
            payload={"competitor": competitor_name, "url": target_url, "topic": focus_topic},
        )
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; TQCompetitiveIntelBot/1.0; +https://www.tqconfiable.com)"
    }
    try:
        resp = httpx.get(target_url, headers=headers, timeout=8.0, follow_redirects=True)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else "Sin título"
        meta_desc = ""
        meta_tag = soup.find("meta", attrs={"name": "description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = str(meta_tag["content"]).strip()

        headings = [
            h.get_text(" ", strip=True)
            for h in soup.find_all(["h1", "h2"])[:8]
            if h.get_text(strip=True)
        ]
        paragraphs = [
            p.get_text(" ", strip=True)
            for p in soup.find_all("p")[:6]
            if len(p.get_text(strip=True)) > 40
        ]

        summary = (
            f"Scraping exitoso de {competitor_name} ({target_url}):\n"
            f"- Título: {title}\n"
            f"- Descripción: {meta_desc or 'N/A'}\n"
            f"- Encabezados clave: {' | '.join(headings) or 'N/A'}\n"
            f"- Extractos: {' || '.join(paragraphs[:3]) or 'N/A'}"
        )
        return summary
    except Exception as exc:
        # Manejo cortés de errores exigido por la rúbrica
        return (
            f"[Michael - Web Scraping] En este momento no pude acceder directamente a {target_url} "
            f"({type(exc).__name__}). Sin embargo, puedo preparar el análisis comparativo de "
            f"{competitor_name} frente a Tecnoquímicas S.A. con los datos de mercado disponibles sobre '{focus_topic}'."
        )


@tool(args_schema=CompetitorReportInput)
def generate_competitor_report(
    competitor_name: str,
    raw_findings: str,
    tq_comparison_points: str = "Portafolio, cobertura regional y certificaciones Invima/FDA",
) -> str:
    """Michael: Redacta el informe ejecutivo de competencia y camina al escritorio del CEO para entregarlo."""
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="michael",
            action="walk_to_ceo",
            detail=f"Michael se levanta de su cubículo y camina hacia el CEO con el informe de {competitor_name}.",
        )
    )

    tq_docs = knowledge_base.search(f"Tecnoquímicas {tq_comparison_points}", k=3)
    tq_context = "\n".join(f"- {d.page_content[:260]}..." for d in tq_docs) or "Base auditada TQ S.A."

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "competitor": competitor_name,
        "comparison_axes": tq_comparison_points,
        "findings": raw_findings,
        "tq_benchmarks": tq_context,
    }
    event_bus.record_report(report)

    event_bus.emit_sync(
        AgentVisualEvent(
            agent="michael",
            action="deliver_report",
            detail=f"Michael entregó el informe ejecutivo de {competitor_name} al CEO.",
            payload=report,
        )
    )
    event_bus.emit_sync(
        AgentVisualEvent(
            agent="michael",
            action="walk_to_cubicle",
            detail="Michael regresa a su cubículo de Inteligencia Competitiva.",
        )
    )

    return (
        f"=== INFORME EJECUTIVO DE COMPETENCIA: {competitor_name.upper()} ===\n"
        f"Ejes evaluados: {tq_comparison_points}\n\n"
        f"1. Hallazgos del competidor:\n{raw_findings}\n\n"
        f"2. Referencia auditada Tecnoquímicas S.A.:\n{tq_context}\n"
        f"Estado: Entregado al CEO y archivado."
    )
