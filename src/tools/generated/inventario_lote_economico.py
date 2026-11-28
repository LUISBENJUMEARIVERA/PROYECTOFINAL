"""Inventario: lote económico de pedido (EOQ, modelo de Wilson)."""
import math

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class LoteEconomicoInput(BaseModel):
    demanda_anual: float = Field(gt=0, description="Unidades que se venden en un año.")
    costo_por_pedido: float = Field(gt=0, description="Costo fijo de hacer un pedido, en COP.")
    costo_mantener_unidad_anual: float = Field(gt=0, description="Costo de mantener una unidad en bodega durante un año, en COP.")


@tool(args_schema=LoteEconomicoInput)
def calcular_lote_economico(demanda_anual: float, costo_por_pedido: float, costo_mantener_unidad_anual: float) -> str:
    """Úsala cuando pregunten cuánto pedir cada vez para minimizar el costo total de inventario."""
    try:
        eoq = math.sqrt(2 * demanda_anual * costo_por_pedido / costo_mantener_unidad_anual)
        pedidos = demanda_anual / eoq
        costo = pedidos * costo_por_pedido + eoq / 2 * costo_mantener_unidad_anual
        return (f"Lote económico: {math.ceil(eoq)} unidades por pedido, unos {pedidos:.1f} pedidos al año "
                f"(uno cada {365 / pedidos:.0f} días). Costo anual de pedir + almacenar: ${costo:,.0f} COP.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
