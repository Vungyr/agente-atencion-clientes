"""Contrato de las rutas de consulta de la API de reservas."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from reservas.app import crear_app
from reservas.base import BaseReservas
from tests.reservas.conftest import encabezado


def dia(hoy: date, n: int) -> str:
    return (hoy + timedelta(days=n)).isoformat()


def assert_error(respuesta_json: dict[str, object], codigo: str) -> None:
    assert set(respuesta_json) == {"error"}
    error = respuesta_json["error"]
    assert isinstance(error, dict)
    assert set(error) == {"codigo", "mensaje"}
    assert error["codigo"] == codigo
    assert error["mensaje"]


def test_sin_encabezado_de_cliente_responde_401(cliente_http: TestClient) -> None:
    respuesta = cliente_http.get("/reservas")
    assert respuesta.status_code == 401
    assert_error(respuesta.json(), "no_autenticado")


def test_listar_devuelve_las_reservas_del_cliente(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get("/reservas", headers=encabezado("ana"))
    assert respuesta.status_code == 200
    assert respuesta.json() == [
        {
            "codigo": "R-1001",
            "auto": "Fiat Cronos",
            "categoria": "economico",
            "retiro": dia(hoy, -2),
            "devolucion": dia(hoy, 3),
            "estado": "en_curso",
        }
    ]


def test_listar_de_un_cliente_sin_reservas_devuelve_lista_vacia(cliente_http: TestClient) -> None:
    respuesta = cliente_http.get("/reservas", headers=encabezado("diego"))
    assert respuesta.status_code == 200
    assert respuesta.json() == []


def test_ver_reserva_devuelve_el_detalle_con_saldo(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get("/reservas/R-1001", headers=encabezado("ana"))
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "codigo": "R-1001",
        "auto": "Fiat Cronos",
        "categoria": "economico",
        "retiro": dia(hoy, -2),
        "sucursal_retiro": "Aeropuerto",
        "devolucion": dia(hoy, 3),
        "sucursal_devolucion": "Aeropuerto",
        "total": 302_500,
        "pagado": 150_000,
        "saldo": 152_500,
        "estado": "en_curso",
    }


@pytest.mark.parametrize("cliente_id", ["diego", "bruno", "carla", "otros"])
def test_la_reserva_de_otro_cliente_responde_como_inexistente(
    cliente_http: TestClient, cliente_id: str
) -> None:
    respuesta = cliente_http.get("/reservas/R-1001", headers=encabezado(cliente_id))
    assert respuesta.status_code == 404
    assert_error(respuesta.json(), "reserva_no_encontrada")
    assert "Ana" not in respuesta.text and "Fiat" not in respuesta.text


def test_una_reserva_inexistente_responde_404(cliente_http: TestClient) -> None:
    respuesta = cliente_http.get("/reservas/R-9999", headers=encabezado("ana"))
    assert respuesta.status_code == 404
    assert_error(respuesta.json(), "reserva_no_encontrada")


@pytest.mark.parametrize(
    ("categoria", "desde", "hasta", "autos"),
    [
        ("economico", 1, 3, []),
        ("economico", 5, 8, ["E1", "E2"]),
        ("economico", 3, 5, ["E1"]),
        ("compacto", 5, 9, ["C2"]),
        ("suv", 2, 5, []),
        ("suv", 15, 20, ["S1"]),
    ],
)
def test_disponibilidad_coincide_con_la_ocupacion(
    cliente_http: TestClient, hoy: date, categoria: str, desde: int, hasta: int, autos: list[str]
) -> None:
    respuesta = cliente_http.get(
        "/disponibilidad",
        params={"desde": dia(hoy, desde), "hasta": dia(hoy, hasta), "categoria": categoria},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 200
    assert [a["auto_id"] for a in respuesta.json()] == autos
    assert all(a["categoria"] == categoria and a["modelo"] for a in respuesta.json())


@pytest.mark.parametrize(("desde", "hasta"), [(5, 5), (6, 5), (-1, 3)])
def test_disponibilidad_con_fechas_invalidas_responde_422(
    cliente_http: TestClient, hoy: date, desde: int, hasta: int
) -> None:
    respuesta = cliente_http.get(
        "/disponibilidad",
        params={"desde": dia(hoy, desde), "hasta": dia(hoy, hasta), "categoria": "economico"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "fechas_invalidas")


def test_una_categoria_inexistente_responde_422(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get(
        "/disponibilidad",
        params={"desde": dia(hoy, 5), "hasta": dia(hoy, 8), "categoria": "limusina"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "solicitud_invalida")


def test_cotizar_devuelve_el_desglose(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get(
        "/cotizacion",
        params={"desde": dia(hoy, 5), "hasta": dia(hoy, 8), "categoria": "economico"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "dias": 3,
        "precio_diario": 40_000,
        "subtotal": 120_000,
        "seguro": 30_000,
        "impuestos": 31_500,
        "total": 181_500,
    }


def test_cotizar_sin_autos_libres_responde_409(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get(
        "/cotizacion",
        params={"desde": dia(hoy, 2), "hasta": dia(hoy, 5), "categoria": "suv"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "sin_disponibilidad")


@pytest.mark.parametrize("valor", ["", "   "])
def test_un_encabezado_vacio_responde_401(cliente_http: TestClient, valor: str) -> None:
    respuesta = cliente_http.get("/reservas", headers={"X-Cliente-Id": valor})
    assert respuesta.status_code == 401
    assert_error(respuesta.json(), "no_autenticado")


def test_un_auto_que_se_retira_el_dia_de_devolucion_consultado_esta_libre(
    cliente_http: TestClient, hoy: date
) -> None:
    respuesta = cliente_http.get(
        "/disponibilidad",
        params={"desde": dia(hoy, 5), "hasta": dia(hoy, 9), "categoria": "economico"},
        headers=encabezado("diego"),
    )
    assert [a["auto_id"] for a in respuesta.json()] == ["E1", "E2"]


def test_se_puede_cotizar_un_retiro_para_hoy(cliente_http: TestClient, hoy: date) -> None:
    respuesta = cliente_http.get(
        "/cotizacion",
        params={"desde": dia(hoy, 0), "hasta": dia(hoy, 2), "categoria": "compacto"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 2 * 75_020


@pytest.mark.parametrize(("desde", "hasta"), [(5, 5), (-1, 3)])
def test_cotizar_con_fechas_invalidas_responde_422(
    cliente_http: TestClient, hoy: date, desde: int, hasta: int
) -> None:
    respuesta = cliente_http.get(
        "/cotizacion",
        params={"desde": dia(hoy, desde), "hasta": dia(hoy, hasta), "categoria": "economico"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "fechas_invalidas")


def test_una_fecha_mal_escrita_responde_422(cliente_http: TestClient) -> None:
    respuesta = cliente_http.get(
        "/disponibilidad",
        params={"desde": "2027-13-45", "hasta": "2027-03-20", "categoria": "economico"},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "solicitud_invalida")


@pytest.mark.parametrize(
    ("metodo", "ruta", "estado_http"), [("get", "/no-existe", 404), ("delete", "/reservas", 405)]
)
def test_rutas_y_metodos_inexistentes_usan_la_forma_de_error(
    cliente_http: TestClient, metodo: str, ruta: str, estado_http: int
) -> None:
    respuesta = cliente_http.request(metodo.upper(), ruta, headers=encabezado("ana"))
    assert respuesta.status_code == estado_http
    assert_error(respuesta.json(), "error_http")


def test_un_error_inesperado_usa_la_forma_de_error_sin_detalles(
    base: BaseReservas, ahora: datetime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fallar(_: str) -> list[object]:
        raise RuntimeError("detalle interno secreto")

    monkeypatch.setattr(base, "listar_reservas", fallar)
    cliente = TestClient(crear_app(base=base, reloj=lambda: ahora), raise_server_exceptions=False)
    respuesta = cliente.get("/reservas", headers=encabezado("ana"))
    assert respuesta.status_code == 500
    assert_error(respuesta.json(), "error_interno")
    assert "secreto" not in respuesta.text


def test_salud_no_requiere_cliente(cliente_http: TestClient) -> None:
    respuesta = cliente_http.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


@pytest.mark.parametrize(
    ("ruta", "params"),
    [
        ("/reservas", {}),
        ("/reservas/R-1001", {}),
        ("/disponibilidad", {"desde": "2027-03-15", "hasta": "2027-03-18", "categoria": "suv"}),
        ("/cotizacion", {"desde": "2027-03-15", "hasta": "2027-03-18", "categoria": "suv"}),
    ],
)
def test_todas_las_rutas_de_datos_exigen_cliente(
    cliente_http: TestClient, ruta: str, params: dict[str, str]
) -> None:
    respuesta = cliente_http.get(ruta, params=params)
    assert respuesta.status_code == 401
    assert_error(respuesta.json(), "no_autenticado")


@pytest.mark.parametrize(
    ("cliente_id", "estados"),
    [("bruno", ["proxima", "proxima"]), ("carla", ["terminada", "terminada"])],
)
def test_el_estado_se_informa_por_http(
    cliente_http: TestClient, cliente_id: str, estados: list[str]
) -> None:
    lista = cliente_http.get("/reservas", headers=encabezado(cliente_id)).json()
    assert [r["estado"] for r in lista] == estados
    for r in lista:
        detalle = cliente_http.get(f"/reservas/{r['codigo']}", headers=encabezado(cliente_id))
        assert detalle.json()["estado"] == r["estado"]


@pytest.mark.parametrize(
    ("categoria", "total"),
    [("economico", 121_000), ("compacto", 150_040), ("suv", 242_000)],
)
def test_cotizacion_de_dos_dias_por_categoria(
    cliente_http: TestClient, hoy: date, categoria: str, total: int
) -> None:
    respuesta = cliente_http.get(
        "/cotizacion",
        params={"desde": dia(hoy, 16), "hasta": dia(hoy, 18), "categoria": categoria},
        headers=encabezado("diego"),
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == total
