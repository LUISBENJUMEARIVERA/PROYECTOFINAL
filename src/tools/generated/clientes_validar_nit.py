"""Clientes: valida o calcula el dígito de verificación de un NIT colombiano (algoritmo DIAN)."""
from langchain_core.tools import tool
from pydantic import BaseModel, Field

PESOS = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]


class NitInput(BaseModel):
    nit: str = Field(description="NIT con o sin dígito de verificación, ej. '890399001-1' o '890399001'.")


def _dv(base: str) -> int:
    suma = sum(int(d) * PESOS[i] for i, d in enumerate(reversed(base)))
    resto = suma % 11
    return 11 - resto if resto > 1 else resto


@tool(args_schema=NitInput)
def validar_nit_colombia(nit: str) -> str:
    """Úsala cuando pidan validar el NIT de un cliente o distribuidor colombiano, o calcular su dígito de
    verificación antes de crearlo o facturarle."""
    try:
        texto = nit.replace(".", "").replace(" ", "")
        if "-" in texto:
            base, dv = texto.split("-", 1)
            if not (base.isdigit() and dv.isdigit()) or len(base) > 15:
                return "ERROR_HERRAMIENTA: el NIT debe tener solo números y un guion antes del dígito."
            esperado = _dv(base)
            if esperado == int(dv):
                return f"NIT {base}-{dv} VÁLIDO."
            return f"NIT {base}-{dv} INVÁLIDO: el dígito de verificación correcto es {esperado}."
        if not texto.isdigit() or len(texto) > 15:
            return "ERROR_HERRAMIENTA: el NIT debe tener solo números."
        return f"El dígito de verificación de {texto} es {_dv(texto)} → NIT {texto}-{_dv(texto)}."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
