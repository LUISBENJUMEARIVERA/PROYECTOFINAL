"""Clientes: días de cartera (DSO) frente al plazo pactado."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class DiasCarteraInput(BaseModel):
    cuentas_por_cobrar: float = Field(ge=0, description="Saldo de cartera del cliente o canal, en COP.")
    ventas_a_credito: float = Field(gt=0, description="Ventas a crédito del periodo, en COP.")
    dias_periodo: int = Field(default=90, gt=0, description="Días del periodo de las ventas (ej. 90 para un trimestre).")
    plazo_pactado_dias: int = Field(default=60, gt=0, description="Plazo de pago acordado con el cliente, en días.")


@tool(args_schema=DiasCarteraInput)
def calcular_dias_de_cartera(cuentas_por_cobrar: float, ventas_a_credito: float, dias_periodo: int = 90,
                             plazo_pactado_dias: int = 60) -> str:
    """Úsala cuando pregunten cuántos días se demora un cliente o canal en pagar (DSO) o si está al día."""
    try:
        dso = cuentas_por_cobrar / ventas_a_credito * dias_periodo
        diferencia = dso - plazo_pactado_dias
        estado = (f"{diferencia:.0f} días por ENCIMA del plazo de {plazo_pactado_dias}" if diferencia > 0
                  else f"dentro del plazo de {plazo_pactado_dias} días")
        return f"Días de cartera (DSO): {dso:.0f} días, {estado}."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
