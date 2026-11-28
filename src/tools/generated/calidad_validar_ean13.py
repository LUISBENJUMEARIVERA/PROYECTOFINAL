"""Calidad de datos maestros: valida un código de barras EAN-13."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field


class Ean13Input(BaseModel):
    codigo: str = Field(description="Código de barras de 13 dígitos (EAN-13).")


@tool(args_schema=Ean13Input)
def validar_codigo_ean13(codigo: str) -> str:
    """Úsala cuando pidan verificar si un código de barras EAN-13 es válido (dígito de control) o de qué
    país GS1 es el prefijo. Útil al crear productos o revisar archivos de clientes."""
    try:
        digitos = "".join(c for c in codigo if c.isdigit())
        if len(digitos) != 13:
            return f"No es un EAN-13: tiene {len(digitos)} dígitos y debe tener 13."
        suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digitos[:12]))
        control = (10 - suma % 10) % 10
        pais = "Colombia (GS1 770-771)" if digitos[:3] in ("770", "771") else f"prefijo GS1 {digitos[:3]}"
        if control == int(digitos[12]):
            return f"EAN-13 {digitos} VÁLIDO. Dígito de control {control}. Origen del prefijo: {pais}."
        return f"EAN-13 {digitos} INVÁLIDO: el dígito de control debería ser {control}, no {digitos[12]}."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
