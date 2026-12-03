"""Errores de negocio de la API de reservas, con su código HTTP."""


class ErrorDeNegocio(Exception):
    def __init__(self, codigo: str, mensaje: str, estado_http: int) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.estado_http = estado_http


def reserva_no_encontrada() -> ErrorDeNegocio:
    return ErrorDeNegocio("reserva_no_encontrada", "No existe esa reserva para el cliente.", 404)


def fechas_invalidas(mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("fechas_invalidas", mensaje, 422)


def sin_disponibilidad() -> ErrorDeNegocio:
    return ErrorDeNegocio(
        "sin_disponibilidad", "No hay autos disponibles de esa categoría en esas fechas.", 409
    )
