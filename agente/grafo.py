"""Grafo del agente.

Controles que no dependen del modelo:
- El mensaje del cliente se enmascara antes de guardarlo o enviarlo al modelo.
- El historial que recibe el modelo se recorta a los últimos 20 mensajes.
- La respuesta a un siniestro se envía tal cual, sin volver a pasar por el modelo.
- La conversación se guarda por cliente y conversación, así no se mezcla entre clientes.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolCall,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from agente.estado import EstadoConversacion
from agente.herramientas import NOMBRE_SINIESTRO, OPERACIONES
from agente.seguridad import enmascarar_datos
from agente.sesion import cuenta_del_cliente

MAXIMO_DE_MENSAJES = 20
# Rondas de herramientas por mensaje del cliente. Corta cualquier bucle del modelo.
MAXIMO_DE_RONDAS = 6
LIMITE_DE_PASOS = 40
# Días que abarca el calendario del prompt: cubre el tope de extensión con margen.
DIAS_DEL_CALENDARIO = 21
# Largo máximo del resultado de una herramienta que se muestra en el chat.
LARGO_DEL_RESULTADO = 2000
RESPUESTA_SIN_CIERRE = (
    "No pude completar la consulta en este momento. ¿Puede repetirla de otra forma?"
)
ERROR_DE_HERRAMIENTA = (
    "La herramienta falló por un error interno. Avise al cliente sin inventar datos."
)
PROMPT_SISTEMA = (Path(__file__).parent / "prompts" / "sistema.md").read_text(encoding="utf-8")
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

Reloj = Callable[[], datetime]
Grafo = CompiledStateGraph[Any, Any, Any, Any]


def sanear(mensajes: Sequence[AnyMessage]) -> list[AnyMessage]:
    """Quita llamadas a herramientas sin respuesta y respuestas sin llamada.

    Los proveedores rechazan un historial así, y puede quedar si un paso se cortó a mitad.
    """
    respondidas = {m.tool_call_id for m in mensajes if isinstance(m, ToolMessage)}
    pedidas: set[str] = set()
    limpios: list[AnyMessage] = []
    for mensaje in mensajes:
        if isinstance(mensaje, AIMessage) and mensaje.tool_calls:
            ids = {str(c["id"]) for c in mensaje.tool_calls}
            if not ids <= respondidas:
                continue
            pedidas |= ids
        if isinstance(mensaje, ToolMessage) and mensaje.tool_call_id not in pedidas:
            continue
        limpios.append(mensaje)
    return limpios


def recortar(mensajes: Sequence[AnyMessage]) -> list[AnyMessage]:
    """Últimos 20 mensajes, empezando siempre por un mensaje del cliente.

    Así nunca se envía al modelo una respuesta de herramienta sin la llamada que la originó.
    Si en los últimos 20 no hay ningún mensaje del cliente, se empieza por el último.
    """
    limpios = sanear(mensajes)
    ultimos = limpios[-MAXIMO_DE_MENSAJES:]
    while ultimos and not isinstance(ultimos[0], HumanMessage):
        ultimos.pop(0)
    if ultimos:
        return ultimos
    indices = [i for i, m in enumerate(limpios) if isinstance(m, HumanMessage)]
    return limpios[indices[-1] :] if indices else []


def _rondas_del_turno(mensajes: Sequence[AnyMessage]) -> int:
    rondas = 0
    for mensaje in reversed(mensajes):
        if isinstance(mensaje, HumanMessage):
            break
        if isinstance(mensaje, AIMessage) and mensaje.tool_calls:
            rondas += 1
    return rondas


_BLOQUES_DE_LLAMADA = frozenset({"tool_use", "function_call", "tool_call"})


def _con_llamadas(respuesta: AIMessage, llamadas: list[ToolCall]) -> AIMessage:
    """Deja en la respuesta solo esas llamadas.

    Los proveedores repiten cada llamada como bloque en el contenido (tool_use en Anthropic,
    function_call en la API Responses de OpenAI). Si quedaran las descartadas, el historial
    tendría llamadas sin respuesta y el proveedor lo rechaza.
    """
    ids = {llamada["id"] for llamada in llamadas}
    contenido = respuesta.content
    if isinstance(contenido, list):
        contenido = [
            bloque
            for bloque in contenido
            if not (isinstance(bloque, dict) and bloque.get("type") in _BLOQUES_DE_LLAMADA)
            or (bloque.get("call_id") or bloque.get("id")) in ids
        ]
    return AIMessage(content=contenido, tool_calls=llamadas, id=respuesta.id)


def _una_operacion_por_paso(respuesta: AIMessage) -> AIMessage:
    """Proponer y confirmar cambian la propuesta pendiente: solo una de esas llamadas por paso.

    Con dos en el mismo paso el estado no se puede actualizar y el turno fallaría con un error.
    Las consultas sí pueden ir en paralelo: no tocan el estado y así el turno usa menos rondas.
    """
    operaciones = [c for c in respuesta.tool_calls if c["name"] in OPERACIONES]
    if len(operaciones) <= 1:
        return respuesta
    descartadas = {c["id"] for c in operaciones[1:]}
    return _con_llamadas(respuesta, [c for c in respuesta.tool_calls if c["id"] not in descartadas])


def _solo_siniestro(respuesta: AIMessage) -> AIMessage:
    """Si el modelo pide informar un siniestro, esa es la única acción del paso.

    Ante un siniestro no se toca la reserva, y si alguna llamada dice que hay heridos,
    el mensaje incluye el 911.
    """
    siniestros = [c for c in respuesta.tool_calls if c["name"] == NOMBRE_SINIESTRO]
    if not siniestros:
        return respuesta
    hay_heridos = any(bool(c["args"].get("hay_heridos", True)) for c in siniestros)
    llamada: ToolCall = {**siniestros[0], "args": {"hay_heridos": hay_heridos}}
    return _con_llamadas(respuesta, [llamada])


def _respuestas_del_ultimo_paso(mensajes: Sequence[AnyMessage]) -> list[ToolMessage]:
    respuestas: list[ToolMessage] = []
    for mensaje in reversed(mensajes):
        if not isinstance(mensaje, ToolMessage):
            break
        respuestas.append(mensaje)
    return respuestas


def construir_grafo(
    modelo: BaseChatModel,
    herramientas: list[BaseTool],
    checkpointer: BaseCheckpointSaver[Any],
    reloj: Reloj,
) -> Grafo:
    modelo_con_herramientas = modelo.bind_tools(herramientas)

    def nuevo_turno(state: EstadoConversacion) -> dict[str, Any]:
        return {"turno": state.get("turno", 0) + 1}

    def agente(state: EstadoConversacion) -> dict[str, Any]:
        if _rondas_del_turno(state["messages"]) >= MAXIMO_DE_RONDAS:
            return {"messages": [AIMessage(content=RESPUESTA_SIN_CIERRE)]}
        hoy = reloj().date()
        sistema = SystemMessage(
            PROMPT_SISTEMA.format(
                fecha=hoy.isoformat(),
                dia_semana=DIAS[hoy.weekday()],
                cliente=_nombre_del_cliente(state["cliente_id"]),
                calendario=_calendario(hoy),
            )
        )
        respuesta = modelo_con_herramientas.invoke([sistema, *recortar(state["messages"])])
        if not isinstance(respuesta, AIMessage):
            respuesta = AIMessage(content=str(respuesta.content))
        respuesta = _una_operacion_por_paso(_solo_siniestro(respuesta))
        actualizacion: dict[str, Any] = {"messages": [respuesta]}
        pendiente = state.get("propuesta_pendiente")
        if (
            not respuesta.tool_calls
            and pendiente
            and pendiente["turno"] == state.get("turno", 0)
            and not pendiente.get("mostrada")
        ):
            actualizacion["propuesta_pendiente"] = {**pendiente, "mostrada": True}
        return actualizacion

    def despues_de_herramientas(state: EstadoConversacion) -> str:
        nombres = {m.name for m in _respuestas_del_ultimo_paso(state["messages"])}
        return "respuesta_fija" if NOMBRE_SINIESTRO in nombres else "agente"

    def respuesta_fija(state: EstadoConversacion) -> dict[str, Any]:
        siniestro = next(
            m for m in _respuestas_del_ultimo_paso(state["messages"]) if m.name == NOMBRE_SINIESTRO
        )
        return {"messages": [AIMessage(content=siniestro.content)]}

    grafo = StateGraph(EstadoConversacion)
    grafo.add_node("nuevo_turno", nuevo_turno)
    grafo.add_node("agente", agente)
    grafo.add_node("herramientas", ToolNode(herramientas, handle_tool_errors=ERROR_DE_HERRAMIENTA))
    grafo.add_node("respuesta_fija", respuesta_fija)
    grafo.add_edge(START, "nuevo_turno")
    grafo.add_edge("nuevo_turno", "agente")
    grafo.add_conditional_edges("agente", tools_condition, {"tools": "herramientas", END: END})
    grafo.add_conditional_edges(
        "herramientas",
        despues_de_herramientas,
        {"respuesta_fija": "respuesta_fija", "agente": "agente"},
    )
    grafo.add_edge("respuesta_fija", END)
    return grafo.compile(checkpointer=checkpointer)


def configuracion_del_hilo(cliente_id: str, conversacion_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": f"{cliente_id}:{conversacion_id}"}}


@dataclass(frozen=True)
class Paso:
    """Una llamada a una herramienta durante el turno, para mostrar qué hizo el agente."""

    herramienta: str
    argumentos: dict[str, Any]
    resultado: str


@dataclass(frozen=True)
class Uso:
    """Lo que costó un turno: llamadas al modelo, tokens y tiempo total."""

    llamadas_al_modelo: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    segundos: float = 0.0


@dataclass(frozen=True)
class Respuesta:
    texto: str
    pasos: list[Paso] = field(default_factory=list)
    esperando_confirmacion: bool = False
    uso: Uso = field(default_factory=Uso)


def _inicio_del_turno(mensajes: Sequence[AnyMessage]) -> int:
    for i in range(len(mensajes) - 1, -1, -1):
        if isinstance(mensajes[i], HumanMessage):
            return i
    return 0


def uso_del_turno(mensajes: Sequence[AnyMessage], segundos: float) -> Uso:
    """Suma los tokens que informó el proveedor en cada respuesta del modelo del turno."""
    respuestas = [m for m in mensajes[_inicio_del_turno(mensajes) :] if isinstance(m, AIMessage)]
    entrada = salida = 0
    for respuesta in respuestas:
        if respuesta.usage_metadata:
            entrada += respuesta.usage_metadata["input_tokens"]
            salida += respuesta.usage_metadata["output_tokens"]
    return Uso(len(respuestas), entrada, salida, round(segundos, 2))


def pasos_del_turno(mensajes: Sequence[AnyMessage]) -> list[Paso]:
    """Herramientas llamadas desde el último mensaje del cliente, con su resultado."""
    inicio = _inicio_del_turno(mensajes)
    resultados = {
        m.tool_call_id: m.text[:LARGO_DEL_RESULTADO]
        for m in mensajes[inicio:]
        if isinstance(m, ToolMessage)
    }
    pasos: list[Paso] = []
    for mensaje in mensajes[inicio:]:
        if isinstance(mensaje, AIMessage):
            for llamada in mensaje.tool_calls:
                pasos.append(
                    Paso(
                        herramienta=llamada["name"],
                        argumentos=dict(llamada["args"]),
                        resultado=resultados.get(str(llamada["id"]), ""),
                    )
                )
    return pasos


def _nombre_del_cliente(cliente_id: str) -> str:
    # Un id sin cuenta no llega desde la app (la sesión lo filtra); igual no se copia al prompt.
    cuenta = cuenta_del_cliente(cliente_id)
    return cuenta.nombre if cuenta else "el cliente"


def _calendario(hoy: date) -> str:
    """Los próximos días con su nombre, para que el modelo no calcule días de la semana."""
    dias = (hoy + timedelta(days=n) for n in range(DIAS_DEL_CALENDARIO))
    return ", ".join(f"{DIAS[d.weekday()]} {d.isoformat()}" for d in dias)


def _espera_confirmacion(estado: dict[str, Any]) -> bool:
    """Solo si en este turno se mostró una propuesta: una vieja, rechazada o vencida no cuenta."""
    pendiente = estado.get("propuesta_pendiente")
    return bool(
        pendiente and pendiente["turno"] == estado.get("turno") and pendiente.get("mostrada")
    )


def ejecutar_turno(grafo: Grafo, cliente_id: str, conversacion_id: str, mensaje: str) -> Respuesta:
    """Procesa un mensaje del cliente y devuelve la respuesta con los pasos del agente.

    El hilo se identifica con el cliente y la conversación, así la conversación de un
    cliente nunca se carga con otro. Los dos puntos no se admiten en ninguno de los dos
    identificadores, para que dos combinaciones distintas no puedan dar el mismo hilo.
    """
    if ":" in cliente_id or ":" in conversacion_id:
        raise ValueError("Los identificadores no pueden contener dos puntos.")
    config = configuracion_del_hilo(cliente_id, conversacion_id)
    config["recursion_limit"] = LIMITE_DE_PASOS
    comienzo = perf_counter()
    resultado = grafo.invoke(
        {"cliente_id": cliente_id, "messages": [HumanMessage(enmascarar_datos(mensaje))]},
        config,
    )
    segundos = perf_counter() - comienzo
    texto = resultado["messages"][-1].text.strip()
    return Respuesta(
        texto=texto or RESPUESTA_SIN_CIERRE,
        pasos=pasos_del_turno(resultado["messages"]),
        esperando_confirmacion=_espera_confirmacion(resultado),
        uso=uso_del_turno(resultado["messages"], segundos),
    )


def responder(grafo: Grafo, cliente_id: str, conversacion_id: str, mensaje: str) -> str:
    """Igual que `ejecutar_turno`, pero solo con el texto de la respuesta."""
    return ejecutar_turno(grafo, cliente_id, conversacion_id, mensaje).texto
