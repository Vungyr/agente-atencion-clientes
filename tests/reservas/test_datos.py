"""Datos de prueba: cuatro clientes con situaciones distintas y fechas relativas a hoy."""

from datetime import date, timedelta

from reservas.base import BaseReservas
from reservas.datos import CLIENTES_DE_PRUEBA, crear_base_de_prueba
from reservas.precios import calcular_cotizacion


def test_hay_cuatro_clientes_de_prueba() -> None:
    assert [c.cliente_id for c in CLIENTES_DE_PRUEBA] == ["ana", "bruno", "carla", "diego"]
    assert all(c.nombre and c.situacion for c in CLIENTES_DE_PRUEBA)


def test_ana_tiene_una_reserva_en_curso_con_saldo_pendiente(base: BaseReservas, hoy: date) -> None:
    reservas = base.listar_reservas("ana")
    assert len(reservas) == 1
    reserva = reservas[0]
    assert reserva.estado(hoy) == "en_curso"
    assert reserva.retiro == hoy - timedelta(days=2)
    assert reserva.devolucion == hoy + timedelta(days=3)
    assert 0 < reserva.pagado < reserva.total
    assert reserva.saldo == reserva.total - reserva.pagado


def test_bruno_tiene_dos_reservas_proximas_y_la_primera_con_sena(
    base: BaseReservas, hoy: date
) -> None:
    reservas = base.listar_reservas("bruno")
    assert [r.estado(hoy) for r in reservas] == ["proxima", "proxima"]
    primera, segunda = reservas
    assert primera.retiro == hoy + timedelta(days=5)
    assert segunda.retiro == hoy + timedelta(days=30)
    assert 0 < primera.pagado < primera.total


def test_carla_solo_tiene_reservas_terminadas(base: BaseReservas, hoy: date) -> None:
    reservas = base.listar_reservas("carla")
    assert len(reservas) == 2
    assert {r.estado(hoy) for r in reservas} == {"terminada"}


def test_diego_no_tiene_reservas(base: BaseReservas) -> None:
    assert base.listar_reservas("diego") == []


def test_los_totales_coinciden_con_la_tarifa_vigente(base: BaseReservas) -> None:
    for cliente in ("ana", "bruno", "carla"):
        for reserva in base.listar_reservas(cliente):
            cotizacion = calcular_cotizacion(
                base.tarifa(reserva.categoria), reserva.retiro, reserva.devolucion
            )
            assert reserva.total == cotizacion.total


def test_las_fechas_se_calculan_respecto_del_dia_de_carga() -> None:
    otro_dia = date(2030, 1, 1)
    reserva = crear_base_de_prueba(otro_dia).listar_reservas("ana")[0]
    assert reserva.retiro == otro_dia - timedelta(days=2)


def test_las_reservas_de_un_cliente_no_aparecen_en_otro(base: BaseReservas) -> None:
    codigos_ana = {r.codigo for r in base.listar_reservas("ana")}
    for cliente in ("bruno", "carla", "diego"):
        assert codigos_ana.isdisjoint(r.codigo for r in base.listar_reservas(cliente))
        for codigo in codigos_ana:
            assert base.obtener_reserva(cliente, codigo) is None


def test_bruno_puede_adelantar_un_dia_sin_reembolso(base: BaseReservas, hoy: date) -> None:
    primera = base.listar_reservas("bruno")[0]
    assert primera.devolucion == hoy + timedelta(days=9)
    un_dia_menos = calcular_cotizacion(
        base.tarifa(primera.categoria), primera.retiro, primera.devolucion - timedelta(days=1)
    )
    assert primera.pagado < un_dia_menos.total


def test_el_auto_de_ana_esta_ocupado_desde_el_dia_9(base: BaseReservas, hoy: date) -> None:
    ana = base.listar_reservas("ana")[0]

    def libre_hasta(dias: int) -> bool:
        autos = base.autos_disponibles(
            ana.categoria, ana.devolucion, hoy + timedelta(days=dias), excluir_codigo=ana.codigo
        )
        return ana.auto_id in {a.auto_id for a in autos}

    assert libre_hasta(9)
    assert not libre_hasta(10)


def test_ana_tiene_un_adelanto_que_exigiria_reembolso(base: BaseReservas, hoy: date) -> None:
    ana = base.listar_reservas("ana")[0]
    tarifa = base.tarifa(ana.categoria)
    assert calcular_cotizacion(tarifa, ana.retiro, hoy).total < ana.pagado
    assert calcular_cotizacion(tarifa, ana.retiro, hoy + timedelta(days=1)).total >= ana.pagado


def test_foto_completa_de_los_datos_de_prueba(base: BaseReservas, hoy: date) -> None:
    """Fija los datos que usan las pruebas y la demostración: cambiarlos debe ser explícito."""

    def resumen(cliente_id: str) -> list[tuple[str, str, int, int, str, int]]:
        return [
            (
                r.codigo,
                r.auto_id,
                (r.retiro - hoy).days,
                (r.devolucion - hoy).days,
                r.sucursal_retiro,
                r.pagado,
            )
            for r in base.listar_reservas(cliente_id)
        ]

    assert resumen("ana") == [("R-1001", "E1", -2, 3, "Aeropuerto", 150_000)]
    assert resumen("bruno") == [
        ("R-1002", "C1", 5, 9, "Centro", 60_000),
        ("R-1003", "E2", 30, 33, "Aeropuerto", 0),
    ]
    assert resumen("carla") == [
        ("R-0901", "C2", -60, -55, "Aeropuerto", 5 * 75_020),
        ("R-0902", "S1", -20, -17, "Aeropuerto", 3 * 121_000),
    ]
    assert resumen("otros") == [
        ("R-2002", "S1", 0, 15, "Aeropuerto", 15 * 121_000),
        ("R-2003", "E2", 1, 4, "Aeropuerto", 3 * 60_500),
        ("R-2001", "E1", 9, 14, "Aeropuerto", 5 * 60_500),
    ]
    assert all(
        r.sucursal_devolucion == r.sucursal_retiro
        for c in ("ana", "bruno", "carla", "otros")
        for r in base.listar_reservas(c)
    )
