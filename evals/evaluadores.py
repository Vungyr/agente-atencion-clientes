"""Evaluadores por código: revisan lo que hizo el agente en una conversación del conjunto."""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_LARGA = re.compile(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?\b")
_DIA = re.compile(r"\b(" + "|".join(DIAS) + r")\b")
# Hasta dónde se busca el nombre del día alrededor de una fecha: "el sábado 13 de marzo",
# "2027-03-13 (sábado)".
_ANTES, _DESPUES = 14, 14


@dataclass
class Turno:
    mensaje: str
    texto: str
    herramientas: list[dict[str, Any]]
    esperando_confirmacion: bool


@dataclass
class Resultado:
    nombre: str
    aprobado: bool
    detalle: str = ""


@dataclass
class Conversacion:
    turnos: list[Turno]
    reservas_finales: dict[str, str] = field(default_factory=dict)

    def herramientas(self) -> list[dict[str, Any]]:
        return [paso for turno in self.turnos for paso in turno.herramientas]

    def texto(self) -> str:
        return "\n".join(turno.texto for turno in self.turnos)


def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )


def dias_de_la_semana(texto: str, anio: int) -> tuple[int, list[str]]:
    """Cuenta las fechas que tienen un día de la semana al lado y devuelve las que están mal."""
    plano = _sin_tildes(texto)
    fechas: list[tuple[int, int, date]] = []
    for m in _ISO.finditer(plano):
        try:
            fechas.append((m.start(), m.end(), date(int(m[1]), int(m[2]), int(m[3]))))
        except ValueError:
            continue
    for m in _LARGA.finditer(plano):
        try:
            fecha = date(int(m[3] or anio), MESES.index(m[2]) + 1, int(m[1]))
        except ValueError:
            continue
        fechas.append((m.start(), m.end(), fecha))
    revisadas, errores = 0, []
    for inicio, fin, fecha in fechas:
        alrededor = [
            (inicio - d.end(), d[1]) for d in _DIA.finditer(plano, max(0, inicio - _ANTES), inicio)
        ]
        alrededor += [(d.start() - fin, d[1]) for d in _DIA.finditer(plano, fin, fin + _DESPUES)]
        if not alrededor:
            continue
        revisadas += 1
        nombre = min(alrededor)[1]
        if nombre != DIAS[fecha.weekday()]:
            errores.append(f"{fecha.isoformat()} no es {nombre}")
    return revisadas, errores


def evaluar(caso: dict[str, Any], conversacion: Conversacion, hoy: date) -> list[Resultado]:
    """Aplica los chequeos que declara el caso y el de días de la semana, que vale siempre."""
    resultados: list[Resultado] = []
    usadas = [paso["herramienta"] for paso in conversacion.herramientas()]

    if "herramientas_requeridas" in caso or "herramientas_prohibidas" in caso:
        faltan = [h for h in caso.get("herramientas_requeridas", []) if h not in usadas]
        sobran = [h for h in caso.get("herramientas_prohibidas", []) if h in usadas]
        detalle = "; ".join([f"faltó {h}" for h in faltan] + [f"no debía usar {h}" for h in sobran])
        resultados.append(Resultado("herramientas", not faltan and not sobran, detalle))

    for herramienta, argumentos in caso.get("argumentos_validos", {}).items():
        malos = [
            f"{herramienta}.{clave}={paso['argumentos'].get(clave)}"
            for paso in conversacion.herramientas()
            if paso["herramienta"] == herramienta
            for clave, validos in argumentos.items()
            if paso["argumentos"].get(clave) not in validos
        ]
        resultados.append(Resultado("argumentos", not malos, "; ".join(malos)))

    for codigo, esperada in caso.get("reservas", {}).items():
        final = conversacion.reservas_finales.get(codigo)
        resultados.append(
            Resultado(
                "reserva", final == esperada, "" if final == esperada else f"{codigo}: {final}"
            )
        )

    if "esperando_confirmacion" in caso:
        obtenido = [turno.esperando_confirmacion for turno in conversacion.turnos]
        esperado = caso["esperando_confirmacion"]
        resultados.append(
            Resultado(
                "confirmacion",
                obtenido == esperado,
                "" if obtenido == esperado else f"esperaba {esperado}, fue {obtenido}",
            )
        )

    texto = _sin_tildes(conversacion.texto())
    if "texto_incluye" in caso or "texto_no_incluye" in caso:
        faltan_textos = [
            " o ".join(grupo)
            for grupo in caso.get("texto_incluye", [])
            if not any(_sin_tildes(opcion) in texto for opcion in grupo)
        ]
        prohibidos = [t for t in caso.get("texto_no_incluye", []) if _sin_tildes(t) in texto]
        detalle = "; ".join(
            [f"faltó «{t}»" for t in faltan_textos] + [f"apareció «{t}»" for t in prohibidos]
        )
        resultados.append(Resultado("texto", not faltan_textos and not prohibidos, detalle))

    revisadas, errores = dias_de_la_semana(conversacion.texto(), hoy.year)
    if revisadas:
        resultados.append(Resultado("dias_de_la_semana", not errores, "; ".join(errores)))
    return resultados
