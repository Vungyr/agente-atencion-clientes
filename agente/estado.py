"""Estado de una conversación, compartido por el grafo y las herramientas."""

from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class PropuestaPendiente(TypedDict):
    id: str
    turno: int
    # Pasa a True cuando el turno en que se creó termina con una respuesta al cliente.
    # Sin eso no se puede confirmar: el cliente nunca vio la propuesta.
    mostrada: NotRequired[bool]
    # Reserva y fecha pedidas, para volver a proponer con el precio vigente si la propuesta
    # vence antes de que el cliente confirme.
    codigo: NotRequired[str]
    nueva_fecha: NotRequired[str]


class EstadoConversacion(TypedDict):
    cliente_id: str
    messages: Annotated[list[AnyMessage], add_messages]
    turno: NotRequired[int]
    propuesta_pendiente: NotRequired[PropuestaPendiente | None]
