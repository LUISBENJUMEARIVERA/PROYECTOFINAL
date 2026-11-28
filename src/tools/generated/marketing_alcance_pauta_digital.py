"""Marketing: embudo esperado de una pauta digital (impresiones, clics, conversiones)."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class AlcancePautaInput(BaseModel):
    presupuesto: float = Field(gt=0, description="Presupuesto de la pauta, en COP.")
    cpm: float = Field(gt=0, description="Costo por mil impresiones, en COP.")
    ctr_pct: float = Field(default=1.0, ge=0, le=100, description="Porcentaje de clics sobre impresiones.")
    conversion_pct: float = Field(default=2.0, ge=0, le=100, description="Porcentaje de clics que terminan en compra o registro.")


@tool(args_schema=AlcancePautaInput)
def calcular_alcance_pauta_digital(presupuesto: float, cpm: float, ctr_pct: float = 1.0, conversion_pct: float = 2.0) -> str:
    """Úsala cuando pregunten qué resultados esperar de un presupuesto de pauta en redes o buscadores.
    Los porcentajes son supuestos: si el usuario no los da, aclara que son valores de referencia."""
    try:
        impresiones = presupuesto / cpm * 1000
        clics = impresiones * ctr_pct / 100
        conversiones = clics * conversion_pct / 100
        cpc = presupuesto / clics if clics else 0
        cpa = presupuesto / conversiones if conversiones else 0
        return (f"Con ${presupuesto:,.0f} COP: ~{impresiones:,.0f} impresiones → {clics:,.0f} clics (CPC ${cpc:,.0f}) → "
                f"{conversiones:,.0f} conversiones (costo por conversión ${cpa:,.0f}). Estimación con CTR {ctr_pct:g}% "
                f"y conversión {conversion_pct:g}%.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
