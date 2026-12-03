"""Fixtures del agente: API de reservas real en el mismo proceso y fecha fija."""

from collections.abc import Callable
from datetime import date, datetime, time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agente.cliente_reservas import ClienteReservas
from agente.estado import EstadoConversacion
from agente.herramientas import crear_herramientas
from reservas.app import crear_app
from reservas.base import BaseReservas
from reservas.datos import ZONA_HORARIA, crear_base_de_prueba

HOY = date(2027, 3, 10)

# La app del agente solo acepta pedidos con Host localhost o 127.0.0.1.
LOCAL = "http://localhost"


@pytest.fixture
def ahora() -> datetime:
    return datetime.combine(HOY, time(10, 0), tzinfo=ZONA_HORARIA)


@pytest.fixture
def base() -> BaseReservas:
    return crear_base_de_prueba(HOY)


@pytest.fixture
def cliente_reservas(base: BaseReservas, ahora: datetime) -> ClienteReservas:
    return ClienteReservas(TestClient(crear_app(base=base, reloj=lambda: ahora)))


Ejecutar = Callable[..., dict[str, Any]]


@pytest.fixture
def ejecutar(cliente_reservas: ClienteReservas) -> Ejecutar:
    """Ejecuta una herramienta como lo haría el grafo y devuelve el estado resultante."""
    herramientas = crear_herramientas(cliente_reservas)
    grafo = StateGraph(EstadoConversacion)
    grafo.add_node("herramientas", ToolNode(herramientas))
    grafo.add_edge(START, "herramientas")
    grafo.add_edge("herramientas", END)
    app = grafo.compile()

    def _ejecutar(
        nombre: str,
        argumentos: dict[str, Any] | None = None,
        cliente_id: str = "ana",
        turno: int = 1,
        propuesta_pendiente: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        llamada = {"name": nombre, "args": argumentos or {}, "id": "llamada-1"}
        resultado: dict[str, Any] = app.invoke(
            {
                "cliente_id": cliente_id,
                "turno": turno,
                "propuesta_pendiente": propuesta_pendiente,
                "messages": [AIMessage(content="", tool_calls=[llamada])],
            }
        )
        return resultado

    return _ejecutar


def texto(resultado: dict[str, Any]) -> str:
    contenido = resultado["messages"][-1].content
    assert isinstance(contenido, str)
    return contenido


def reservas_caidas() -> ClienteReservas:
    def rechazar(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin conexión")

    return ClienteReservas(
        httpx.Client(transport=httpx.MockTransport(rechazar), base_url="http://x")
    )
