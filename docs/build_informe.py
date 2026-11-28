"""Regenera docs/informe_tecnico.html y .pdf desde informe_tecnico.md.

Uso (desde la raíz del repo):
  uv run --with markdown python docs/build_informe.py .
  "C:/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --no-pdf-header-footer --print-to-pdf=docs/informe_tecnico.pdf docs/informe_tecnico.html
"""
import re, sys, pathlib, markdown
root = pathlib.Path(sys.argv[1])
md = (root/"docs/informe_tecnico.md").read_text(encoding="utf-8")
svg = (root/"docs/arquitectura.svg").read_text(encoding="utf-8")
# quitar título y subtítulo (van en la portada)
body_md = md.split("---", 1)[1]
body_md = body_md.replace("![Arquitectura end-to-end](arquitectura.svg)", "<div class='fig'>"+svg+"<p class='cap'>Figura 1. Diagrama de arquitectura end-to-end.</p></div>")
html_body = markdown.markdown(body_md, extensions=["tables", "toc", "fenced_code"])
heads = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', html_body)
toc = "".join(f"<li><a href='#{i}'>{t}</a></li>" for i, t in heads)
css = """
@page{size:A4;margin:22mm 18mm 20mm 18mm}
body{font-family:'Segoe UI',Georgia,serif;font-size:10.6pt;line-height:1.5;color:#1e293b}
h2{font-size:15pt;color:#1e3a8a;border-bottom:2px solid #1e3a8a;padding-bottom:3px;margin-top:26px;page-break-after:avoid}
h3{font-size:12pt;color:#334155;margin-top:16px;page-break-after:avoid}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:9.2pt;page-break-inside:avoid}
th{background:#e2e8f0;text-align:left}th,td{border:1px solid #cbd5e1;padding:5px 7px;vertical-align:top}
code{font-family:Consolas,monospace;font-size:8.9pt;background:#f1f5f9;padding:0 3px;border-radius:3px}
.cover{height:245mm;display:flex;flex-direction:column;justify-content:center;page-break-after:always}
.cover h1{font-size:26pt;color:#1e3a8a;margin:0 0 10px}.cover .sub{font-size:13pt;color:#475569}
.cover .meta{margin-top:50px;font-size:11pt;line-height:1.9}
.toc{page-break-after:always}.toc li{margin:6px 0;font-size:11.5pt}.toc a{color:#1e293b;text-decoration:none}
.fig{text-align:center;page-break-inside:avoid} h2[id^='4-']{page-break-before:always}.fig svg{width:100%;height:auto;max-height:225mm}
.cap{font-size:9pt;color:#64748b;font-style:italic}
img{max-width:100%;height:auto;display:block;margin:10px auto;page-break-inside:avoid}
"""
html = f"""<!doctype html><html lang='es'><head><meta charset='utf-8'><title>Informe técnico — CEO Virtual TQ</title><style>{css}</style></head><body>
<section class='cover'><div class='sub'>Maestría · Módulo 3 — Productización, Despliegue Avanzado y Sistemas Agénticos</div>
<h1>CEO Virtual Multi-Agente de Tecnoquímicas S.A.</h1>
<div class='sub'>Informe técnico final unificado</div>
<div class='meta'><b>Ruta:</b> A — LangChain, API REST (FastAPI) y WhatsApp<br><b>Integración:</b> Vía 2 — servidor de integración propio (+ Telegram de respaldo)<br><b>Componente transversal:</b> análisis t-SNE de conversaciones<br><b>Modelo:</b> Gemini 3.5 Flash con Function Calling<br><b>Fecha:</b> noviembre de 2026</div></section>
<section class='toc'><h2>Índice</h2><ul style='list-style:none;padding-left:0'>{toc}</ul></section>
{html_body}</body></html>"""
(root/"docs/informe_tecnico.html").write_text(html, encoding="utf-8")
print("html ok", len(heads))
