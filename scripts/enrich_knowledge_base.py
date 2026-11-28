"""Amplía la base de conocimiento con páginas públicas de tqconfiable.com que faltaban.

El scraping del Módulo 1 dejó la sección "Marcas y Portafolio" vacía (la página devolvía
"no encontrada"), y el análisis t-SNE mostró que las preguntas por productos terminaban en
"no tengo el dato". Este script agrega secciones nuevas con el MISMO formato
(`=== SECCIÓN: … | FUENTE: … ===`) para que el RAG pueda citar la URL de origen.

Uso:  uv run python scripts/enrich_knowledge_base.py
Es idempotente: no duplica secciones cuya URL ya está en el archivo.
"""

import re
import sys
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

KB = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.txt"
BASE = "https://www.tqconfiable.com"
PAGES = {
    "Quién es TQ": "/asi-cambiamos-al-mundo/quienes-somos/quien-es-tq/",
    "Historia": "/asi-cambiamos-al-mundo/quienes-somos/historia/",
    "Misión": "/asi-cambiamos-al-mundo/quienes-somos/mision/",
    "Visión": "/asi-cambiamos-al-mundo/quienes-somos/vision/",
    "Credo": "/asi-cambiamos-al-mundo/quienes-somos/credo/",
    "Innovación": "/asi-cambiamos-al-mundo/innovacion/",
    "Planeta y Medio Ambiente": "/asi-cambiamos-al-mundo/mundo/planeta/",
    "Servicio al Cliente": "/contacto/servicio-al-cliente/",
    "Encuéntranos (Sedes)": "/contacto/encuentranos/",
    "Línea Ética": "/contacto/linea-etica/",
    "Noticia: Sal de Frutas Lua": "/noticias/sal-de-frutas-lua-m%C3%A1s-de-un-siglo-acompa%C3%B1ando-a-los-hogares-colombianos/",
    "Noticia: Content y cuidado del adulto": "/noticias/content-un-compromiso-con-el-cuidado-y-el-bienestar-del-adulto/",
    "Noticia: Innovación e investigación": "/noticias/grupo-tq-innovacion-investigacion-salud-bienestar/",
    "Noticia: Campaña cáncer de colon": "/noticias/campana-cancer-colon/",
    "Trabaja en TQ: Beneficios": "/trabaja/beneficios/",
}
NOISE = re.compile(r"cookies|política de privacidad|todos los derechos|síguenos|suscríbete", re.I)


def extract(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "form", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    lines, seen = [], set()
    for el in main.find_all(["h1", "h2", "h3", "p", "li"]):
        text = " ".join(el.get_text(" ", strip=True).split())
        if len(text) < 25 or text in seen or NOISE.search(text):
            continue
        seen.add(text)
        lines.append(text)
    return "\n".join(lines)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # consola de Windows
    current = KB.read_text(encoding="utf-8")
    added = 0
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0 (compatible; proyecto academico UAO)"}, timeout=20,
                      follow_redirects=True) as client:
        for title, path in PAGES.items():
            url = BASE + path
            if url in current:
                continue
            try:
                resp = client.get(url)
                resp.raise_for_status()
            except Exception as exc:  # noqa: BLE001
                print(f"  ✗ {title}: {type(exc).__name__}")
                continue
            body = extract(resp.text)
            if len(body) < 200 or "no encontrada" in body.lower():
                print(f"  ✗ {title}: sin contenido útil")
                continue
            current += f"\n\n=== SECCIÓN: {title} | FUENTE: {url} ===\n{body[:6000]}\n" + "=" * 50 + "\n"
            added += 1
            print(f"  ✓ {title}: {len(body)} caracteres")
    KB.write_text(current, encoding="utf-8")
    print(f"Secciones agregadas: {added}. Tamaño final: {len(current)} caracteres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
