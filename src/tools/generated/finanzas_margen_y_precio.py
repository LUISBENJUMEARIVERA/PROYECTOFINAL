"""Finanzas: precio de venta a partir del costo y el margen objetivo (y su markup)."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class MargenPrecioInput(BaseModel):
    costo_unitario: float = Field(gt=0, description="Costo unitario en COP.")
    margen_objetivo_pct: float = Field(ge=0, lt=100, description="Margen bruto deseado sobre el precio de venta, en %.")


@tool(args_schema=MargenPrecioInput)
def calcular_margen_y_precio(costo_unitario: float, margen_objetivo_pct: float) -> str:
    """Úsala cuando pregunten a qué precio vender para lograr un margen, o la diferencia entre margen y markup."""
    try:
        precio = costo_unitario / (1 - margen_objetivo_pct / 100)
        markup = (precio - costo_unitario) / costo_unitario * 100
        return (f"Para un margen de {margen_objetivo_pct:g}% sobre un costo de ${costo_unitario:,.0f}, el precio es "
                f"${precio:,.0f} COP (utilidad ${precio - costo_unitario:,.0f}). Equivale a un markup de {markup:.1f}% "
                "sobre el costo.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
