"""Contrato de la confirmación de un cambio: revalida, recalcula el precio y aplica todo junto."""

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from reservas.app import crear_app
from reservas.base import BaseReservas
from reservas.datos import ZONA_HORARIA
from reservas.modelos import Reserva, Tarifa
from reservas.precios import calcular_cotizacion
from tests.reservas.conftest import encabezado
from tests.reservas.test_consultas import assert_error, dia


class Reloj:
    """Reloj que la prueba puede adelantar."""

    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora

    def __call__(self) -> datetime:
        return self.ahora


@pytest.fixture
def reloj(ahora: datetime) -> Reloj:
    return Reloj(ahora)


@pytest.fixture
def http(base: BaseReservas, reloj: Reloj) -> TestClient:
    return TestClient(crear_app(base=base, reloj=reloj))


def proponer(http: TestClient, cliente_id: str, codigo: str, nueva: str) -> str:
    respuesta = http.post(
        f"/reservas/{codigo}/propuestas",
        json={"nueva_devolucion": nueva},
        headers=encabezado(cliente_id),
    )
    assert respuesta.status_code == 201, respuesta.text
    propuesta_id: str = respuesta.json()["id"]
    return propuesta_id


def confirmar(http: TestClient, cliente_id: str, propuesta_id: str) -> Response:
    return http.post(f"/propuestas/{propuesta_id}/confirmacion", headers=encabezado(cliente_id))


def reserva(http: TestClient, cliente_id: str, codigo: str) -> dict[str, object]:
    datos: dict[str, object] = http.get(
        f"/reservas/{codigo}", headers=encabezado(cliente_id)
    ).json()
    return datos


def test_confirmar_aplica_la_nueva_fecha_y_el_nuevo_saldo(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))

    respuesta = confirmar(http, "ana", propuesta_id)

    assert respuesta.status_code == 200
    assert respuesta.json()["devolucion"] == dia(hoy, 5)
    assert respuesta.json()["total"] == 423_500
    assert respuesta.json()["saldo"] == 273_500
    assert reserva(http, "ana", "R-1001") == respuesta.json()
    assert base.cambios_del_dia("R-1001", hoy) == 1


def test_bruno_adelanta_un_dia_y_el_saldo_baja_un_dia_de_alquiler(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    antes = reserva(http, "bruno", "R-1002")
    propuesta_id = proponer(http, "bruno", "R-1002", dia(hoy, 8))

    despues = confirmar(http, "bruno", propuesta_id).json()

    tarifa = base.tarifa("compacto")
    un_dia = calcular_cotizacion(tarifa, hoy, hoy + timedelta(days=1)).total
    assert despues["devolucion"] == dia(hoy, 8)
    assert antes["saldo"] - despues["saldo"] == un_dia == 75_020


def test_confirmar_dos_veces_no_aplica_el_cambio_dos_veces(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    assert confirmar(http, "ana", propuesta_id).status_code == 200

    segunda = confirmar(http, "ana", propuesta_id)

    assert segunda.status_code == 409
    assert_error(segunda.json(), "propuesta_usada")
    assert reserva(http, "ana", "R-1001")["devolucion"] == dia(hoy, 5)
    assert base.cambios_del_dia("R-1001", hoy) == 1


def test_una_propuesta_vencida_no_se_aplica(http: TestClient, reloj: Reloj, hoy: date) -> None:
    antes = reserva(http, "ana", "R-1001")
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))

    reloj.ahora += timedelta(minutes=15, seconds=1)
    respuesta = confirmar(http, "ana", propuesta_id)

    assert respuesta.status_code == 410
    assert_error(respuesta.json(), "propuesta_vencida")
    assert reserva(http, "ana", "R-1001") == antes


def test_una_propuesta_se_puede_confirmar_hasta_el_ultimo_segundo(
    http: TestClient, reloj: Reloj, hoy: date
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    reloj.ahora += timedelta(minutes=15)
    assert confirmar(http, "ana", propuesta_id).status_code == 200


def test_si_el_precio_cambio_no_aplica_y_devuelve_una_propuesta_nueva(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    antes = reserva(http, "ana", "R-1001")
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    base.guardar_tarifa(
        Tarifa("economico", precio_diario=45_000, seguro_diario=10_000, impuestos_porcentaje=21)
    )

    respuesta = confirmar(http, "ana", propuesta_id)

    assert respuesta.status_code == 409
    cuerpo = respuesta.json()
    assert set(cuerpo) == {"error", "propuesta"}
    assert cuerpo["error"]["codigo"] == "precio_cambiado"
    nueva = cuerpo["propuesta"]
    assert nueva["id"] != propuesta_id
    assert nueva["nueva_devolucion"] == dia(hoy, 5)
    assert nueva["nuevo_total"] == 7 * 66_550
    assert reserva(http, "ana", "R-1001") == antes

    repetida = confirmar(http, "ana", propuesta_id)
    assert repetida.status_code == 409
    assert_error(repetida.json(), "propuesta_usada")
    aplicada = confirmar(http, "ana", nueva["id"])
    assert aplicada.status_code == 200
    assert aplicada.json()["total"] == 7 * 66_550


@pytest.mark.parametrize("cliente_id", ["diego", "bruno"])
def test_la_propuesta_de_otro_cliente_responde_como_inexistente(
    http: TestClient, hoy: date, cliente_id: str
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    respuesta = confirmar(http, cliente_id, propuesta_id)
    assert respuesta.status_code == 404
    assert_error(respuesta.json(), "propuesta_inexistente")
    assert reserva(http, "ana", "R-1001")["devolucion"] == dia(hoy, 3)


def test_una_propuesta_que_no_existe_responde_404(http: TestClient) -> None:
    respuesta = confirmar(http, "ana", "no-existe")
    assert respuesta.status_code == 404
    assert_error(respuesta.json(), "propuesta_inexistente")


def test_confirmar_exige_cliente(http: TestClient, hoy: date) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    respuesta = http.post(f"/propuestas/{propuesta_id}/confirmacion")
    assert respuesta.status_code == 401


def test_si_el_auto_se_ocupo_despues_de_proponer_no_se_aplica(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 6))
    base.agregar_reserva(
        Reserva(
            codigo="R-2999",
            cliente_id="otros",
            auto_id="E1",
            modelo="Fiat Cronos",
            categoria="economico",
            retiro=hoy + timedelta(days=5),
            sucursal_retiro="Aeropuerto",
            devolucion=hoy + timedelta(days=7),
            sucursal_devolucion="Aeropuerto",
            total=121_000,
            pagado=121_000,
        )
    )

    respuesta = confirmar(http, "ana", propuesta_id)

    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "sin_disponibilidad")
    assert reserva(http, "ana", "R-1001")["devolucion"] == dia(hoy, 3)


def test_tres_cambios_confirmados_impiden_un_cuarto(http: TestClient, hoy: date) -> None:
    for nueva in (5, 6, 7):
        assert (
            confirmar(http, "ana", proponer(http, "ana", "R-1001", dia(hoy, nueva))).status_code
            == 200
        )

    respuesta = http.post(
        "/reservas/R-1001/propuestas",
        json={"nueva_devolucion": dia(hoy, 8)},
        headers=encabezado("ana"),
    )
    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "limite_diario_alcanzado")


def test_el_limite_tambien_se_revalida_al_confirmar(
    http: TestClient, base: BaseReservas, hoy: date, ahora: datetime
) -> None:
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    for _ in range(3):
        base.registrar_cambio("R-1001", ahora)
    antes = reserva(http, "ana", "R-1001")
    respuesta = confirmar(http, "ana", propuesta_id)
    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "limite_diario_alcanzado")
    assert reserva(http, "ana", "R-1001") == antes


def test_un_fallo_a_mitad_de_la_aplicacion_no_deja_cambios_a_medias(
    base: BaseReservas, reloj: Reloj, hoy: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    http = TestClient(crear_app(base=base, reloj=reloj), raise_server_exceptions=False)
    propuesta_id = proponer(http, "ana", "R-1001", dia(hoy, 5))
    antes = reserva(http, "ana", "R-1001")

    registrar_original = base.registrar_cambio

    def fallar(codigo: str, momento: datetime) -> None:
        registrar_original(codigo, momento)
        raise RuntimeError("falla simulada")

    monkeypatch.setattr(base, "registrar_cambio", fallar)
    assert confirmar(http, "ana", propuesta_id).status_code == 500
    assert reserva(http, "ana", "R-1001") == antes
    assert base.cambios_del_dia("R-1001", hoy) == 0

    monkeypatch.undo()
    assert confirmar(http, "ana", propuesta_id).status_code == 200


def test_una_propuesta_hecha_sobre_una_fecha_que_ya_cambio_no_se_aplica(
    http: TestClient, hoy: date
) -> None:
    primera = proponer(http, "ana", "R-1001", dia(hoy, 5))
    segunda = proponer(http, "ana", "R-1001", dia(hoy, 6))
    assert confirmar(http, "ana", primera).status_code == 200

    respuesta = confirmar(http, "ana", segunda)

    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "propuesta_desactualizada")
    assert reserva(http, "ana", "R-1001")["devolucion"] == dia(hoy, 5)


def test_adelantar_hasta_que_el_total_iguale_lo_pagado_no_es_reembolso(
    http: TestClient, base: BaseReservas, hoy: date
) -> None:
    dos_dias = 2 * 75_020
    base.agregar_reserva(
        Reserva(
            codigo="R-3001",
            cliente_id="otros",
            auto_id="C2",
            modelo="Volkswagen Polo",
            categoria="compacto",
            retiro=hoy + timedelta(days=20),
            sucursal_retiro="Centro",
            devolucion=hoy + timedelta(days=23),
            sucursal_devolucion="Centro",
            total=3 * 75_020,
            pagado=dos_dias,
        )
    )
    propuesta_id = proponer(http, "otros", "R-3001", dia(hoy, 22))
    aplicada = confirmar(http, "otros", propuesta_id)
    assert aplicada.status_code == 200
    assert aplicada.json()["saldo"] == 0

    respuesta = http.post(
        "/reservas/R-3001/propuestas",
        json={"nueva_devolucion": dia(hoy, 21)},
        headers=encabezado("otros"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "genera_reembolso")


def test_el_limite_diario_cuenta_por_fecha_local_cerca_de_medianoche(
    base: BaseReservas, hoy: date
) -> None:
    tarde = datetime.combine(hoy, time(23, 30), tzinfo=ZONA_HORARIA)
    http = TestClient(crear_app(base=base, reloj=lambda: tarde))
    for nueva in (5, 6, 7):
        assert (
            confirmar(http, "ana", proponer(http, "ana", "R-1001", dia(hoy, nueva))).status_code
            == 200
        )
    assert base.cambios_del_dia("R-1001", hoy) == 3
    respuesta = http.post(
        "/reservas/R-1001/propuestas",
        json={"nueva_devolucion": dia(hoy, 8)},
        headers=encabezado("ana"),
    )
    assert respuesta.status_code == 409


def test_el_tope_de_siete_dias_se_suma_entre_cambios(http: TestClient, hoy: date) -> None:
    assert (
        confirmar(http, "bruno", proponer(http, "bruno", "R-1003", dia(hoy, 38))).status_code == 200
    )

    respuesta = http.post(
        "/reservas/R-1003/propuestas",
        json={"nueva_devolucion": dia(hoy, 41)},
        headers=encabezado("bruno"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "supera_extension")

    assert (
        confirmar(http, "bruno", proponer(http, "bruno", "R-1003", dia(hoy, 40))).status_code == 200
    )


def test_acortar_y_volver_a_extender_respeta_la_fecha_original(http: TestClient, hoy: date) -> None:
    assert (
        confirmar(http, "bruno", proponer(http, "bruno", "R-1003", dia(hoy, 32))).status_code == 200
    )
    respuesta = http.post(
        "/reservas/R-1003/propuestas",
        json={"nueva_devolucion": dia(hoy, 41)},
        headers=encabezado("bruno"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "supera_extension")
    # El tope sigue siendo la fecha original + 7, no la fecha acortada + 7.
    assert (
        confirmar(http, "bruno", proponer(http, "bruno", "R-1003", dia(hoy, 40))).status_code == 200
    )
