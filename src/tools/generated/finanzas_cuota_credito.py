"""Finanzas: cuota fija mensual de un crédito a partir de la tasa efectiva anual."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class CuotaCreditoInput(BaseModel):
    monto: float = Field(gt=0, description="Monto del crédito en COP.")
    tasa_efectiva_anual_pct: float = Field(ge=0, description="Tasa efectiva anual (E.A.) en %.")
    meses: int = Field(gt=0, le=360, description="Plazo en meses.")


@tool(args_schema=CuotaCreditoInput)
def calcular_cuota_credito(monto: float, tasa_efectiva_anual_pct: float, meses: int) -> str:
    """Úsala cuando pregunten la cuota mensual de un crédito o leasing (sistema francés, cuota fija),
    por ejemplo para financiar un pedido grande de un distribuidor."""
    try:
        tasa_mensual = (1 + tasa_efectiva_anual_pct / 100) ** (1 / 12) - 1
        if tasa_mensual == 0:
            cuota = monto / meses
        else:
            cuota = monto * tasa_mensual / (1 - (1 + tasa_mensual) ** -meses)
        intereses = cuota * meses - monto
        return (f"Tasa mensual equivalente: {tasa_mensual * 100:.3f}% M.V. Cuota fija: ${cuota:,.0f} COP durante "
                f"{meses} meses. Intereses totales: ${intereses:,.0f} COP (sin seguros ni comisiones).")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
