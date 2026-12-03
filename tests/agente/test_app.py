"""Endpoints del agente, límite de mensajes, hilo por cliente y errores sin credenciales."""

import logging
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from agente.app import crear_app
from agente.cliente_reservas import ClienteReservas
from agente.grafo import construir_grafo
from agente.herramientas import crear_herramientas
from agente.limite import MENSAJES_POR_MINUTO, LimitadorEnMemoria
from tests.agente.modelo_falso import ModeloFalso, decir

CLAVE = "sk-prueba-0123456789-no-es-real"


class Reloj:
    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora

    def __call__(self) -> datetime:
        return self.ahora


@pytest.fixture
def reloj(ahora: datetime) -> Reloj:
    return Reloj(ahora)


@pytest.fixture
def modelo() -> ModeloFalso:
    return ModeloFalso(respuestas=[decir(f"respuesta {i}") for i in range(100)])


@pytest.fixture
def http(cliente_reservas: ClienteReservas, modelo: ModeloFalso, reloj: Reloj) -> TestClient:
    grafo = construir_grafo(modelo, crear_herramientas(cliente_reservas), InMemorySaver(), reloj)
    return TestClient(crear_app(grafo=grafo, limitador=LimitadorEnMemoria(), reloj=reloj))


def chat(http: TestClient, cliente_id: str, mensaje: str, conversacion_id: str = "c-1"):  # type: ignore[no-untyped-def]
    return http.post(
        "/api/chat",
        json={"cliente_id": cliente_id, "conversacion_id": conversacion_id, "mensaje": mensaje},
    )


def assert_error(cuerpo: dict[str, object], codigo: str) -> None:
    assert set(cuerpo) == {"error"}
    error = cuerpo["error"]
    assert isinstance(error, dict)
    assert error["codigo"] == codigo and error["mensaje"]


def test_salud(http: TestClient) -> None:
    assert http.get("/salud").json() == {"estado": "ok"}


def test_lista_los_cuatro_clientes_de_prueba(http: TestClient) -> None:
    clientes = http.get("/api/clientes").json()
    assert [c["cliente_id"] for c in clientes] == ["ana", "bruno", "carla", "diego"]
    assert all(c["nombre"] and c["situacion"] for c in clientes)


def test_el_chat_responde(http: TestClient) -> None:
    respuesta = chat(http, "ana", "hola")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"respuesta": "respuesta 0"}


@pytest.mark.parametrize("cliente_id", ["otros", "ANA", "", "ana:x"])
def test_un_cliente_que_no_es_de_prueba_responde_422(http: TestClient, cliente_id: str) -> None:
    respuesta = chat(http, cliente_id, "hola")
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "cliente_invalido")


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"cliente_id": "ana", "conversacion_id": "a:b", "mensaje": "hola"},
        {"cliente_id": "ana", "conversacion_id": "", "mensaje": "hola"},
        {"cliente_id": "ana", "conversacion_id": "c-1", "mensaje": ""},
        {"cliente_id": "ana", "conversacion_id": "c-1", "mensaje": "x" * 2001},
        {"cliente_id": "ana", "mensaje": "hola"},
    ],
)
def test_una_solicitud_invalida_responde_422(http: TestClient, cuerpo: dict[str, str]) -> None:
    respuesta = http.post("/api/chat", json=cuerpo)
    assert respuesta.status_code == 422
    assert_error(respuesta.json(), "solicitud_invalida")


def test_el_mensaje_21_del_minuto_no_llega_al_agente(
    http: TestClient, modelo: ModeloFalso, reloj: Reloj
) -> None:
    for i in range(MENSAJES_POR_MINUTO):
        assert chat(http, "ana", f"mensaje {i}").status_code == 200
    llamadas = len(modelo.llamadas)

    respuesta = chat(http, "ana", "uno más")

    assert respuesta.status_code == 429
    assert_error(respuesta.json(), "limite_de_mensajes")
    assert len(modelo.llamadas) == llamadas
    assert chat(http, "diego", "hola").status_code == 200

    reloj.ahora += timedelta(minutes=1)
    assert chat(http, "ana", "ya pasó el minuto").status_code == 200


def test_la_misma_conversacion_con_otro_cliente_no_ve_el_historial(
    http: TestClient, modelo: ModeloFalso
) -> None:
    chat(http, "ana", "Mi clave secreta es 777", conversacion_id="compartida")
    chat(http, "diego", "¿Qué te dijeron antes?", conversacion_id="compartida")
    vistos = "\n".join(str(m.content) for m in modelo.llamadas[-1])
    assert "777" not in vistos


class ErrorDelProveedor(Exception):
    """Como los errores de los SDK de los proveedores, que no heredan de RuntimeError."""


@pytest.mark.parametrize("tipo", [RuntimeError, ErrorDelProveedor])
def test_un_error_interno_no_muestra_la_credencial(
    cliente_reservas: ClienteReservas,
    reloj: Reloj,
    caplog: pytest.LogCaptureFixture,
    tipo: type[Exception],
) -> None:
    def fallar(_: object) -> object:
        raise tipo(f"Error de autenticación con la clave {CLAVE}")

    modelo = ModeloFalso(respuestas=[fallar])
    grafo = construir_grafo(modelo, crear_herramientas(cliente_reservas), InMemorySaver(), reloj)
    # Con raise_server_exceptions activo, una excepción que escapa de la ruta haría
    # fallar la prueba: así se comprueba que no llega al servidor, que la registraría
    # completa, con el texto del proveedor incluido.
    http = TestClient(crear_app(grafo=grafo, limitador=LimitadorEnMemoria(), reloj=reloj))
    with caplog.at_level(logging.DEBUG):
        respuesta = chat(http, "ana", "hola")
    assert respuesta.status_code == 500
    assert_error(respuesta.json(), "error_interno")
    assert CLAVE not in respuesta.text
    assert CLAVE not in caplog.text
    assert tipo.__name__ in caplog.text


def test_iniciar_sin_credencial_termina_y_nombra_la_variable(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from agente.__main__ import main

    with pytest.raises(SystemExit) as salida:
        main({"LLM_PROVIDER": "anthropic", "OPENAI_API_KEY": CLAVE})
    assert salida.value.code == 1
    errores = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in errores
    assert CLAVE not in errores


def test_la_raiz_sirve_el_chat_web(http: TestClient) -> None:
    respuesta = http.get("/")
    assert respuesta.status_code == 200
    assert "text/html" in respuesta.headers["content-type"]
    assert 'id="cliente"' in respuesta.text and 'id="mensaje"' in respuesta.text
    for recurso in ("/chat.js", "/estilos.css"):
        assert http.get(recurso).status_code == 200


def test_el_chat_web_no_tapa_la_api(http: TestClient) -> None:
    assert len(http.get("/api/clientes").json()) == 4
    assert_error(http.get("/no-existe.html").json(), "error_http")


def test_un_identificador_uuid_es_una_conversacion_valida(http: TestClient) -> None:
    respuesta = chat(http, "ana", "hola", "0f8c2a4e-5b1d-4c3e-9a7f-2d6b8e1c4f90")
    assert respuesta.status_code == 200
