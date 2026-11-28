"""Herramientas precargadas en src/tools/generated/: pasan la misma inspección que el código que escribe
el constructor en vivo, cargan como BaseTool y devuelven resultados correctos."""

from pathlib import Path

import pytest

from src.agents.ceo_orchestrator import CEO_TOOLS
from src.agents.self_extend import GENERATED_DIR, inspect_code, load_generated_tools

FILES = sorted(p for p in GENERATED_DIR.glob("*.py") if p.name != "__init__.py")


@pytest.fixture(scope="module")
def tools():
    return {t.name: t for t in load_generated_tools(set())}


@pytest.mark.parametrize("path", FILES, ids=lambda p: Path(p).stem)
def test_generated_file_passes_security_inspection(path):
    assert inspect_code(path.read_text(encoding="utf-8")) == []


def test_at_least_twenty_preloaded_tools_reach_the_agent(tools):
    assert len(tools) >= 20
    names = {t.name for t in CEO_TOOLS}
    assert set(tools) <= names, "el orquestador debe cargarlas al arrancar"
    assert all(t.args_schema is not None for t in tools.values())


def test_nit_check_digit(tools):
    nit = tools["validar_nit_colombia"]
    assert "es 1" in nit.invoke({"nit": "890399001"})
    assert "VÁLIDO" in nit.invoke({"nit": "890.399.001-1"})
    assert "INVÁLIDO" in nit.invoke({"nit": "890399001-7"})


def test_ean13_check_digit(tools):
    ean = tools["validar_codigo_ean13"]
    assert "VÁLIDO" in ean.invoke({"codigo": "7702057012342"})
    assert "INVÁLIDO" in ean.invoke({"codigo": "7702057012345"})


def test_colombian_business_days_include_emiliani_holidays(tools):
    out = tools["contar_dias_habiles_colombia"].invoke({"fecha_inicio": "2026-12-01", "fecha_fin": "2026-12-31"})
    assert "20 días hábiles" in out and "08/12" in out and "25/12" in out
    out = tools["contar_dias_habiles_colombia"].invoke({"fecha_inicio": "2026-11-13", "sumar_dias_habiles": 1})
    assert "17/11/2026" in out  # el lunes 16 de noviembre de 2026 es festivo (Independencia de Cartagena)


def test_boxes_per_pallet_respects_weight_limit(tools):
    out = tools["calcular_cajas_por_pallet"].invoke(
        {"largo_caja_cm": 40, "ancho_caja_cm": 30, "alto_caja_cm": 25, "peso_caja_kg": 25})
    assert "Caben 40 cajas" in out and "limita el peso" in out


def test_tools_report_errors_instead_of_raising(tools):
    assert tools["calcular_vida_util_restante"].invoke({"fecha_vencimiento": "30/06/2027"}).startswith("ERROR_HERRAMIENTA")
    assert tools["calcular_descuento_por_volumen"].invoke(
        {"unidades": 10, "precio_unitario": 100, "escala": "mal"}).startswith("ERROR_HERRAMIENTA")
