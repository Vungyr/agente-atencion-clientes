"""Fixtures de la API de reservas con una fecha fija, para que las pruebas sean repetibles."""

from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient

from reservas.app import crear_app
from reservas.base import BaseReservas
from reservas.datos import ZONA_HORARIA, crear_base_de_prueba

HOY = date(2027, 3, 10)


@pytest.fixture
def hoy() -> date:
    return HOY


@pytest.fixture
def ahora() -> datetime:
    return datetime.combine(HOY, time(10, 0), tzinfo=ZONA_HORARIA)


@pytest.fixture
def base() -> BaseReservas:
    return crear_base_de_prueba(HOY)


@pytest.fixture
def cliente_http(base: BaseReservas, ahora: datetime) -> TestClient:
    return TestClient(crear_app(base=base, reloj=lambda: ahora))


def encabezado(cliente_id: str) -> dict[str, str]:
    return {"X-Cliente-Id": cliente_id}
