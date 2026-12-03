"""Reglas de negocio del cambio de fecha de devolución.

Las reglas viven acá y no en el agente: aunque el modelo se equivoque o lo
engañen, la API rechaza cualquier cambio fuera de los límites.
"""

import uuid
from datetime import date, datetime, timedelta

from reservas.base import BaseReservas
from reservas.errores import ErrorDeNegocio, fechas_invalidas, reserva_no_encontrada
from reservas.modelos import Propuesta, Reserva
from reservas.precios import calcular_cotizacion


class PrecioCambiado(ErrorDeNegocio):
    """El precio cambió entre la propuesta y la confirmación. Lleva una propuesta nueva."""

    def __init__(self, propuesta: Propuesta) -> None:
        super().__init__(
            "precio_cambiado",
            "El precio cambió desde la propuesta. Hay que confirmar la propuesta nueva.",
            409,
        )
        self.propuesta = propuesta


EXTENSION_MAXIMA_DIAS = 7
CAMBIOS_POR_DIA = 3
VIGENCIA_PROPUESTA = timedelta(minutes=15)


def _validar(base: BaseReservas, reserva: Reserva, nueva: date, ahora: datetime) -> int:
    """Valida todas las reglas y devuelve el nuevo total. No modifica nada."""
    hoy = ahora.date()
    if reserva.estado(hoy) == "terminada":
        raise ErrorDeNegocio(
            "reserva_terminada", "La reserva ya terminó y no se puede cambiar.", 409
        )
    if nueva < hoy:
        raise fechas_invalidas("La nueva fecha de devolución no puede ser anterior a hoy.")
    if nueva == reserva.devolucion:
        raise fechas_invalidas("La nueva fecha es igual a la fecha de devolución actual.")
    if nueva <= reserva.retiro:
        raise ErrorDeNegocio(
            "minimo_un_dia", "La reserva debe conservar al menos un día de alquiler.", 422
        )
    if base.cambios_del_dia(reserva.codigo, hoy) >= CAMBIOS_POR_DIA:
        raise ErrorDeNegocio(
            "limite_diario_alcanzado",
            f"La reserva ya tuvo {CAMBIOS_POR_DIA} cambios hoy, que es el máximo por día.",
            409,
        )
    if (nueva - reserva.tope_extension_desde).days > EXTENSION_MAXIMA_DIAS:
        raise ErrorDeNegocio(
            "supera_extension",
            f"Extender más de {EXTENSION_MAXIMA_DIAS} días sobre la devolución original "
            "lo tiene que resolver una persona del equipo.",
            422,
        )
    nuevo_total = calcular_cotizacion(base.tarifa(reserva.categoria), reserva.retiro, nueva).total
    if nuevo_total < reserva.pagado:
        raise ErrorDeNegocio(
            "genera_reembolso",
            "El cambio implicaría devolver dinero y lo tiene que resolver una persona del equipo.",
            422,
        )
    if nueva > reserva.devolucion:
        libres = base.autos_disponibles(
            reserva.categoria, reserva.retiro, nueva, excluir_codigo=reserva.codigo
        )
        if reserva.auto_id not in {a.auto_id for a in libres}:
            raise ErrorDeNegocio(
                "sin_disponibilidad", "El auto no está disponible hasta esa fecha.", 409
            )
    return nuevo_total


def proponer_cambio(
    base: BaseReservas, cliente_id: str, codigo: str, nueva: date, ahora: datetime
) -> Propuesta:
    reserva = base.obtener_reserva(cliente_id, codigo)
    if reserva is None:
        raise reserva_no_encontrada()
    nuevo_total = _validar(base, reserva, nueva, ahora)
    propuesta = Propuesta(
        propuesta_id=uuid.uuid4().hex,
        codigo=reserva.codigo,
        devolucion_actual=reserva.devolucion,
        nueva_devolucion=nueva,
        total_actual=reserva.total,
        nuevo_total=nuevo_total,
        nuevo_saldo=nuevo_total - reserva.pagado,
        creada=ahora,
        vence=ahora + VIGENCIA_PROPUESTA,
        usada=False,
    )
    base.guardar_propuesta(propuesta)
    return propuesta


def confirmar_cambio(
    base: BaseReservas, cliente_id: str, propuesta_id: str, ahora: datetime
) -> Reserva:
    """Revalida todas las reglas y el precio, y aplica el cambio en una sola transacción.

    Si el precio cambió, no aplica nada: la propuesta vieja queda usada y se
    devuelve una nueva con el precio vigente dentro de `PrecioCambiado`.
    """
    nueva_propuesta: Propuesta | None = None
    with base.transaccion():
        propuesta = base.obtener_propuesta(cliente_id, propuesta_id)
        if propuesta is None:
            raise ErrorDeNegocio("propuesta_inexistente", "No existe esa propuesta.", 404)
        if propuesta.usada:
            raise ErrorDeNegocio("propuesta_usada", "La propuesta ya se usó.", 409)
        if ahora > propuesta.vence:
            raise ErrorDeNegocio(
                "propuesta_vencida", "La propuesta venció. Hay que pedir una nueva.", 410
            )
        reserva = base.obtener_reserva(cliente_id, propuesta.codigo)
        if reserva is None:
            raise reserva_no_encontrada()
        if reserva.devolucion != propuesta.devolucion_actual:
            raise ErrorDeNegocio(
                "propuesta_desactualizada",
                "La reserva cambió desde la propuesta. Hay que pedir una nueva.",
                409,
            )
        nuevo_total = _validar(base, reserva, propuesta.nueva_devolucion, ahora)
        base.marcar_propuesta_usada(propuesta.propuesta_id)
        if nuevo_total != propuesta.nuevo_total:
            nueva_propuesta = proponer_cambio(
                base, cliente_id, reserva.codigo, propuesta.nueva_devolucion, ahora
            )
        else:
            base.actualizar_devolucion(reserva.codigo, propuesta.nueva_devolucion, nuevo_total)
            base.registrar_cambio(reserva.codigo, ahora)
    if nueva_propuesta is not None:
        raise PrecioCambiado(nueva_propuesta)
    actualizada = base.obtener_reserva(cliente_id, propuesta.codigo)
    assert actualizada is not None
    return actualizada
