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
from tests.agente.conftest import LOCAL, reservas_caidas
from tests.agente.modelo_falso import ModeloFalso, decir, llamar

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
    return TestClient(
        crear_app(
            grafo=grafo, limitador=LimitadorEnMemoria(), reloj=reloj, reservas=cliente_reservas
        ),
        base_url=LOCAL,
    )


def ingresar(http: TestClient, cliente_id: str, clave: str = "demo"):  # type: ignore[no-untyped-def]
    return http.post("/api/sesion", json={"usuario": f"{cliente_id}@ejemplo.com", "clave": clave})


def chat(http: TestClient, cliente_id: str, mensaje: str, conversacion_id: str = "c-1"):  # type: ignore[no-untyped-def]
    assert ingresar(http, cliente_id).status_code == 200
    return http.post("/api/chat", json={"conversacion_id": conversacion_id, "mensaje": mensaje})


def assert_error(cuerpo: dict[str, object], codigo: str) -> None:
    assert set(cuerpo) == {"error"}
    error = cuerpo["error"]
    assert isinstance(error, dict)
    assert error["codigo"] == codigo and error["mensaje"]


def test_salud(http: TestClient) -> None:
    assert http.get("/salud").json() == {"estado": "ok"}


def test_lista_las_cuatro_cuentas_de_prueba(http: TestClient) -> None:
    datos = http.get("/api/cuentas-de-prueba").json()
    assert datos["clave"] == "demo"
    assert [c["usuario"] for c in datos["cuentas"]] == [
        "ana@ejemplo.com",
        "bruno@ejemplo.com",
        "carla@ejemplo.com",
        "diego@ejemplo.com",
    ]
    assert all(c["nombre"] and c["situacion"] for c in datos["cuentas"])


def test_ingresar_abre_una_sesion_que_el_navegador_no_puede_leer(http: TestClient) -> None:
    respuesta = ingresar(http, "ana")
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "usuario": "ana@ejemplo.com",
        "nombre": "Ana",
        "situacion": "Reserva en curso con saldo pendiente",
    }
    cookie = respuesta.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert http.get("/api/sesion").json()["sesion"]["nombre"] == "Ana"


@pytest.mark.parametrize(
    ("usuario", "clave"),
    [("ana@ejemplo.com", "otra"), ("nadie@ejemplo.com", "demo"), ("otros@ejemplo.com", "demo")],
)
def test_credenciales_incorrectas_no_abren_sesion(
    http: TestClient, usuario: str, clave: str
) -> None:
    respuesta = http.post("/api/sesion", json={"usuario": usuario, "clave": clave})
    assert respuesta.status_code == 401
    assert_error(respuesta.json(), "credenciales_invalidas")
    assert "set-cookie" not in respuesta.headers
    assert http.get("/api/sesion").json() == {"sesion": None}


def test_el_usuario_admite_mayusculas_y_espacios(http: TestClient) -> None:
    respuesta = http.post("/api/sesion", json={"usuario": " Ana@Ejemplo.com ", "clave": "demo"})
    assert respuesta.status_code == 200


def test_cerrar_sesion_corta_el_acceso(http: TestClient) -> None:
    ingresar(http, "ana")
    assert http.delete("/api/sesion").status_code == 200
    assert http.get("/api/sesion").json() == {"sesion": None}
    respuesta = http.post("/api/chat", json={"conversacion_id": "c-1", "mensaje": "hola"})
    assert respuesta.status_code == 401


def test_sin_sesion_no_hay_chat_ni_reservas(http: TestClient, modelo: ModeloFalso) -> None:
    for respuesta in (
        http.post("/api/chat", json={"conversacion_id": "c-1", "mensaje": "hola"}),
        # Un cliente en el cuerpo no reemplaza a la sesión.
        http.post(
            "/api/chat", json={"cliente_id": "ana", "conversacion_id": "c-1", "mensaje": "hola"}
        ),
        http.get("/api/reservas"),
    ):
        assert respuesta.status_code == 401
        assert_error(respuesta.json(), "sin_sesion")
    assert modelo.llamadas == []


@pytest.mark.parametrize(
    "valor",
    [
        "ana.9999999999.firma",
        "diego.9999999999.0000000000000000000000000000000000000000000000000000000000000000",
        "basura",
        "",
    ],
)
def test_una_cookie_alterada_no_da_sesion(http: TestClient, valor: str) -> None:
    http.cookies.set("sesion", valor)
    assert http.get("/api/reservas").status_code == 401


def test_una_cookie_de_otra_instancia_no_sirve(
    http: TestClient, cliente_reservas: ClienteReservas, reloj: Reloj
) -> None:
    ingresar(http, "ana")
    cookie = http.cookies.get("sesion")
    otra = TestClient(
        crear_app(grafo=None, limitador=LimitadorEnMemoria(), reloj=reloj), base_url=LOCAL
    )
    otra.cookies.set("sesion", str(cookie))
    assert otra.get("/api/sesion").json() == {"sesion": None}


def test_la_sesion_vence(http: TestClient, reloj: Reloj) -> None:
    ingresar(http, "ana")
    reloj.ahora += timedelta(hours=8, seconds=1)
    assert http.get("/api/sesion").json() == {"sesion": None}
    assert http.get("/api/reservas").status_code == 401


def test_el_cliente_del_cuerpo_se_ignora(http: TestClient, modelo: ModeloFalso) -> None:
    ingresar(http, "diego")
    http.post(
        "/api/chat",
        json={"cliente_id": "ana", "conversacion_id": "c-9", "mensaje": "Mi clave es 777"},
    )
    ingresar(http, "ana")
    chat(http, "ana", "¿Qué te dije?", conversacion_id="c-9")
    vistos = "\n".join(str(m.content) for m in modelo.llamadas[-1])
    assert "777" not in vistos


def test_el_chat_responde(http: TestClient) -> None:
    respuesta = chat(http, "ana", "hola")
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    uso = cuerpo.pop("uso")
    assert cuerpo == {
        "respuesta": "respuesta 0",
        "pasos": [],
        "esperando_confirmacion": False,
    }
    assert uso["llamadas_al_modelo"] == 1
    assert uso["tokens_entrada"] == uso["tokens_salida"] == 0


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"conversacion_id": "a:b", "mensaje": "hola"},
        {"conversacion_id": "", "mensaje": "hola"},
        {"conversacion_id": "c-1", "mensaje": ""},
        {"conversacion_id": "c-1", "mensaje": "x" * 2001},
        {"mensaje": "hola"},
    ],
)
def test_una_solicitud_invalida_responde_422(http: TestClient, cuerpo: dict[str, str]) -> None:
    ingresar(http, "ana")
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
    http = TestClient(
        crear_app(grafo=grafo, limitador=LimitadorEnMemoria(), reloj=reloj), base_url=LOCAL
    )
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
    assert 'id="formulario-ingreso"' in respuesta.text and 'id="mensaje"' in respuesta.text
    for recurso in ("/chat.js", "/estilos.css", "/tokens.css", "/base.css"):
        assert http.get(recurso).status_code == 200


def test_el_chat_web_no_tapa_la_api(http: TestClient) -> None:
    assert len(http.get("/api/cuentas-de-prueba").json()["cuentas"]) == 4
    assert_error(http.get("/no-existe.html").json(), "error_http")


def test_un_identificador_uuid_es_una_conversacion_valida(http: TestClient) -> None:
    respuesta = chat(http, "ana", "hola", "0f8c2a4e-5b1d-4c3e-9a7f-2d6b8e1c4f90")
    assert respuesta.status_code == 200


def test_el_chat_devuelve_los_pasos_del_agente(
    cliente_reservas: ClienteReservas, reloj: Reloj
) -> None:
    modelo = ModeloFalso(respuestas=[llamar("buscar_reservas"), decir("Tiene dos reservas.")])
    grafo = construir_grafo(modelo, crear_herramientas(cliente_reservas), InMemorySaver(), reloj)
    http = TestClient(
        crear_app(grafo=grafo, limitador=LimitadorEnMemoria(), reloj=reloj), base_url=LOCAL
    )
    cuerpo = chat(http, "bruno", "¿Qué reservas tengo?").json()
    [paso] = cuerpo["pasos"]
    assert paso["herramienta"] == "buscar_reservas" and paso["argumentos"] == {}
    assert "R-1002" in paso["resultado"] and "R-1001" not in paso["resultado"]


def test_las_reservas_del_cliente_de_la_sesion(http: TestClient) -> None:
    ingresar(http, "bruno")
    codigos = {r["codigo"] for r in http.get("/api/reservas").json()}
    assert codigos == {"R-1002", "R-1003"}
    ingresar(http, "diego")
    assert http.get("/api/reservas").json() == []


def test_las_reservas_del_panel_con_el_sistema_caido(reloj: Reloj) -> None:
    app = crear_app(
        grafo=None, limitador=LimitadorEnMemoria(), reloj=reloj, reservas=reservas_caidas()
    )
    http = TestClient(app, base_url=LOCAL)
    ingresar(http, "ana")
    respuesta = http.get("/api/reservas")
    assert respuesta.status_code == 503
    assert_error(respuesta.json(), "sistema_no_disponible")


def test_una_cookie_no_ascii_responde_401_y_no_500(http: TestClient) -> None:
    respuesta = http.get("/api/reservas", headers={"cookie": "sesion=ana.1.\xe9".encode("latin-1")})
    assert respuesta.status_code == 401


def test_cerrar_sesion_invalida_la_cookie_aunque_la_hayan_copiado(http: TestClient) -> None:
    ingresar(http, "ana")
    copia = str(http.cookies.get("sesion"))
    http.delete("/api/sesion")
    http.cookies.set("sesion", copia)
    assert http.get("/api/reservas").status_code == 401


def test_cabeceras_de_seguridad(http: TestClient) -> None:
    pagina = http.get("/")
    assert "frame-ancestors 'none'" in pagina.headers["content-security-policy"]
    assert pagina.headers["x-content-type-options"] == "nosniff"
    ingresar(http, "bruno")
    for respuesta in (http.get("/api/reservas"), http.get("/api/sesion")):
        assert respuesta.headers["cache-control"] == "no-store"


def test_si_otra_pestana_cambio_de_cuenta_el_pedido_se_rechaza(
    http: TestClient, modelo: ModeloFalso
) -> None:
    ingresar(http, "bruno")
    respuesta = http.post(
        "/api/chat",
        json={"usuario_en_pantalla": "ana@ejemplo.com", "conversacion_id": "c-1", "mensaje": "sí"},
    )
    assert respuesta.status_code == 409
    assert_error(respuesta.json(), "sesion_cambiada")
    assert modelo.llamadas == []
    respuesta = http.post(
        "/api/chat",
        json={
            "usuario_en_pantalla": "bruno@ejemplo.com",
            "conversacion_id": "c-1",
            "mensaje": "sí",
        },
    )
    assert respuesta.status_code == 200


def test_la_cookie_dura_8_horas_y_salir_la_borra_del_navegador(http: TestClient) -> None:
    assert "max-age=28800" in ingresar(http, "ana").headers["set-cookie"].lower()
    borrar = http.delete("/api/sesion").headers["set-cookie"].lower()
    assert borrar.startswith("sesion=") and "max-age=0" in borrar


@pytest.mark.parametrize("host", ["localhost:8000", "127.0.0.1:8000", "127.0.0.1"])
def test_acepta_los_hosts_de_la_misma_maquina(http: TestClient, host: str) -> None:
    assert http.get("/salud", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["rebind.atacante.example:8000", "0.0.0.0:8000", "192.168.0.10"])
def test_rechaza_otro_host_para_frenar_el_dns_rebinding(http: TestClient, host: str) -> None:
    """Con DNS rebinding una página ajena llega al puerto local con su propio Host."""
    cabeceras = {"Host": host}
    assert http.get("/api/cuentas-de-prueba", headers=cabeceras).status_code == 400
    respuesta = http.post(
        "/api/sesion",
        json={"usuario": "ana@ejemplo.com", "clave": "demo"},
        headers=cabeceras,
    )
    assert respuesta.status_code == 400
    assert "set-cookie" not in respuesta.headers
