"""Comercial: cadena de precios desde TQ hasta el precio sugerido al público."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class PrecioPublicoInput(BaseModel):
    precio_lista_tq: float = Field(gt=0, description="Precio de lista al distribuidor antes de IVA, en COP.")
    margen_distribuidor_pct: float = Field(default=10, ge=0, lt=100, description="Margen del distribuidor sobre su precio de venta, en %.")
    margen_farmacia_pct: float = Field(default=25, ge=0, lt=100, description="Margen de la droguería sobre su precio de venta, en %.")
    iva_pct: float = Field(default=0, ge=0, description="IVA del producto en % (muchos medicamentos están excluidos: 0).")


@tool(args_schema=PrecioPublicoInput)
def calcular_precio_sugerido_publico(precio_lista_tq: float, margen_distribuidor_pct: float = 10,
                                     margen_farmacia_pct: float = 25, iva_pct: float = 0) -> str:
    """Úsala cuando pregunten a cuánto llega un producto a la droguería o qué precio al público sugerir,
    según los márgenes de cada eslabón del canal. Los márgenes son supuestos que da el usuario."""
    try:
        distribuidor = precio_lista_tq / (1 - margen_distribuidor_pct / 100)
        farmacia = distribuidor / (1 - margen_farmacia_pct / 100)
        publico = farmacia * (1 + iva_pct / 100)
        redondeado = round(publico / 100) * 100
        return (f"TQ → distribuidor: ${precio_lista_tq:,.0f}. Distribuidor → droguería: ${distribuidor:,.0f}. "
                f"Droguería → público: ${farmacia:,.0f} + IVA {iva_pct:g}% = ${publico:,.0f}. "
                f"Precio sugerido redondeado: ${redondeado:,.0f} COP. Revisa si el producto tiene precio regulado.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
