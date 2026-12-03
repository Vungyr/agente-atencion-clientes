"""Sesión del chat: quién es el cliente.

El cliente se identifica una vez, al ingresar, y desde ahí sale de una cookie firmada
por el servidor. El navegador nunca envía el cliente en el mensaje, así que no puede
hacerse pasar por otro.

Es un ingreso de demostración: las cuentas y la contraseña son de prueba.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from reservas.datos import CLIENTES_DE_PRUEBA

NOMBRE_DE_LA_COOKIE = "sesion"
DURACION_DE_LA_SESION = timedelta(hours=8)
CLAVE_DE_PRUEBA = "demo"


@dataclass(frozen=True)
class CuentaDePrueba:
    usuario: str
    cliente_id: str
    nombre: str
    situacion: str


CUENTAS_DE_PRUEBA: tuple[CuentaDePrueba, ...] = tuple(
    CuentaDePrueba(f"{c.cliente_id}@ejemplo.com", c.cliente_id, c.nombre, c.situacion)
    for c in CLIENTES_DE_PRUEBA
)
_CUENTA_POR_USUARIO = {c.usuario: c for c in CUENTAS_DE_PRUEBA}
_CUENTA_POR_CLIENTE = {c.cliente_id: c for c in CUENTAS_DE_PRUEBA}


def autenticar(usuario: str, clave: str) -> CuentaDePrueba | None:
    """La cuenta si el usuario y la contraseña son correctos."""
    cuenta = _CUENTA_POR_USUARIO.get(usuario.strip().lower())
    clave_correcta = hmac.compare_digest(clave.encode(), CLAVE_DE_PRUEBA.encode())
    return cuenta if cuenta and clave_correcta else None


def cuenta_del_cliente(cliente_id: str) -> CuentaDePrueba | None:
    return _CUENTA_POR_CLIENTE.get(cliente_id)


class Sesiones:
    """Crea y lee el valor firmado de la cookie: cliente, vencimiento y firma.

    El secreto se genera al arrancar si no se indica otro, así que reiniciar el agente
    cierra todas las sesiones.
    """

    def __init__(self, secreto: bytes | None = None) -> None:
        self._secreto = secreto or secrets.token_bytes(32)
        # Sesiones cerradas antes de vencer, con su vencimiento para poder olvidarlas.
        # Se pierden al reiniciar, igual que el secreto.
        self._cerradas: dict[str, int] = {}

    def _firma(self, contenido: str) -> str:
        return hmac.new(self._secreto, contenido.encode(), hashlib.sha256).hexdigest()

    def crear(self, cliente_id: str, ahora: datetime) -> str:
        vence = int((ahora + DURACION_DE_LA_SESION).timestamp())
        contenido = f"{cliente_id}.{vence}"
        return f"{contenido}.{self._firma(contenido)}"

    def leer(self, valor: str | None, ahora: datetime) -> str | None:
        """El cliente de la sesión, o None si falta, está alterada o venció."""
        if not valor or not valor.isascii() or valor in self._cerradas:
            return None
        partes = valor.split(".")
        if len(partes) != 3:
            return None
        cliente_id, vence, firma = partes
        if not hmac.compare_digest(firma.encode(), self._firma(f"{cliente_id}.{vence}").encode()):
            return None
        if not vence.isdigit() or int(vence) <= ahora.timestamp():
            return None
        return cliente_id if cuenta_del_cliente(cliente_id) else None

    def cerrar(self, valor: str | None, ahora: datetime) -> None:
        """Invalida una sesión antes de que venza, aunque alguien haya copiado la cookie.

        Solo guarda sesiones válidas, y olvida las que ya vencieron: así nadie puede
        llenar la memoria mandando cookies inventadas.
        """
        momento = ahora.timestamp()
        self._cerradas = {v: vence for v, vence in self._cerradas.items() if vence > momento}
        if valor and self.leer(valor, ahora):
            self._cerradas[valor] = int(valor.split(".")[1])
