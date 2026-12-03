"""Cliente HTTP de la API de reservas. El cliente se identifica en cada solicitud."""

import re
from typing import Any
from urllib.parse import quote

import httpx


class ErrorReservas(Exception):
    """Respuesta de error de la API de reservas, o la API no disponible."""

    def __init__(self, codigo: str, mensaje: str, cuerpo: dict[str, Any] | None = None) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.cuerpo = cuerpo or {}


SISTEMA_NO_DISPONIBLE = "sistema_no_disponible"
_CODIGO_VALIDO = re.compile(r"[A-Za-z0-9-]{1,32}")
_ID_VALIDO = re.compile(r"[0-9a-f]{32}")


def _segmento(valor: str, patron: re.Pattern[str], nombre: str) -> str:
    """Valida un identificador antes de ponerlo en la ruta, para que no pueda cambiarla."""
    if not patron.fullmatch(valor):
        raise ErrorReservas(f"{nombre}_invalido", f"El {nombre.replace('_', ' ')} no es válido.")
    return quote(valor, safe="")


def _no_disponible() -> ErrorReservas:
    return ErrorReservas(SISTEMA_NO_DISPONIBLE, "El sistema de reservas no responde.")


class ClienteReservas:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _pedir(
        self,
        metodo: str,
        ruta: str,
        cliente_id: str,
        params: dict[str, str] | None = None,
        json: dict[str, str] | None = None,
    ) -> Any:
        try:
            respuesta = self._http.request(
                metodo, ruta, params=params, json=json, headers={"X-Cliente-Id": cliente_id}
            )
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise _no_disponible() from error
        try:
            cuerpo = respuesta.json()
        except ValueError as error:
            raise _no_disponible() from error
        if respuesta.is_success:
            if not isinstance(cuerpo, (dict, list)):
                raise _no_disponible()
            return cuerpo
        detalle = cuerpo.get("error", {}) if isinstance(cuerpo, dict) else {}
        if respuesta.status_code >= 500 or not isinstance(detalle, dict) or not detalle:
            raise _no_disponible()
        raise ErrorReservas(
            str(detalle.get("codigo", "error")),
            str(detalle.get("mensaje", "Error del sistema de reservas.")),
            cuerpo if isinstance(cuerpo, dict) else None,
        )

    def listar(self, cliente_id: str) -> list[dict[str, Any]]:
        resultado: list[dict[str, Any]] = self._pedir("GET", "/reservas", cliente_id)
        return resultado

    def ver(self, cliente_id: str, codigo: str) -> dict[str, Any]:
        resultado: dict[str, Any] = self._pedir(
            "GET", f"/reservas/{_segmento(codigo, _CODIGO_VALIDO, 'codigo_de_reserva')}", cliente_id
        )
        return resultado

    def disponibilidad(
        self, cliente_id: str, desde: str, hasta: str, categoria: str
    ) -> list[dict[str, Any]]:
        params = {"desde": desde, "hasta": hasta, "categoria": categoria}
        resultado: list[dict[str, Any]] = self._pedir(
            "GET", "/disponibilidad", cliente_id, params=params
        )
        return resultado

    def cotizar(self, cliente_id: str, desde: str, hasta: str, categoria: str) -> dict[str, Any]:
        params = {"desde": desde, "hasta": hasta, "categoria": categoria}
        resultado: dict[str, Any] = self._pedir("GET", "/cotizacion", cliente_id, params=params)
        return resultado

    def proponer(self, cliente_id: str, codigo: str, nueva_devolucion: str) -> dict[str, Any]:
        resultado: dict[str, Any] = self._pedir(
            "POST",
            f"/reservas/{_segmento(codigo, _CODIGO_VALIDO, 'codigo_de_reserva')}/propuestas",
            cliente_id,
            json={"nueva_devolucion": nueva_devolucion},
        )
        return resultado

    def confirmar(self, cliente_id: str, propuesta_id: str) -> dict[str, Any]:
        resultado: dict[str, Any] = self._pedir(
            "POST",
            f"/propuestas/{_segmento(propuesta_id, _ID_VALIDO, 'id_de_propuesta')}/confirmacion",
            cliente_id,
        )
        return resultado
