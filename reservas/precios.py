"""Cálculo de precios. Es el único lugar donde se hacen cuentas de dinero."""

from dataclasses import dataclass
from datetime import date

from reservas.modelos import Tarifa


@dataclass(frozen=True)
class Cotizacion:
    dias: int
    precio_diario: int
    subtotal: int
    seguro: int
    impuestos: int
    total: int


def calcular_cotizacion(tarifa: Tarifa, desde: date, hasta: date) -> Cotizacion:
    """Cotiza un alquiler entre dos fechas. Los importes son pesos enteros.

    Se cobra un día por cada noche: retirar el 10 y devolver el 12 son 2 días.
    """
    dias = (hasta - desde).days
    if dias < 1:
        raise ValueError("la devolución debe ser posterior al retiro")
    subtotal = dias * tarifa.precio_diario
    seguro = dias * tarifa.seguro_diario
    impuestos = (subtotal + seguro) * tarifa.impuestos_porcentaje // 100
    return Cotizacion(
        dias=dias,
        precio_diario=tarifa.precio_diario,
        subtotal=subtotal,
        seguro=seguro,
        impuestos=impuestos,
        total=subtotal + seguro + impuestos,
    )
