"""Inventario: días de cobertura y fecha estimada de agotamiento."""
from datetime import date, timedelta

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class CoberturaInput(BaseModel):
    inventario_unidades: float = Field(ge=0, description="Unidades disponibles hoy.")
    venta_diaria: float = Field(gt=0, description="Unidades que se venden en promedio por día.")
    cobertura_objetivo_dias: int = Field(default=30, gt=0, description="Días de cobertura que se quieren mantener.")


@tool(args_schema=CoberturaInput)
def calcular_cobertura_inventario(inventario_unidades: float, venta_diaria: float, cobertura_objetivo_dias: int = 30) -> str:
    """Úsala cuando pregunten para cuántos días alcanza el inventario o cuándo se agota un producto."""
    try:
        dias = inventario_unidades / venta_diaria
        agotamiento = date.today() + timedelta(days=int(dias))
        texto = f"El inventario alcanza para {dias:.1f} días; se agotaría hacia el {agotamiento:%d/%m/%Y}."
        if dias < cobertura_objetivo_dias:
            faltan = (cobertura_objetivo_dias - dias) * venta_diaria
            texto += f" Está por debajo del objetivo de {cobertura_objetivo_dias} días: faltan {faltan:.0f} unidades."
        else:
            texto += f" Cumple el objetivo de {cobertura_objetivo_dias} días."
        return texto
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
