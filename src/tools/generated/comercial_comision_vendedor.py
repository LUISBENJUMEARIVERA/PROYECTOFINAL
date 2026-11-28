"""Comercial: comisión de un vendedor con acelerador por sobrecumplimiento."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class ComisionInput(BaseModel):
    ventas: float = Field(ge=0, description="Ventas del vendedor en el periodo, en COP.")
    cuota: float = Field(gt=0, description="Cuota de ventas del periodo, en COP.")
    tasa_base_pct: float = Field(default=2, ge=0, description="Comisión sobre las ventas hasta la cuota, en %.")
    tasa_sobre_cuota_pct: float = Field(default=4, ge=0, description="Comisión sobre lo vendido por encima de la cuota, en %.")
    cumplimiento_minimo_pct: float = Field(default=80, ge=0, description="Cumplimiento mínimo para ganar comisión, en %.")


@tool(args_schema=ComisionInput)
def calcular_comision_vendedor(ventas: float, cuota: float, tasa_base_pct: float = 2, tasa_sobre_cuota_pct: float = 4,
                               cumplimiento_minimo_pct: float = 80) -> str:
    """Úsala cuando pregunten cuánto gana de comisión un vendedor según su cumplimiento de cuota.
    Las tasas son supuestos que da el usuario, no el esquema real de TQ."""
    try:
        cumplimiento = ventas / cuota * 100
        if cumplimiento < cumplimiento_minimo_pct:
            return (f"Cumplimiento {cumplimiento:.1f}%: no alcanza el mínimo de {cumplimiento_minimo_pct:g}%, "
                    "no hay comisión en este periodo.")
        base = min(ventas, cuota) * tasa_base_pct / 100
        extra = max(ventas - cuota, 0) * tasa_sobre_cuota_pct / 100
        return (f"Cumplimiento {cumplimiento:.1f}%. Comisión base ${base:,.0f} + acelerador ${extra:,.0f} "
                f"= ${base + extra:,.0f} COP.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
