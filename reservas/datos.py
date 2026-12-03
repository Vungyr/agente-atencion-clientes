"""Datos de prueba de la empresa ficticia, con fechas relativas al día de carga."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from reservas.base import BaseReservas
from reservas.modelos import Auto, Categoria, Cliente, Reserva, Tarifa
from reservas.precios import calcular_cotizacion

ZONA_HORARIA = ZoneInfo("America/Argentina/Buenos_Aires")

CLIENTES_DE_PRUEBA: tuple[Cliente, ...] = (
    Cliente("ana", "Ana", "Reserva en curso con saldo pendiente"),
    Cliente("bruno", "Bruno", "Dos reservas próximas"),
    Cliente("carla", "Carla", "Solo reservas terminadas"),
    Cliente("diego", "Diego", "Sin reservas"),
)

# Dueño de las reservas que solo ocupan autos para que haya fechas sin disponibilidad.
CLIENTE_OCUPACION = Cliente("otros", "Otros clientes", "Ocupación de la flota")

TARIFAS: tuple[Tarifa, ...] = (
    Tarifa("economico", precio_diario=40_000, seguro_diario=10_000, impuestos_porcentaje=21),
    Tarifa("compacto", precio_diario=50_000, seguro_diario=12_000, impuestos_porcentaje=21),
    Tarifa("suv", precio_diario=80_000, seguro_diario=20_000, impuestos_porcentaje=21),
)

AUTOS: tuple[Auto, ...] = (
    Auto("E1", "Fiat Cronos", "economico", "AF123KD"),
    Auto("E2", "Chevrolet Onix", "economico", "AG456LM"),
    Auto("C1", "Toyota Yaris", "compacto", "AE789PQ"),
    Auto("C2", "Volkswagen Polo", "compacto", "AH012RS"),
    Auto("S1", "Jeep Compass", "suv", "AD345TV"),
)

SUCURSALES = ("Aeropuerto", "Centro")


def crear_base_de_prueba(hoy: date) -> BaseReservas:
    base = BaseReservas()
    for cliente in (*CLIENTES_DE_PRUEBA, CLIENTE_OCUPACION):
        base.agregar_cliente(cliente)
    for tarifa in TARIFAS:
        base.guardar_tarifa(tarifa)
    for auto in AUTOS:
        base.agregar_auto(auto)

    modelos = {a.auto_id: a for a in AUTOS}

    def reservar(
        codigo: str,
        cliente_id: str,
        auto_id: str,
        desde: int,
        hasta: int,
        pagado: int | None = None,
        sucursal: str = "Aeropuerto",
    ) -> None:
        auto = modelos[auto_id]
        categoria: Categoria = auto.categoria
        retiro = hoy + timedelta(days=desde)
        devolucion = hoy + timedelta(days=hasta)
        total = calcular_cotizacion(base.tarifa(categoria), retiro, devolucion).total
        base.agregar_reserva(
            Reserva(
                codigo=codigo,
                cliente_id=cliente_id,
                auto_id=auto_id,
                modelo=auto.modelo,
                categoria=categoria,
                retiro=retiro,
                sucursal_retiro=sucursal,
                devolucion=devolucion,
                sucursal_devolucion=sucursal,
                total=total,
                pagado=total if pagado is None else pagado,
            )
        )

    reservar("R-1001", "ana", "E1", -2, 3, pagado=150_000)
    reservar("R-1002", "bruno", "C1", 5, 9, pagado=60_000, sucursal="Centro")
    reservar("R-1003", "bruno", "E2", 30, 33, pagado=0)
    reservar("R-0901", "carla", "C2", -60, -55)
    reservar("R-0902", "carla", "S1", -20, -17)

    # Ocupación de la flota: el auto de Ana está tomado desde el día 9,
    # la camioneta no está libre en las próximas dos semanas y el Onix,
    # del día 1 al 4.
    reservar("R-2001", "otros", "E1", 9, 14)
    reservar("R-2002", "otros", "S1", 0, 15)
    reservar("R-2003", "otros", "E2", 1, 4)
    return base
