"""Inventario: rotación y días promedio de inventario."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class RotacionInput(BaseModel):
    costo_de_ventas: float = Field(gt=0, description="Costo de la mercancía vendida en el periodo, en COP.")
    inventario_promedio: float = Field(gt=0, description="Valor promedio del inventario en el periodo, en COP.")
    dias_periodo: int = Field(default=365, gt=0, description="Días del periodo analizado (365 para un año).")


@tool(args_schema=RotacionInput)
def calcular_rotacion_inventario(costo_de_ventas: float, inventario_promedio: float, dias_periodo: int = 365) -> str:
    """Úsala cuando pregunten cuántas veces rota el inventario o cuántos días dura la mercancía en bodega."""
    try:
        rotacion = costo_de_ventas / inventario_promedio
        return (f"Rotación: {rotacion:.2f} veces en {dias_periodo} días. "
                f"La mercancía permanece en promedio {dias_periodo / rotacion:.0f} días en bodega.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
