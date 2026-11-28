"""Operaciones: días hábiles entre dos fechas con los festivos de Colombia (Ley Emiliani)."""
from datetime import date, timedelta

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class DiasHabilesInput(BaseModel):
    fecha_inicio: str = Field(description="Fecha inicial AAAA-MM-DD (no se cuenta).")
    fecha_fin: str = Field(default="", description="Fecha final AAAA-MM-DD. Vacía si se quiere sumar días hábiles.")
    sumar_dias_habiles: int = Field(default=0, ge=0, le=1000, description="Días hábiles a sumar a la fecha inicial (si no hay fecha final).")
    sabado_habil: bool = Field(default=False, description="True si el sábado cuenta como día hábil.")


def _pascua(anio: int) -> date:
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 19 * m) // 433
    mes = (h + m - 7 * n + 90) // 25
    dia = (h + m - 7 * n + 33 * mes + 19) % 32
    return date(anio, mes, dia)


def _lunes_siguiente(d: date) -> date:
    return d + timedelta(days=(7 - d.weekday()) % 7)


def festivos_colombia(anio: int) -> set[date]:
    fijos = {date(anio, 1, 1), date(anio, 5, 1), date(anio, 7, 20), date(anio, 8, 7), date(anio, 12, 8), date(anio, 12, 25)}
    emiliani = {_lunes_siguiente(date(anio, m, d)) for m, d in ((1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11))}
    p = _pascua(anio)
    pascua = {p - timedelta(days=3), p - timedelta(days=2), p + timedelta(days=43), p + timedelta(days=64), p + timedelta(days=71)}
    return fijos | emiliani | pascua


@tool(args_schema=DiasHabilesInput)
def contar_dias_habiles_colombia(fecha_inicio: str, fecha_fin: str = "", sumar_dias_habiles: int = 0,
                                 sabado_habil: bool = False) -> str:
    """Úsala cuando pregunten cuántos días hábiles hay entre dos fechas en Colombia, o qué fecha resulta de
    sumar N días hábiles (plazos de entrega, vencimientos de facturas, respuestas a PQRS)."""
    try:
        inicio = date.fromisoformat(fecha_inicio.strip())
        ultimo_habil = 5 if sabado_habil else 4

        def es_habil(d: date) -> bool:
            return d.weekday() <= ultimo_habil and d not in festivos_colombia(d.year)

        if fecha_fin.strip():
            fin = date.fromisoformat(fecha_fin.strip())
            dias = [inicio + timedelta(days=i) for i in range(1, (fin - inicio).days + 1)]
            habiles = sum(1 for d in dias if es_habil(d))
            festivos = sorted(d for d in dias if d in festivos_colombia(d.year) and d.weekday() <= ultimo_habil)
            lista = ", ".join(f"{d:%d/%m}" for d in festivos) or "ninguno"
            return f"Entre el {inicio:%d/%m/%Y} y el {fin:%d/%m/%Y} hay {habiles} días hábiles. Festivos en el rango: {lista}."
        if sumar_dias_habiles:
            d, contados = inicio, 0
            while contados < sumar_dias_habiles:
                d += timedelta(days=1)
                contados += es_habil(d)
            nombre = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")[d.weekday()]
            return f"{sumar_dias_habiles} días hábiles después del {inicio:%d/%m/%Y} es el {nombre} {d:%d/%m/%Y}."
        return "ERROR_HERRAMIENTA: indica una fecha final o cuántos días hábiles sumar."
    except ValueError:
        return "ERROR_HERRAMIENTA: las fechas deben venir como AAAA-MM-DD."
    except Exception as exc:  # noqa: BLE001
        return f"ERROR_HERRAMIENTA: {exc}"
