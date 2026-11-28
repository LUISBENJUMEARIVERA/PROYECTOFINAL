"""Logística: cajas, pallets y camiones necesarios para un pedido."""
import math

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class PalletsDespachoInput(BaseModel):
    unidades_pedido: int = Field(gt=0, description="Unidades totales del pedido.")
    unidades_por_caja: int = Field(gt=0, description="Unidades que trae cada caja.")
    cajas_por_pallet: int = Field(gt=0, description="Cajas que caben en un pallet.")
    pallets_por_camion: int = Field(default=12, gt=0, description="Pallets que carga un camión.")


@tool(args_schema=PalletsDespachoInput)
def calcular_pallets_para_despacho(unidades_pedido: int, unidades_por_caja: int, cajas_por_pallet: int,
                                   pallets_por_camion: int = 12) -> str:
    """Úsala cuando pregunten cuántas cajas, pallets o camiones hacen falta para despachar un pedido."""
    try:
        cajas = math.ceil(unidades_pedido / unidades_por_caja)
        pallets = math.ceil(cajas / cajas_por_pallet)
        camiones = math.ceil(pallets / pallets_por_camion)
        sobrante = cajas % cajas_por_pallet
        texto = f"{cajas} cajas → {pallets} pallets → {camiones} camión(es)."
        if sobrante:
            texto += f" El último pallet va incompleto con {sobrante} de {cajas_por_pallet} cajas."
        return texto
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
