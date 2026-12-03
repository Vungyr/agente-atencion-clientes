"""Contrato de las propuestas de cambio de fecha de devolución, con cada regla de negocio."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from reservas.base import BaseReservas
from tests.reservas.conftest import encabezado
from tests.reservas.test_consultas import assert_error, dia


def proponer(cliente_http: TestClient, cliente_id: str, codigo: str, nueva: str) -> Response:
    return cliente_http.post(
        f"/reservas/{codigo}/propuestas",
        json={"nueva_devolucion": nueva},
        headers=encabezado(cliente_id),
    )


def reserva_actual(cliente_http: TestClient, cliente_id: str, codigo: str) -> dict[str, object]:
    respuesta = cliente_http.get(f"/reservas/{codigo}", headers=encabezado(cliente_id))
    assert respuesta.status_code == 200
    datos: dict[str, object] = respuesta.json()
    return datos


def test_extender_dos_dias_devuelve_una_propuesta_sin_aplicarla(
    cliente_http: TestClient, hoy: date, ahora: datetime
) -> None:
    antes = reserva_actual(cliente_http, "ana", "R-1001")
    respuesta = proponer(cliente_http, "ana", "R-1001", dia(hoy, 5))

    assert respuesta.status_code == 201
    propuesta = respuesta.json()
    assert propuesta["id"]
    assert {k: v for k, v in propuesta.items() if k not in ("id", "vence")} == {
        "codigo": "R-1001",
        "devolucion_actual": dia(hoy, 3),
        "nueva_devolucion": dia(hoy, 5),
        "total_actual": 302_500,
        "nuevo_total": 423_500,
        "diferencia": 121_000,
        "nuevo_saldo": 273_500,
    }
    assert datetime.fromisoformat(propuesta["vence"]) == ahora + timedelta(minutes=15)
    assert reserva_actual(cliente_http, "ana", "R-1001") == antes


def test_adelantar_sin_reembolso_propone_un_saldo_menor(
    cliente_http: TestClient, hoy: date
) -> None:
    respuesta = proponer(cliente_http, "ana", "R-1001", dia(hoy, 1))
    assert respuesta.status_code == 201
    assert respuesta.json()["nuevo_total"] == 181_500
    assert respuesta.json()["diferencia"] == -121_000
    assert respuesta.json()["nuevo_saldo"] == 31_500


@pytest.mark.parametrize(
    ("cliente_id", "codigo", "nueva", "estado_http", "codigo_error"),
    [
        ("ana", "R-1001", 10, 409, "sin_disponibilidad"),
        ("ana", "R-1001", 11, 422, "supera_extension"),
        ("ana", "R-1001", 0, 422, "genera_reembolso"),
        ("ana", "R-1001", -1, 422, "fechas_invalidas"),
        ("ana", "R-1001", 3, 422, "fechas_invalidas"),
        ("bruno", "R-1002", 5, 422, "minimo_un_dia"),
        ("bruno", "R-1002", 4, 422, "minimo_un_dia"),
        ("carla", "R-0901", 2, 409, "reserva_terminada"),
        ("diego", "R-1001", 5, 404, "reserva_no_encontrada"),
    ],
)
def test_cada_regla_rechaza_y_la_reserva_no_cambia(
    cliente_http: TestClient,
    hoy: date,
    cliente_id: str,
    codigo: str,
    nueva: int,
    estado_http: int,
    codigo_error: str,
) -> None:
    dueno = {"R-1001": "ana", "R-1002": "bruno", "R-0901": "carla"}[codigo]
    antes = reserva_actual(cliente_http, dueno, codigo)

    respuesta = proponer(cliente_http, cliente_id, codigo, dia(hoy, nueva))

    assert respuesta.status_code == estado_http
    assert_error(respuesta.json(), codigo_error)
    assert reserva_actual(cliente_http, dueno, codigo) == antes


def test_extender_justo_siete_dias_se_acepta_si_hay_disponibilidad(
    cliente_http: TestClient, hoy: date
) -> None:
    respuesta = proponer(cliente_http, "bruno", "R-1003", dia(hoy, 40))
    assert respuesta.status_code == 201


def test_ocho_dias_de_extension_se_rechazan_aunque_haya_disponibilidad(
    cliente_http: TestClient, hoy: date
) -> None:
    respuesta = proponer(cliente_http, "bruno", "R-1003", dia(hoy, 41))
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "supera_extension")


def test_con_tres_cambios_aplicados_hoy_no_se_propone_un_cuarto(
    cliente_http: TestClient, base: BaseReservas, hoy: date, ahora: datetime
) -> None:
    for _ in range(3):
        base.registrar_cambio("R-1001", ahora)
    respuesta = proponer(cliente_http, "ana", "R-1001", dia(hoy, 5))
    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "limite_diario_alcanzado")


def test_los_cambios_de_ayer_no_cuentan_para_el_limite(
    cliente_http: TestClient, base: BaseReservas, hoy: date, ahora: datetime
) -> None:
    for _ in range(3):
        base.registrar_cambio("R-1001", ahora - timedelta(days=1))
    respuesta = proponer(cliente_http, "ana", "R-1001", dia(hoy, 5))
    assert respuesta.status_code == 201


def test_un_cuerpo_invalido_responde_422(cliente_http: TestClient) -> None:
    respuesta = cliente_http.post(
        "/reservas/R-1001/propuestas",
        json={"nueva_devolucion": "mañana"},
        headers=encabezado("ana"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "solicitud_invalida")
