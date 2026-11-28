"""Logística: peso volumétrico y peso cobrable de un envío."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class PesoVolumetricoInput(BaseModel):
    largo_cm: float = Field(gt=0, description="Largo del paquete en cm.")
    ancho_cm: float = Field(gt=0, description="Ancho del paquete en cm.")
    alto_cm: float = Field(gt=0, description="Alto del paquete en cm.")
    peso_real_kg: float = Field(ge=0, description="Peso en báscula en kg.")
    factor: float = Field(default=5000, gt=0, description="Divisor volumétrico de la transportadora (5000 es común).")


@tool(args_schema=PesoVolumetricoInput)
def calcular_peso_volumetrico(largo_cm: float, ancho_cm: float, alto_cm: float, peso_real_kg: float,
                              factor: float = 5000) -> str:
    """Úsala cuando pregunten cuánto peso cobrará la transportadora por un envío (real vs volumétrico)."""
    try:
        volumetrico = largo_cm * ancho_cm * alto_cm / factor
        cobrable = max(volumetrico, peso_real_kg)
        manda = "volumétrico" if volumetrico > peso_real_kg else "real"
        return (f"Peso volumétrico: {volumetrico:.2f} kg. Peso real: {peso_real_kg:.2f} kg. "
                f"La transportadora cobra {cobrable:.2f} kg (manda el peso {manda}).")
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
