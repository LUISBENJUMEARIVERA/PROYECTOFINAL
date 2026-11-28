"""Logística: cuántas cajas caben en un pallet (por volumen y por peso)."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class CajasPorPalletInput(BaseModel):
    largo_caja_cm: float = Field(gt=0, description="Largo de la caja en centímetros.")
    ancho_caja_cm: float = Field(gt=0, description="Ancho de la caja en centímetros.")
    alto_caja_cm: float = Field(gt=0, description="Alto de la caja en centímetros.")
    peso_caja_kg: float = Field(default=0, ge=0, description="Peso de una caja en kg (0 si no se conoce).")
    largo_pallet_cm: float = Field(default=120, gt=0, description="Largo del pallet (estándar 120 cm).")
    ancho_pallet_cm: float = Field(default=100, gt=0, description="Ancho del pallet (estándar 100 cm).")
    altura_max_cm: float = Field(default=150, gt=0, description="Altura máxima de carga sobre el pallet en cm.")
    peso_max_kg: float = Field(default=1000, gt=0, description="Peso máximo que soporta el pallet en kg.")


@tool(args_schema=CajasPorPalletInput)
def calcular_cajas_por_pallet(largo_caja_cm: float, ancho_caja_cm: float, alto_caja_cm: float, peso_caja_kg: float = 0,
                              largo_pallet_cm: float = 120, ancho_pallet_cm: float = 100, altura_max_cm: float = 150,
                              peso_max_kg: float = 1000) -> str:
    """Úsala cuando pregunten cuántas cajas caben en un pallet o cómo armar un tendido.
    Prueba las dos orientaciones de la caja en la base y respeta el peso máximo."""
    try:
        normal = int(largo_pallet_cm // largo_caja_cm) * int(ancho_pallet_cm // ancho_caja_cm)
        girada = int(largo_pallet_cm // ancho_caja_cm) * int(ancho_pallet_cm // largo_caja_cm)
        por_tendido = max(normal, girada)
        tendidos = int(altura_max_cm // alto_caja_cm)
        total = por_tendido * tendidos
        limite = "volumen"
        if peso_caja_kg > 0 and total * peso_caja_kg > peso_max_kg:
            total = int(peso_max_kg // peso_caja_kg)
            limite = "peso"
        if total == 0:
            return "La caja no cabe en el pallet con esas medidas."
        orientacion = "girada" if girada > normal else "normal"
        texto = (f"{por_tendido} cajas por tendido x {tendidos} tendidos. Caben {total} cajas por pallet "
                 f"(limita el {limite}; orientación {orientacion}).")
        if peso_caja_kg > 0:
            texto += f" Peso total: {total * peso_caja_kg:.1f} kg de {peso_max_kg:.0f} kg."
        return texto
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
