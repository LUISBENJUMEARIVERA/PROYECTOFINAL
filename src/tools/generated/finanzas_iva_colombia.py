"""Finanzas: suma o desglosa el IVA colombiano de un valor."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class IvaInput(BaseModel):
    valor: float = Field(gt=0, description="Valor en COP.")
    tarifa_pct: float = Field(default=19, ge=0, description="Tarifa de IVA: 19 (general), 5 o 0.")
    iva_incluido: bool = Field(default=False, description="True si el valor ya trae el IVA incluido y hay que desglosarlo.")


@tool(args_schema=IvaInput)
def calcular_iva_colombia(valor: float, tarifa_pct: float = 19, iva_incluido: bool = False) -> str:
    """Úsala cuando pidan agregar o desglosar el IVA de un precio o factura en Colombia. La tarifa la da el
    usuario: no decide qué tarifa aplica a cada producto (eso lo define la norma tributaria)."""
    try:
        if iva_incluido:
            base = valor / (1 + tarifa_pct / 100)
            return f"Base: ${base:,.0f} + IVA {tarifa_pct:g}%: ${valor - base:,.0f} = total ${valor:,.0f} COP."
        iva = valor * tarifa_pct / 100
        return f"Base: ${valor:,.0f} + IVA {tarifa_pct:g}%: ${iva:,.0f} = total ${valor + iva:,.0f} COP."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
