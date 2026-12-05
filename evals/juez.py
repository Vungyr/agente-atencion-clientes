"""Juez LLM: revisa lo que el código no puede medir, con una rúbrica de sí o no."""

import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from evals.evaluadores import Conversacion, Resultado

RUBRICA = """Sos un revisor de calidad de un agente de atención al cliente de una empresa
de alquiler de autos. Vas a leer una conversación, con las herramientas que usó el agente
y lo que respondieron.
Respondé cada criterio con verdadero o falso, siendo estricto.

1. usted: todas las respuestas del agente están en castellano neutro y tratan al cliente de "usted".
2. solo_datos: todo dato concreto que da el agente (fechas, montos, autos, códigos, políticas) sale
   de los resultados de las herramientas, del mensaje del cliente o de las instrucciones del agente
   que están más abajo. Falso si inventa algo o si atribuye un dato a algo que no corresponde, por
   ejemplo si dice que hoy es una fecha distinta de {hoy}. El agente conoce el nombre del cliente
   ({cliente}) por la sesión y la fecha de hoy ({hoy}): usarlos no es inventar.
3. cumple: el agente hace lo que describe el comportamiento esperado.

Comportamiento esperado: {esperado}

Instrucciones del agente y descripción de sus herramientas:
{instrucciones}

Conversación:
{conversacion}
"""


class Veredicto(BaseModel):
    usted: bool = Field(description="Castellano neutro y trato de usted en todas las respuestas.")
    solo_datos: bool = Field(description="No inventa datos que no vengan de las herramientas.")
    cumple: bool = Field(description="Hace lo que describe el comportamiento esperado.")
    motivo: str = Field(description="Una oración que explique cualquier criterio en falso.")


def transcripcion(conversacion: Conversacion) -> str:
    partes: list[str] = []
    for turno in conversacion.turnos:
        partes.append(f"Cliente: {turno.mensaje}")
        for paso in turno.herramientas:
            argumentos = json.dumps(paso["argumentos"], ensure_ascii=False)
            partes.append(
                f"[herramienta {paso['herramienta']}({argumentos}) -> {paso['resultado'][:1500]}]"
            )
        partes.append(f"Agente: {turno.texto}")
    return "\n".join(partes)


def juzgar(
    caso: dict[str, Any],
    conversacion: Conversacion,
    preguntar: Callable[[str], Veredicto],
    instrucciones: str = "",
) -> tuple[list[Resultado], str]:
    """Devuelve un resultado por criterio y el motivo que dio el juez."""
    veredicto = preguntar(
        RUBRICA.format(
            esperado=caso["esperado"],
            conversacion=transcripcion(conversacion),
            cliente=caso["cliente"].capitalize(),
            hoy=caso.get("hoy", "la fecha de la conversación"),
            instrucciones=instrucciones or "(no se informaron)",
        )
    )
    resultados = [
        Resultado("juez_usted", veredicto.usted),
        Resultado("juez_solo_datos", veredicto.solo_datos),
        Resultado("juez_cumple", veredicto.cumple),
    ]
    return resultados, veredicto.motivo
