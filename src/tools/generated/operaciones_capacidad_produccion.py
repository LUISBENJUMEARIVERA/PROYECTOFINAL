"""Operaciones: tiempo y turnos necesarios para producir un lote."""
import math

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class CapacidadInput(BaseModel):
    unidades_a_producir: int = Field(gt=0, description="Unidades que hay que producir.")
    unidades_por_hora: float = Field(gt=0, description="Velocidad nominal de la línea, en unidades por hora.")
    eficiencia_oee_pct: float = Field(default=75, gt=0, le=100, description="Eficiencia global (OEE) de la línea, en %.")
    horas_por_turno: float = Field(default=8, gt=0, le=24, description="Horas productivas por turno.")
    turnos_por_dia: int = Field(default=2, gt=0, le=3, description="Turnos que trabaja la línea por día.")


@tool(args_schema=CapacidadInput)
def calcular_capacidad_produccion(unidades_a_producir: int, unidades_por_hora: float, eficiencia_oee_pct: float = 75,
                                  horas_por_turno: float = 8, turnos_por_dia: int = 2) -> str:
    """Úsala cuando pregunten cuánto tarda una línea en producir un lote o cuántos turnos se necesitan."""
    try:
        real_por_hora = unidades_por_hora * eficiencia_oee_pct / 100
        horas = unidades_a_producir / real_por_hora
        turnos = math.ceil(horas / horas_por_turno)
        dias = turnos / turnos_por_dia
        return (f"Velocidad real {real_por_hora:,.0f} u/h (OEE {eficiencia_oee_pct:g}%). Se necesitan {horas:,.1f} horas "
                f"= {turnos} turnos ≈ {dias:.1f} días trabajando {turnos_por_dia} turno(s) diarios.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
