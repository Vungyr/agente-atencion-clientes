"""Bordes del estado de una reserva y propiedades del cálculo de precios."""

from datetime import date, timedelta

import pytest

from reservas.datos import TARIFAS
from reservas.modelos import Reserva, Tarifa
from reservas.precios import calcular_cotizacion

RETIRO = date(2027, 3, 10)
DEVOLUCION = date(2027, 3, 15)


def reserva() -> Reserva:
    return Reserva(
        codigo="R-1",
        cliente_id="ana",
        auto_id="E1",
        modelo="Fiat Cronos",
        categoria="economico",
        retiro=RETIRO,
        sucursal_retiro="Aeropuerto",
        devolucion=DEVOLUCION,
        sucursal_devolucion="Aeropuerto",
        total=100,
        pagado=40,
    )


@pytest.mark.parametrize(
    ("hoy", "estado"),
    [
        (RETIRO - timedelta(days=1), "proxima"),
        (RETIRO, "en_curso"),
        (DEVOLUCION, "en_curso"),
        (DEVOLUCION + timedelta(days=1), "terminada"),
    ],
)
def test_estado_en_los_bordes(hoy: date, estado: str) -> None:
    assert reserva().estado(hoy) == estado


def test_el_saldo_es_total_menos_pagado() -> None:
    assert reserva().saldo == 60


def test_cotizacion_de_un_dia_economico() -> None:
    tarifa = Tarifa(
        "economico", precio_diario=40_000, seguro_diario=10_000, impuestos_porcentaje=21
    )
    c = calcular_cotizacion(tarifa, RETIRO, RETIRO + timedelta(days=1))
    assert (c.dias, c.subtotal, c.seguro, c.impuestos, c.total) == (
        1,
        40_000,
        10_000,
        10_500,
        60_500,
    )


@pytest.mark.parametrize("tarifa", TARIFAS, ids=lambda t: t.categoria)
def test_cada_dia_cuesta_lo_mismo(tarifa: Tarifa) -> None:
    un_dia = calcular_cotizacion(tarifa, RETIRO, RETIRO + timedelta(days=1)).total
    for dias in range(2, 15):
        total = calcular_cotizacion(tarifa, RETIRO, RETIRO + timedelta(days=dias)).total
        anterior = calcular_cotizacion(tarifa, RETIRO, RETIRO + timedelta(days=dias - 1)).total
        assert total - anterior == un_dia


@pytest.mark.parametrize("dias", [0, -1])
def test_cotizar_sin_dias_de_alquiler_falla(dias: int) -> None:
    with pytest.raises(ValueError):
        calcular_cotizacion(TARIFAS[0], RETIRO, RETIRO + timedelta(days=dias))
