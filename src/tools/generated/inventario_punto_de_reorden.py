"""Inventario: punto de reorden con stock de seguridad estadístico."""
import math

from langchain_core.tools import tool
from pydantic import BaseModel, Field

Z_POR_NIVEL = {90: 1.28, 95: 1.65, 97: 1.88, 98: 2.05, 99: 2.33}


class PuntoReordenInput(BaseModel):
    demanda_diaria: float = Field(gt=0, description="Unidades vendidas en promedio por día.")
    lead_time_dias: float = Field(gt=0, description="Días que tarda en llegar un pedido del proveedor.")
    desviacion_diaria: float = Field(default=0, ge=0, description="Desviación estándar de la demanda diaria (0 si no se conoce).")
    nivel_servicio_pct: int = Field(default=95, description="Nivel de servicio deseado: 90, 95, 97, 98 o 99.")


@tool(args_schema=PuntoReordenInput)
def calcular_punto_de_reorden(demanda_diaria: float, lead_time_dias: float, desviacion_diaria: float = 0,
                              nivel_servicio_pct: int = 95) -> str:
    """Úsala cuando pregunten cuándo volver a pedir un producto o cuánto stock de seguridad mantener."""
    try:
        z = Z_POR_NIVEL.get(nivel_servicio_pct, 1.65)
        seguridad = z * desviacion_diaria * math.sqrt(lead_time_dias)
        reorden = demanda_diaria * lead_time_dias + seguridad
        return (f"Punto de reorden: {math.ceil(reorden)} unidades (demanda durante el lead time "
                f"{demanda_diaria * lead_time_dias:.0f} + stock de seguridad {math.ceil(seguridad)} "
                f"al {nivel_servicio_pct}% de servicio). Pide cuando el inventario baje de ese nivel.")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
