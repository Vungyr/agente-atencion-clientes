"""Corre cada caso contra el agente real, con la API de reservas en el mismo proceso."""

import json
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any, cast

import httpx
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver

from agente.cliente_reservas import ClienteReservas
from agente.grafo import PROMPT_SISTEMA, construir_grafo, ejecutar_turno
from agente.herramientas import crear_herramientas
from evals.evaluadores import Conversacion, Resultado, Turno, evaluar
from evals.juez import Veredicto, juzgar
from evals.precios import costo_en_dolares
from reservas.app import crear_app
from reservas.datos import ZONA_HORARIA, crear_base_de_prueba


@dataclass
class ResultadoDelCaso:
    caso: dict[str, Any]
    conversacion: Conversacion
    resultados: list[Resultado] = field(default_factory=list)
    motivo_del_juez: str = ""
    error: str = ""
    llamadas_al_modelo: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    segundos_por_turno: list[float] = field(default_factory=list)

    @property
    def aprobado(self) -> bool:
        return not self.error and all(r.aprobado for r in self.resultados)


def instrucciones_del_agente(herramientas: Sequence[BaseTool]) -> str:
    """Lo que el agente sabe sin herramientas: el prompt del sistema y qué hace cada una."""
    lineas = [
        f"- {h.name}: {h.description} Argumentos: {json.dumps(h.args, ensure_ascii=False)}"
        for h in herramientas
    ]
    return PROMPT_SISTEMA + "\nHerramientas:\n" + "\n".join(lineas)


def correr_caso(
    caso: dict[str, Any],
    modelo: BaseChatModel,
    hoy: date,
    preguntar_al_juez: Callable[[str], Veredicto] | None = None,
) -> ResultadoDelCaso:
    """Cada caso arranca con datos de prueba nuevos y una memoria vacía."""
    base = crear_base_de_prueba(hoy)
    ahora = datetime.combine(hoy, time(10, 0), tzinfo=ZONA_HORARIA)
    http = cast(httpx.Client, TestClient(crear_app(base=base, reloj=lambda: ahora)))
    cliente = ClienteReservas(http)
    herramientas = crear_herramientas(cliente)
    grafo = construir_grafo(modelo, herramientas, InMemorySaver(), reloj=lambda: ahora)

    salida = ResultadoDelCaso(caso, Conversacion(turnos=[]))
    for mensaje in caso["mensajes"]:
        try:
            respuesta = ejecutar_turno(grafo, caso["cliente"], "eval", mensaje)
        except Exception as error:  # se informa en el reporte y se sigue con el próximo caso
            salida.error = f"{type(error).__name__}: {error}"[:300]
            break
        salida.conversacion.turnos.append(
            Turno(
                mensaje=mensaje,
                texto=respuesta.texto,
                herramientas=[
                    {
                        "herramienta": p.herramienta,
                        "argumentos": p.argumentos,
                        "resultado": p.resultado,
                    }
                    for p in respuesta.pasos
                ],
                esperando_confirmacion=respuesta.esperando_confirmacion,
            )
        )
        salida.llamadas_al_modelo += respuesta.uso.llamadas_al_modelo
        salida.tokens_entrada += respuesta.uso.tokens_entrada
        salida.tokens_salida += respuesta.uso.tokens_salida
        salida.segundos_por_turno.append(respuesta.uso.segundos)

    for clave in caso.get("reservas", {}):
        cliente_id, codigo = clave.split("/")
        reserva = base.obtener_reserva(cliente_id, codigo)
        salida.conversacion.reservas_finales[clave] = (
            reserva.devolucion.isoformat() if reserva else "inexistente"
        )

    if not salida.error:
        salida.resultados = evaluar(caso, salida.conversacion, hoy)
        if preguntar_al_juez is not None:
            try:
                del_juez, salida.motivo_del_juez = juzgar(
                    {**caso, "hoy": hoy.isoformat()},
                    salida.conversacion,
                    preguntar_al_juez,
                    instrucciones_del_agente(herramientas),
                )
            except Exception as error:  # un juez que no responde no corta la corrida
                salida.error = f"juez: {type(error).__name__}: {error}"[:300]
            else:
                salida.resultados += del_juez
    return salida


def resumen(resultados: list[ResultadoDelCaso], modelo: str) -> dict[str, Any]:
    """Porcentaje de aprobación por métrica, más tokens, costo y tiempos de la corrida."""
    metricas: dict[str, list[bool]] = {}
    for r in resultados:
        for res in r.resultados:
            metricas.setdefault(res.nombre, []).append(res.aprobado)
    entrada = sum(r.tokens_entrada for r in resultados)
    salida = sum(r.tokens_salida for r in resultados)
    tiempos = [s for r in resultados for s in r.segundos_por_turno]
    costo = costo_en_dolares(modelo, entrada, salida)
    return {
        "modelo": modelo,
        "casos": len(resultados),
        "casos_aprobados": sum(r.aprobado for r in resultados),
        "errores": sum(bool(r.error) for r in resultados),
        "metricas": {
            nombre: {"aprobados": sum(v), "total": len(v)} for nombre, v in sorted(metricas.items())
        },
        "llamadas_al_modelo": sum(r.llamadas_al_modelo for r in resultados),
        "tokens_entrada": entrada,
        "tokens_salida": salida,
        "costo_usd": costo,
        "costo_por_caso_usd": costo / len(resultados) if costo is not None and resultados else None,
        "segundos_por_turno_mediana": round(statistics.median(tiempos), 2) if tiempos else None,
        "segundos_por_turno_maximo": round(max(tiempos), 2) if tiempos else None,
    }
