"""Comercial: proyección de ventas con crecimiento compuesto por periodo."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class ProyeccionInput(BaseModel):
    venta_actual: float = Field(gt=0, description="Venta del periodo actual, en COP o unidades.")
    crecimiento_pct: float = Field(description="Crecimiento esperado por periodo, en % (puede ser negativo).")
    periodos: int = Field(default=12, gt=0, le=60, description="Número de periodos a proyectar (máximo 60).")
    unidad_periodo: str = Field(default="mes", description="Nombre del periodo: mes, trimestre o año.")


@tool(args_schema=ProyeccionInput)
def proyectar_ventas(venta_actual: float, crecimiento_pct: float, periodos: int = 12, unidad_periodo: str = "mes") -> str:
    """Úsala cuando pidan proyectar ventas a futuro con una tasa de crecimiento constante."""
    try:
        factor = 1 + crecimiento_pct / 100
        valores = [venta_actual * factor ** i for i in range(1, periodos + 1)]
        muestra = ", ".join(f"{i}: {v:,.0f}" for i, v in enumerate(valores, 1) if i in (1, 3, 6, 12, 24, 36, 48, 60) or i == periodos)
        return (f"Proyección a {periodos} {unidad_periodo}(es) con {crecimiento_pct:g}% por {unidad_periodo}: {muestra}. "
                f"Acumulado: {sum(valores):,.0f}. Supone un crecimiento constante; no es un pronóstico estadístico.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
