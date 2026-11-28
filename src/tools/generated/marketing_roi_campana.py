"""Marketing: ROI y ROAS de una campaña considerando el margen bruto."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class RoiCampanaInput(BaseModel):
    inversion: float = Field(gt=0, description="Inversión total de la campaña, en COP.")
    ventas_atribuidas: float = Field(ge=0, description="Ventas atribuidas a la campaña, en COP.")
    margen_bruto_pct: float = Field(default=40, ge=0, le=100, description="Margen bruto de los productos vendidos, en %.")


@tool(args_schema=RoiCampanaInput)
def calcular_roi_campana(inversion: float, ventas_atribuidas: float, margen_bruto_pct: float = 40) -> str:
    """Úsala cuando pregunten si una campaña de marketing fue rentable (ROI, ROAS, punto de equilibrio)."""
    try:
        roas = ventas_atribuidas / inversion
        utilidad = ventas_atribuidas * margen_bruto_pct / 100 - inversion
        roi = utilidad / inversion * 100
        equilibrio = inversion / (margen_bruto_pct / 100) if margen_bruto_pct else float("inf")
        veredicto = "rentable" if utilidad > 0 else "NO rentable"
        return (f"ROAS {roas:.2f}x. Utilidad bruta después de la inversión: ${utilidad:,.0f} COP, ROI {roi:.1f}% → "
                f"{veredicto}. Se necesitaban ${equilibrio:,.0f} COP en ventas para no perder.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
