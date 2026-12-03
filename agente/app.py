"""API HTTP del agente y servido del chat web."""

import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agente.cliente_reservas import ClienteReservas, ErrorReservas
from agente.grafo import Grafo, ejecutar_turno
from agente.limite import Limitador
from agente.sesion import (
    CLAVE_DE_PRUEBA,
    CUENTAS_DE_PRUEBA,
    DURACION_DE_LA_SESION,
    NOMBRE_DE_LA_COOKIE,
    Sesiones,
    autenticar,
    cuenta_del_cliente,
)
from reservas.datos import ZONA_HORARIA

registro = logging.getLogger("agente")

CARPETA_ESTATICA = Path(__file__).parent / "static"

# Todo sale del mismo origen; el favicon vacío es un data: URL. Nadie puede embeber la página.
# La demo solo se abre desde la misma máquina. Rechazar cualquier otro encabezado Host evita
# que una página ajena use DNS rebinding para entrar con la clave pública y gastar el modelo.
HOSTS_PERMITIDOS = ("localhost", "127.0.0.1")

POLITICA_DE_CONTENIDO = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)

Reloj = Callable[[], datetime]
CicloDeVida = Callable[[FastAPI], AbstractAsyncContextManager[None]]


class PedidoDeChat(BaseModel):
    """El cliente no viaja en el pedido: sale de la sesión.

    `usuario_en_pantalla` es solo un control: si otra pestaña cambió de cuenta, el pedido
    se rechaza en vez de atenderse con el cliente equivocado. Nunca elige al cliente.
    """

    usuario_en_pantalla: Annotated[str, Field(max_length=200)] | None = None
    conversacion_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
    mensaje: Annotated[str, Field(min_length=1, max_length=2000)]


class PasoDelAgente(BaseModel):
    herramienta: str
    argumentos: dict[str, Any]
    resultado: str


class UsoDelTurno(BaseModel):
    llamadas_al_modelo: int
    tokens_entrada: int
    tokens_salida: int
    segundos: float


class RespuestaDeChat(BaseModel):
    respuesta: str
    pasos: list[PasoDelAgente]
    esperando_confirmacion: bool
    uso: UsoDelTurno


class CuentaPublica(BaseModel):
    usuario: str
    nombre: str
    situacion: str


class PedidoDeIngreso(BaseModel):
    usuario: Annotated[str, Field(max_length=200)]
    clave: Annotated[str, Field(max_length=200)]


class SesionActiva(BaseModel):
    usuario: str
    nombre: str
    situacion: str


def _error(codigo: str, mensaje: str, estado_http: int) -> JSONResponse:
    return JSONResponse(
        status_code=estado_http, content={"error": {"codigo": codigo, "mensaje": mensaje}}
    )


def _error_interno(error: Exception) -> JSONResponse:
    # Solo el tipo de error: el texto puede traer datos del proveedor del modelo,
    # como parte de la credencial.
    registro.error("Error inesperado al responder: %s", type(error).__name__)
    return _error("error_interno", "No pudimos responder en este momento.", 500)


def crear_app(
    grafo: Grafo | None = None,
    limitador: Limitador | None = None,
    reloj: Reloj | None = None,
    ciclo_de_vida: CicloDeVida | None = None,
    reservas: ClienteReservas | None = None,
    sesiones: Sesiones | None = None,
    hosts_permitidos: tuple[str, ...] = HOSTS_PERMITIDOS,
) -> FastAPI:
    """Crea la app. En producción el grafo, el limitador y el cliente de reservas los arma
    `ciclo_de_vida`."""
    reloj_activo: Reloj = reloj or (lambda: datetime.now(ZONA_HORARIA))
    app = FastAPI(title="Agente de atención al cliente", lifespan=ciclo_de_vida)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts_permitidos))
    app.state.grafo = grafo
    app.state.limitador = limitador
    app.state.reservas = reservas
    sesiones_activas = sesiones or Sesiones()

    def cliente_de(request: Request) -> str | None:
        return sesiones_activas.leer(request.cookies.get(NOMBRE_DE_LA_COOKIE), reloj_activo())

    def sin_sesion() -> JSONResponse:
        return _error("sin_sesion", "Ingrese con una cuenta para continuar.", 401)

    def sesion_publica(cliente_id: str) -> SesionActiva:
        cuenta = cuenta_del_cliente(cliente_id)
        assert cuenta is not None
        return SesionActiva(
            usuario=cuenta.usuario, nombre=cuenta.nombre, situacion=cuenta.situacion
        )

    @app.middleware("http")
    async def cabeceras_de_seguridad(request: Request, siguiente: Any) -> Any:
        respuesta = await siguiente(request)
        respuesta.headers["Content-Security-Policy"] = POLITICA_DE_CONTENIDO
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            # Reservas, sesión y pasos del agente no quedan guardados en el navegador.
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    @app.exception_handler(RequestValidationError)
    async def manejar_validacion(_: Request, __: RequestValidationError) -> JSONResponse:
        return _error("solicitud_invalida", "La solicitud tiene datos inválidos.", 422)

    @app.exception_handler(StarletteHTTPException)
    async def manejar_http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        return _error("error_http", "La ruta o el método no existen.", error.status_code)

    @app.exception_handler(Exception)
    async def manejar_inesperado(_: Request, error: Exception) -> JSONResponse:
        return _error_interno(error)

    @app.get("/salud")
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    @app.get("/api/cuentas-de-prueba")
    def cuentas_de_prueba() -> dict[str, Any]:
        """Las cuentas de la demostración, para mostrarlas en la pantalla de ingreso."""
        return {
            "clave": CLAVE_DE_PRUEBA,
            "cuentas": [
                CuentaPublica(usuario=c.usuario, nombre=c.nombre, situacion=c.situacion)
                for c in CUENTAS_DE_PRUEBA
            ],
        }

    @app.post("/api/sesion", response_model=None)
    def ingresar(pedido: PedidoDeIngreso, response: Response) -> SesionActiva | JSONResponse:
        cuenta = autenticar(pedido.usuario, pedido.clave)
        if cuenta is None:
            return _error(
                "credenciales_invalidas", "El usuario o la contraseña no son correctos.", 401
            )
        response.set_cookie(
            NOMBRE_DE_LA_COOKIE,
            sesiones_activas.crear(cuenta.cliente_id, reloj_activo()),
            max_age=int(DURACION_DE_LA_SESION.total_seconds()),
            httponly=True,
            samesite="strict",
            path="/",
        )
        return sesion_publica(cuenta.cliente_id)

    @app.get("/api/sesion")
    def sesion(request: Request) -> dict[str, SesionActiva | None]:
        """La sesión actual, o None si no hay: no es un error, es la pantalla de ingreso."""
        cliente_id = cliente_de(request)
        return {"sesion": sesion_publica(cliente_id) if cliente_id else None}

    @app.delete("/api/sesion")
    def salir(request: Request, response: Response) -> dict[str, str]:
        sesiones_activas.cerrar(request.cookies.get(NOMBRE_DE_LA_COOKIE), reloj_activo())
        response.delete_cookie(NOMBRE_DE_LA_COOKIE, path="/", httponly=True, samesite="strict")
        return {"estado": "sesion_cerrada"}

    @app.get("/api/reservas", response_model=None)
    def reservas_del_cliente(request: Request) -> Any:
        """Reservas del cliente de la sesión, para mostrarlas al lado del chat."""
        cliente_id = cliente_de(request)
        if not cliente_id:
            return sin_sesion()
        cliente_reservas: ClienteReservas = request.app.state.reservas
        try:
            return cliente_reservas.listar(cliente_id)
        except ErrorReservas:
            return _error(
                "sistema_no_disponible", "El sistema de reservas no responde en este momento.", 503
            )

    @app.post("/api/chat", response_model=None)
    def chat(pedido: PedidoDeChat, request: Request) -> RespuestaDeChat | JSONResponse:
        cliente_id = cliente_de(request)
        if not cliente_id:
            return sin_sesion()
        cuenta = cuenta_del_cliente(cliente_id)
        if pedido.usuario_en_pantalla and cuenta and pedido.usuario_en_pantalla != cuenta.usuario:
            return _error(
                "sesion_cambiada",
                "La sesión cambió en otra pestaña. Ingrese de nuevo para seguir.",
                409,
            )
        limitador_activo: Limitador = request.app.state.limitador
        if not limitador_activo.permitir(cliente_id, reloj_activo()):
            return _error(
                "limite_de_mensajes",
                "Se alcanzó el máximo de mensajes por minuto. Espere un momento.",
                429,
            )
        grafo_activo: Grafo = request.app.state.grafo
        try:
            turno = ejecutar_turno(grafo_activo, cliente_id, pedido.conversacion_id, pedido.mensaje)
        except Exception as error:
            # Se resuelve acá: si llega al servidor, este registra la excepción completa.
            return _error_interno(error)
        return RespuestaDeChat(
            respuesta=turno.texto,
            pasos=[
                PasoDelAgente(
                    herramienta=p.herramienta, argumentos=p.argumentos, resultado=p.resultado
                )
                for p in turno.pasos
            ],
            esperando_confirmacion=turno.esperando_confirmacion,
            uso=UsoDelTurno(**asdict(turno.uso)),
        )

    if CARPETA_ESTATICA.is_dir():
        app.mount("/", StaticFiles(directory=CARPETA_ESTATICA, html=True), name="chat")
    return app
