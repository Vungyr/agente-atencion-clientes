"""Modelo simulado: devuelve respuestas fijas y registra lo que recibe."""

from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

Respuesta = AIMessage | Callable[[list[BaseMessage]], AIMessage]


class ModeloFalso(BaseChatModel):
    respuestas: list[Any] = Field(default_factory=list)
    llamadas: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "falso"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.llamadas.append(list(messages))
        if not self.respuestas:
            raise AssertionError("El modelo se llamó más veces de las previstas.")
        siguiente = self.respuestas.pop(0)
        mensaje = siguiente(list(messages)) if callable(siguiente) else siguiente
        return ChatResult(generations=[ChatGeneration(message=mensaje)])

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ModeloFalso":  # type: ignore[override]
        return self


def llamar(nombre: str, argumentos: dict[str, Any] | None = None, id_: str = "1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nombre, "args": argumentos or {}, "id": id_}])


def decir(texto: str) -> AIMessage:
    return AIMessage(content=texto)
