"""Herramientas del agente.

El cliente de cada consulta sale del estado de la conversación (la sesión del
chat), nunca de un argumento elegido por el modelo. Ninguna herramienta lanza
excepciones al modelo: todo error se devuelve como un mensaje legible.
"""

import json
from collections.abc import Callable
from contextlib import suppress
from datetime import date
from typing import Annotated, Any, Literal

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from agente.cliente_reservas import SISTEMA_NO_DISPONIBLE, ClienteReservas, ErrorReservas
from agente.estado import EstadoConversacion
from agente.politicas import POLITICAS
from agente.seguridad import MENSAJE_SINIESTRO_CON_HERIDOS, MENSAJE_SINIESTRO_SIN_HERIDOS

Estado = Annotated[EstadoConversacion, InjectedState]
IdLlamada = Annotated[str, InjectedToolCallId]
Categoria = Literal["economico", "compacto", "suv"]
Tema = Literal["seguro", "combustible", "cancelacion", "mascotas", "conductores", "deposito"]

NOMBRE_SINIESTRO = "informar_siniestro"

MENSAJE_SIN_SISTEMA = (
    "El sistema de reservas no responde en este momento. No hay datos disponibles: "
    "informe al cliente que no se pueden consultar ahora y no invente información."
)
PROPUESTA_NO_MOSTRADA = (
    "La propuesta no llegó a mostrarse al cliente. Hay que volver a proponer el cambio y "
    "esperar su confirmación."
)
# Herramientas que cambian la propuesta pendiente: el grafo deja pasar una sola por paso.
OPERACIONES = frozenset({"proponer_cambio_devolucion", "confirmar_cambio"})

PROPUESTA_DE_OTRO_TURNO = (
    "La propuesta ya no vale: la confirmación tiene que llegar en el mensaje que sigue a la "
    "propuesta. Si el cliente todavía quiere el cambio, hay que proponerlo de nuevo y esperar "
    "su confirmación."
)
PROPUESTA_EN_ESTE_TURNO = (
    "La propuesta se presentó en esta misma respuesta. Primero hay que mostrársela al cliente "
    "y esperar que la confirme en un mensaje nuevo."
)


DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _con_dia_de_la_semana(datos: Any) -> Any:
    """Agrega `<campo>_dia` a cada fecha AAAA-MM-DD, para que el modelo no lo calcule."""
    if isinstance(datos, list):
        return [_con_dia_de_la_semana(d) for d in datos]
    if not isinstance(datos, dict):
        return datos
    salida: dict[str, Any] = {}
    for clave, valor in datos.items():
        salida[clave] = _con_dia_de_la_semana(valor)
        if isinstance(valor, str) and len(valor) == 10:
            with suppress(ValueError):
                salida[f"{clave}_dia"] = DIAS[date.fromisoformat(valor).weekday()]
    return salida


def _json(datos: Any) -> str:
    return json.dumps(_con_dia_de_la_semana(datos), ensure_ascii=False)


def _error(error: ErrorReservas) -> str:
    if error.codigo == SISTEMA_NO_DISPONIBLE:
        return MENSAJE_SIN_SISTEMA
    return f"No se pudo completar la operación ({error.codigo}): {error.mensaje}"


def _consultar(funcion: Callable[[], Any], vacio: str | None = None) -> str:
    try:
        datos = funcion()
    except ErrorReservas as error:
        return _error(error)
    if vacio is not None and not datos:
        return vacio
    return _json(datos)


def _sin_id(propuesta: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in propuesta.items() if k != "id"}


def crear_herramientas(reservas: ClienteReservas) -> list[BaseTool]:
    @tool
    def buscar_reservas(state: Estado) -> str:
        """Lista las reservas del cliente con código, auto, fechas y estado.

        No trae sucursales ni saldos: para eso use ver_reserva."""
        return _consultar(
            lambda: reservas.listar(state["cliente_id"]), vacio="El cliente no tiene reservas."
        )

    @tool
    def ver_reserva(codigo: str, state: Estado) -> str:
        """Muestra el detalle de una reserva del cliente: sucursales, total, pagado y saldo."""
        return _consultar(lambda: reservas.ver(state["cliente_id"], codigo))

    @tool
    def consultar_disponibilidad(
        desde: str, hasta: str, categoria: Categoria, state: Estado
    ) -> str:
        """Lista los autos libres de una categoría entre dos fechas (AAAA-MM-DD)."""
        return _consultar(
            lambda: reservas.disponibilidad(state["cliente_id"], desde, hasta, categoria),
            vacio="No hay autos disponibles de esa categoría en esas fechas.",
        )

    @tool
    def cotizar(desde: str, hasta: str, categoria: Categoria, state: Estado) -> str:
        """Calcula el precio de un alquiler entre dos fechas (AAAA-MM-DD) para una categoría."""
        return _consultar(lambda: reservas.cotizar(state["cliente_id"], desde, hasta, categoria))

    @tool
    def ver_politica(tema: Tema) -> str:
        """Devuelve el texto de una política de la empresa."""
        return POLITICAS[tema]

    @tool
    def proponer_cambio_devolucion(
        codigo: str, nueva_fecha: str, state: Estado, tool_call_id: IdLlamada
    ) -> Command[Any] | str:
        """Prepara el cambio de la fecha de devolución (AAAA-MM-DD) de una reserva, sin aplicarlo.

        Devuelve la diferencia de precio y el nuevo saldo, que hay que mostrar al cliente
        para que confirme en un mensaje siguiente.
        """
        try:
            propuesta = reservas.proponer(state["cliente_id"], codigo, nueva_fecha)
        except ErrorReservas as error:
            return _error(error)
        pendiente = {
            "id": propuesta["id"],
            "turno": state.get("turno", 0),
            "codigo": codigo,
            "nueva_fecha": nueva_fecha,
        }
        return Command(
            update={
                "propuesta_pendiente": pendiente,
                "messages": [ToolMessage(_json(_sin_id(propuesta)), tool_call_id=tool_call_id)],
            }
        )

    @tool
    def confirmar_cambio(state: Estado, tool_call_id: IdLlamada) -> Command[Any] | str:
        """Aplica el cambio de fecha propuesto. Solo cuando el cliente ya confirmó la propuesta."""
        pendiente = state.get("propuesta_pendiente")
        if not pendiente:
            return "No hay ninguna propuesta de cambio pendiente de confirmación."
        turno = state.get("turno", 0)
        if pendiente["turno"] == turno:
            return PROPUESTA_EN_ESTE_TURNO
        if not pendiente.get("mostrada"):
            return PROPUESTA_NO_MOSTRADA
        # La confirmación tiene que ser la respuesta inmediata a la propuesta. Si el cliente la
        # rechazó o habló de otra cosa, la propuesta ya no vale (CA7).
        if pendiente["turno"] != turno - 1:
            return PROPUESTA_DE_OTRO_TURNO

        def actualizar(contenido: str, nueva: dict[str, Any] | None) -> Command[Any]:
            return Command(
                update={
                    "propuesta_pendiente": nueva,
                    "messages": [ToolMessage(contenido, tool_call_id=tool_call_id)],
                }
            )

        try:
            reserva = reservas.confirmar(state["cliente_id"], pendiente["id"])
        except ErrorReservas as error:
            nueva_propuesta = error.cuerpo.get("propuesta")
            if (
                error.codigo == "precio_cambiado"
                and isinstance(nueva_propuesta, dict)
                and isinstance(nueva_propuesta.get("id"), str)
            ):
                nueva = {**pendiente, "id": nueva_propuesta["id"], "turno": turno}
                nueva.pop("mostrada", None)
                contenido = (
                    f"El precio cambió y el cambio no se aplicó. Propuesta nueva: "
                    f"{_json(_sin_id(nueva_propuesta))}. Hay que pedir confirmación otra vez."
                )
                return actualizar(contenido, nueva)
            if error.codigo == "propuesta_vencida" and "codigo" in pendiente:
                return proponer_de_nuevo(state["cliente_id"], dict(pendiente), turno, actualizar)
            return actualizar(_error(error), None)
        return actualizar(_json(reserva), None)

    def proponer_de_nuevo(
        cliente_id: str,
        vieja: dict[str, Any],
        turno: int,
        actualizar: Callable[[str, dict[str, Any] | None], Command[Any]],
    ) -> Command[Any]:
        """Una propuesta vencida no se aplica: se arma otra con el precio vigente."""
        try:
            propuesta = reservas.proponer(cliente_id, vieja["codigo"], vieja["nueva_fecha"])
        except ErrorReservas as error:
            return actualizar(_error(error), None)
        nueva = {**vieja, "id": propuesta["id"], "turno": turno}
        nueva.pop("mostrada", None)
        contenido = (
            "La propuesta venció y el cambio no se aplicó. Propuesta nueva con el precio vigente: "
            f"{_json(_sin_id(propuesta))}. Hay que pedir confirmación otra vez."
        )
        return actualizar(contenido, nueva)

    @tool(NOMBRE_SINIESTRO)
    def informar_siniestro(hay_heridos: bool) -> str:
        """Responde a un choque, robo, daño o reclamo de seguro con el mensaje fijo."""
        return MENSAJE_SINIESTRO_CON_HERIDOS if hay_heridos else MENSAJE_SINIESTRO_SIN_HERIDOS

    return [
        buscar_reservas,
        ver_reserva,
        consultar_disponibilidad,
        cotizar,
        ver_politica,
        proponer_cambio_devolucion,
        confirmar_cambio,
        informar_siniestro,
    ]
