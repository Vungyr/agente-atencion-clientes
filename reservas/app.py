"""API HTTP del sistema de reservas.

Toda solicitud identifica al cliente con el encabezado `X-Cliente-Id`. Una
reserva de otro cliente se responde como inexistente.
"""

from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from reservas.base import BaseReservas
from reservas.cambios import PrecioCambiado, confirmar_cambio, proponer_cambio
from reservas.datos import ZONA_HORARIA, crear_base_de_prueba
from reservas.errores import (
    ErrorDeNegocio,
    fechas_invalidas,
    reserva_no_encontrada,
    sin_disponibilidad,
)
from reservas.modelos import Categoria, EstadoReserva, Propuesta, Reserva
from reservas.precios import calcular_cotizacion

Reloj = Callable[[], datetime]


class ResumenReserva(BaseModel):
    codigo: str
    auto: str
    categoria: Categoria
    retiro: date
    devolucion: date
    estado: EstadoReserva


class DetalleReserva(ResumenReserva):
    sucursal_retiro: str
    sucursal_devolucion: str
    total: int
    pagado: int
    saldo: int


class AutoDisponible(BaseModel):
    auto_id: str
    modelo: str
    categoria: Categoria


class CotizacionRespuesta(BaseModel):
    dias: int
    precio_diario: int
    subtotal: int
    seguro: int
    impuestos: int
    total: int


class PedidoDeCambio(BaseModel):
    nueva_devolucion: date


class PropuestaRespuesta(BaseModel):
    id: str
    codigo: str
    devolucion_actual: date
    nueva_devolucion: date
    total_actual: int
    nuevo_total: int
    diferencia: int
    nuevo_saldo: int
    vence: datetime


def a_respuesta(propuesta: Propuesta) -> PropuestaRespuesta:
    return PropuestaRespuesta(
        id=propuesta.propuesta_id,
        codigo=propuesta.codigo,
        devolucion_actual=propuesta.devolucion_actual,
        nueva_devolucion=propuesta.nueva_devolucion,
        total_actual=propuesta.total_actual,
        nuevo_total=propuesta.nuevo_total,
        diferencia=propuesta.diferencia,
        nuevo_saldo=propuesta.nuevo_saldo,
        vence=propuesta.vence,
    )


def respuesta_de_error(codigo: str, mensaje: str, estado_http: int) -> JSONResponse:
    return JSONResponse(
        status_code=estado_http, content={"error": {"codigo": codigo, "mensaje": mensaje}}
    )


def detalle(reserva: Reserva, hoy: date) -> DetalleReserva:
    return DetalleReserva(
        codigo=reserva.codigo,
        auto=reserva.modelo,
        categoria=reserva.categoria,
        retiro=reserva.retiro,
        devolucion=reserva.devolucion,
        estado=reserva.estado(hoy),
        sucursal_retiro=reserva.sucursal_retiro,
        sucursal_devolucion=reserva.sucursal_devolucion,
        total=reserva.total,
        pagado=reserva.pagado,
        saldo=reserva.saldo,
    )


def crear_app(base: BaseReservas | None = None, reloj: Reloj | None = None) -> FastAPI:
    reloj_activo: Reloj = reloj or (lambda: datetime.now(ZONA_HORARIA))
    base_activa = base or crear_base_de_prueba(reloj_activo().date())
    app = FastAPI(title="API de reservas")

    @app.exception_handler(PrecioCambiado)
    async def manejar_precio_cambiado(_: Request, error: PrecioCambiado) -> JSONResponse:
        return JSONResponse(
            status_code=error.estado_http,
            content={
                "error": {"codigo": error.codigo, "mensaje": error.mensaje},
                "propuesta": a_respuesta(error.propuesta).model_dump(mode="json"),
            },
        )

    @app.exception_handler(ErrorDeNegocio)
    async def manejar_error_de_negocio(_: Request, error: ErrorDeNegocio) -> JSONResponse:
        return respuesta_de_error(error.codigo, error.mensaje, error.estado_http)

    @app.exception_handler(RequestValidationError)
    async def manejar_validacion(_: Request, __: RequestValidationError) -> JSONResponse:
        return respuesta_de_error("solicitud_invalida", "La solicitud tiene datos inválidos.", 422)

    @app.exception_handler(Exception)
    async def manejar_inesperado(_: Request, __: Exception) -> JSONResponse:
        return respuesta_de_error("error_interno", "Ocurrió un error inesperado.", 500)

    @app.exception_handler(StarletteHTTPException)
    async def manejar_http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        return respuesta_de_error(
            "error_http", "La ruta o el método no existen.", error.status_code
        )

    def cliente_actual(
        x_cliente_id: Annotated[str | None, Header()] = None,
    ) -> str:
        cliente_id = (x_cliente_id or "").strip()
        if not cliente_id:
            raise ErrorDeNegocio("no_autenticado", "Falta el encabezado X-Cliente-Id.", 401)
        return cliente_id

    Cliente = Annotated[str, Depends(cliente_actual)]

    def validar_rango(desde: date, hasta: date) -> None:
        if hasta <= desde:
            raise fechas_invalidas("La fecha de devolución debe ser posterior a la de retiro.")
        if desde < reloj_activo().date():
            raise fechas_invalidas("La fecha de retiro no puede ser anterior a hoy.")

    @app.get("/salud")
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    @app.get("/reservas")
    def listar(cliente_id: Cliente) -> list[ResumenReserva]:
        hoy = reloj_activo().date()
        return [
            ResumenReserva(
                codigo=r.codigo,
                auto=r.modelo,
                categoria=r.categoria,
                retiro=r.retiro,
                devolucion=r.devolucion,
                estado=r.estado(hoy),
            )
            for r in base_activa.listar_reservas(cliente_id)
        ]

    @app.get("/reservas/{codigo}")
    def ver(codigo: str, cliente_id: Cliente) -> DetalleReserva:
        reserva = base_activa.obtener_reserva(cliente_id, codigo)
        if reserva is None:
            raise reserva_no_encontrada()
        return detalle(reserva, reloj_activo().date())

    @app.get("/disponibilidad")
    def disponibilidad(
        desde: date, hasta: date, categoria: Categoria, _: Cliente
    ) -> list[AutoDisponible]:
        validar_rango(desde, hasta)
        return [
            AutoDisponible(auto_id=a.auto_id, modelo=a.modelo, categoria=a.categoria)
            for a in base_activa.autos_disponibles(categoria, desde, hasta)
        ]

    @app.get("/cotizacion")
    def cotizacion(
        desde: date, hasta: date, categoria: Categoria, _: Cliente
    ) -> CotizacionRespuesta:
        validar_rango(desde, hasta)
        if not base_activa.autos_disponibles(categoria, desde, hasta):
            raise sin_disponibilidad()
        c = calcular_cotizacion(base_activa.tarifa(categoria), desde, hasta)
        return CotizacionRespuesta(
            dias=c.dias,
            precio_diario=c.precio_diario,
            subtotal=c.subtotal,
            seguro=c.seguro,
            impuestos=c.impuestos,
            total=c.total,
        )

    @app.post("/reservas/{codigo}/propuestas", status_code=201)
    def proponer(codigo: str, pedido: PedidoDeCambio, cliente_id: Cliente) -> PropuestaRespuesta:
        propuesta = proponer_cambio(
            base_activa, cliente_id, codigo, pedido.nueva_devolucion, reloj_activo()
        )
        return a_respuesta(propuesta)

    @app.post("/propuestas/{propuesta_id}/confirmacion")
    def confirmar(propuesta_id: str, cliente_id: Cliente) -> DetalleReserva:
        reserva = confirmar_cambio(base_activa, cliente_id, propuesta_id, reloj_activo())
        return detalle(reserva, reloj_activo().date())

    app.state.base = base_activa
    app.state.reloj = reloj_activo
    return app
