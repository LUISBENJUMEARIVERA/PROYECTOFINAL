"""Comercial: aplica una escala de descuentos por volumen a un pedido."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class DescuentoVolumenInput(BaseModel):
    unidades: int = Field(gt=0, description="Unidades del pedido.")
    precio_unitario: float = Field(gt=0, description="Precio unitario antes de descuento, en COP.")
    escala: str = Field(default="100:3,500:5,1000:8",
                        description="Escala 'desde_unidades:descuento_pct' separada por comas. Si no se conoce la real, usa la de ejemplo y dilo.")


@tool(args_schema=DescuentoVolumenInput)
def calcular_descuento_por_volumen(unidades: int, precio_unitario: float, escala: str = "100:3,500:5,1000:8") -> str:
    """Úsala cuando pregunten cuánto descuento le toca a un pedido según su volumen y cuánto le falta para
    el siguiente escalón. La escala por defecto es de EJEMPLO, no la política comercial de TQ."""
    try:
        tramos = sorted((int(a), float(b)) for a, b in (p.split(":") for p in escala.split(",") if p.strip()))
        pct, siguiente = 0.0, None
        for desde, descuento in tramos:
            if unidades >= desde:
                pct = descuento
            elif siguiente is None:
                siguiente = (desde, descuento)
        bruto = unidades * precio_unitario
        neto = bruto * (1 - pct / 100)
        texto = f"{unidades} unidades: bruto ${bruto:,.0f}, descuento {pct:g}% → neto ${neto:,.0f} COP."
        if siguiente:
            texto += f" Con {siguiente[0] - unidades} unidades más llegaría al {siguiente[1]:g}%."
        if escala == "100:3,500:5,1000:8":
            texto += " (Escala de ejemplo, no la política comercial real.)"
        return texto
    except ValueError:
        return "ERROR_HERRAMIENTA: la escala debe tener el formato '100:3,500:5'."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
