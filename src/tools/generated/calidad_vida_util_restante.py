"""Calidad: vida útil restante de un lote y si cumple el mínimo para despacho."""
from datetime import date

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class VidaUtilInput(BaseModel):
    fecha_vencimiento: str = Field(description="Fecha de vencimiento del lote en formato AAAA-MM-DD.")
    meses_minimos_despacho: int = Field(default=12, ge=0, description="Vida útil mínima que exige el cliente, en meses.")


@tool(args_schema=VidaUtilInput)
def calcular_vida_util_restante(fecha_vencimiento: str, meses_minimos_despacho: int = 12) -> str:
    """Úsala cuando pregunten cuánto le queda a un lote antes de vencer o si se puede despachar a un
    cliente que exige una vida útil mínima."""
    try:
        venc = date.fromisoformat(fecha_vencimiento.strip())
    except ValueError:
        return "ERROR_HERRAMIENTA: la fecha debe venir como AAAA-MM-DD."
    try:
        dias = (venc - date.today()).days
        if dias < 0:
            return f"El lote VENCIÓ hace {-dias} días ({venc:%d/%m/%Y}). No se puede despachar."
        meses = dias / 30.44
        cumple = "Cumple" if meses >= meses_minimos_despacho else "NO cumple"
        return (f"Quedan {dias} días (~{meses:.1f} meses) hasta el {venc:%d/%m/%Y}. "
                f"{cumple} el mínimo de {meses_minimos_despacho} meses para despacho.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
