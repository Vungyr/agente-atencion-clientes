"""Límite de mensajes por cliente y por minuto (constitución, principio 19)."""

from collections import Counter
from datetime import datetime
from threading import Lock
from typing import Protocol

import redis

MENSAJES_POR_MINUTO = 20


def _ventana(ahora: datetime) -> str:
    return ahora.strftime("%Y%m%d%H%M")


class Limitador(Protocol):
    def permitir(self, cliente_id: str, ahora: datetime) -> bool:
        """Cuenta el mensaje y responde si está dentro del límite del minuto."""
        ...


class LimitadorEnMemoria:
    def __init__(self, maximo: int = MENSAJES_POR_MINUTO) -> None:
        self._maximo = maximo
        self._cuentas: Counter[tuple[str, str]] = Counter()
        self._candado = Lock()

    def permitir(self, cliente_id: str, ahora: datetime) -> bool:
        clave = (cliente_id, _ventana(ahora))
        with self._candado:
            self._cuentas[clave] += 1
            return self._cuentas[clave] <= self._maximo


class LimitadorRedis:
    """Cuenta en Redis, así el límite se respeta aunque haya varios procesos."""

    def __init__(self, cliente: redis.Redis, maximo: int = MENSAJES_POR_MINUTO) -> None:
        self._redis = cliente
        self._maximo = maximo

    def permitir(self, cliente_id: str, ahora: datetime) -> bool:
        clave = f"limite:{cliente_id}:{_ventana(ahora)}"
        tuberia = self._redis.pipeline()
        tuberia.incr(clave)
        tuberia.expire(clave, 120)
        cuenta, _ = tuberia.execute()
        return int(cuenta) <= self._maximo
