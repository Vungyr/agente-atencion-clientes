"""Comprueba que el checkpointer de Redis guarda y recupera el estado con Redis 8.

Necesita un Redis 8 en localhost:6379, por eso lleva la marca `redis` y
`uv run pytest` la omite. Se corre con `uv run pytest -m redis`.
"""

import operator
import uuid
from typing import Annotated, TypedDict

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.redis import ShallowRedisSaver
from langgraph.graph import END, START, StateGraph

pytestmark = pytest.mark.redis

URL_REDIS = "redis://localhost:6379"
# Las claves de prueba vencen solas en Redis a los 5 minutos.
VENCIMIENTO = {"default_ttl": 5}


class Estado(TypedDict):
    mensajes: Annotated[list[str], operator.add]


def responder(estado: Estado) -> dict[str, list[str]]:
    return {"mensajes": [f"respuesta {len(estado['mensajes'])}"]}


def construir(saver: ShallowRedisSaver):
    grafo = StateGraph(Estado)
    grafo.add_node("responder", responder)
    grafo.add_edge(START, "responder")
    grafo.add_edge("responder", END)
    return grafo.compile(checkpointer=saver)


def test_el_estado_de_un_hilo_se_recupera_desde_redis() -> None:
    config: RunnableConfig = {"configurable": {"thread_id": f"prueba-{uuid.uuid4()}"}}

    with ShallowRedisSaver.from_conn_string(URL_REDIS, ttl=VENCIMIENTO) as saver:
        saver.setup()
        app = construir(saver)
        app.invoke({"mensajes": ["hola"]}, config)
        app.invoke({"mensajes": ["sigo aca"]}, config)

    with ShallowRedisSaver.from_conn_string(URL_REDIS, ttl=VENCIMIENTO) as saver_nuevo:
        estado = construir(saver_nuevo).get_state(config)

    assert estado.values["mensajes"] == ["hola", "respuesta 1", "sigo aca", "respuesta 3"]


def test_un_hilo_distinto_empieza_vacio() -> None:
    config: RunnableConfig = {"configurable": {"thread_id": f"prueba-{uuid.uuid4()}"}}

    with ShallowRedisSaver.from_conn_string(URL_REDIS, ttl=VENCIMIENTO) as saver:
        saver.setup()
        estado = construir(saver).get_state(config)

    assert estado.values == {}
