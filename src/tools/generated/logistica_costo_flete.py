"""Logística: costo estimado de un flete con tarifa por kg, mínimo y seguro."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class CostoFleteInput(BaseModel):
    peso_cobrable_kg: float = Field(gt=0, description="Peso cobrable del envío en kg.")
    tarifa_por_kg: float = Field(gt=0, description="Tarifa de la transportadora en COP por kg.")
    flete_minimo: float = Field(default=0, ge=0, description="Cobro mínimo por envío en COP.")
    valor_declarado: float = Field(default=0, ge=0, description="Valor declarado de la mercancía en COP.")
    seguro_pct: float = Field(default=0.5, ge=0, description="Porcentaje de seguro sobre el valor declarado.")


@tool(args_schema=CostoFleteInput)
def calcular_costo_flete(peso_cobrable_kg: float, tarifa_por_kg: float, flete_minimo: float = 0,
                         valor_declarado: float = 0, seguro_pct: float = 0.5) -> str:
    """Úsala para estimar cuánto cuesta un flete cuando el usuario da la tarifa de su transportadora.
    No consulta tarifas reales: hace la cuenta con los valores que recibe."""
    try:
        flete = max(peso_cobrable_kg * tarifa_por_kg, flete_minimo)
        seguro = valor_declarado * seguro_pct / 100
        return (f"Flete: ${flete:,.0f} COP + seguro ${seguro:,.0f} COP = ${flete + seguro:,.0f} COP. "
                "Es un cálculo con las tarifas suministradas, no una cotización de la transportadora.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
