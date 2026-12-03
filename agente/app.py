"""API HTTP del agente y servido del chat web."""

import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.exceptions import HTTPException as StarletteHTTPException

from agente.grafo import Grafo, responder
from agente.limite import Limitador
from reservas.datos import CLIENTES_DE_PRUEBA, ZONA_HORARIA

registro = logging.getLogger("agente")

CLIENTES_VALIDOS = {c.cliente_id for c in CLIENTES_DE_PRUEBA}
CARPETA_ESTATICA = Path(__file__).parent / "static"

Reloj = Callable[[], datetime]
CicloDeVida = Callable[[FastAPI], AbstractAsyncContextManager[None]]


class PedidoDeChat(BaseModel):
    cliente_id: str
    conversacion_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
    mensaje: Annotated[str, Field(min_length=1, max_length=2000)]


class RespuestaDeChat(BaseModel):
    respuesta: str


class ClientePrueba(BaseModel):
    cliente_id: str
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
) -> FastAPI:
    """Crea la app. En producción el grafo y el limitador los arma `ciclo_de_vida`."""
    reloj_activo: Reloj = reloj or (lambda: datetime.now(ZONA_HORARIA))
    app = FastAPI(title="Agente de atención al cliente", lifespan=ciclo_de_vida)
    app.state.grafo = grafo
    app.state.limitador = limitador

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

    @app.get("/api/clientes")
    def clientes() -> list[ClientePrueba]:
        return [
            ClientePrueba(cliente_id=c.cliente_id, nombre=c.nombre, situacion=c.situacion)
            for c in CLIENTES_DE_PRUEBA
        ]

    @app.post("/api/chat", response_model=None)
    def chat(pedido: PedidoDeChat, request: Request) -> RespuestaDeChat | JSONResponse:
        if pedido.cliente_id not in CLIENTES_VALIDOS:
            return _error("cliente_invalido", "El cliente no es uno de los de prueba.", 422)
        limitador_activo: Limitador = request.app.state.limitador
        if not limitador_activo.permitir(pedido.cliente_id, reloj_activo()):
            return _error(
                "limite_de_mensajes",
                "Se alcanzó el máximo de mensajes por minuto. Espere un momento.",
                429,
            )
        grafo_activo: Grafo = request.app.state.grafo
        try:
            texto = responder(
                grafo_activo, pedido.cliente_id, pedido.conversacion_id, pedido.mensaje
            )
        except Exception as error:
            # Se resuelve acá: si llega al servidor, este registra la excepción completa.
            return _error_interno(error)
        return RespuestaDeChat(respuesta=texto)

    if CARPETA_ESTATICA.is_dir():
        app.mount("/", StaticFiles(directory=CARPETA_ESTATICA, html=True), name="chat")
    return app
