"""Arranque real del agente con Redis 8. Se corre con `uv run pytest -m redis`."""

import uuid
from datetime import datetime

import pytest
import redis
from fastapi.testclient import TestClient

from agente.__main__ import crear_app_de_produccion
from agente.configuracion import cargar_configuracion
from agente.limite import MENSAJES_POR_MINUTO, LimitadorRedis
from tests.agente.conftest import LOCAL

pytestmark = pytest.mark.redis

URL_REDIS = "redis://localhost:6379"


def test_el_limitador_de_redis_corta_en_el_mensaje_21(ahora: datetime) -> None:
    limitador = LimitadorRedis(redis.Redis.from_url(URL_REDIS))
    cliente = f"prueba-{uuid.uuid4()}"
    resultados = [limitador.permitir(cliente, ahora) for _ in range(MENSAJES_POR_MINUTO + 1)]
    assert all(resultados[:-1]) and not resultados[-1]


def test_la_app_de_produccion_arranca_con_redis() -> None:
    config = cargar_configuracion(
        {
            "LLM_PROVIDER": "openai",
            "OPENAI_API_KEY": "sk-prueba-no-real",
            "REDIS_URL": URL_REDIS,
            "RESERVAS_URL": "http://localhost:9",
        }
    )
    with TestClient(crear_app_de_produccion(config), base_url=LOCAL) as http:
        assert http.get("/salud").json() == {"estado": "ok"}
        assert len(http.get("/api/cuentas-de-prueba").json()["cuentas"]) == 4
        assert http.app.state.grafo is not None  # type: ignore[attr-defined]
        assert http.app.state.reservas is not None  # type: ignore[attr-defined]
        # Con la API de reservas apagada, el panel de reservas avisa en vez de fallar.
        http.post("/api/sesion", json={"usuario": "ana@ejemplo.com", "clave": "demo"})
        assert http.get("/api/reservas").status_code == 503
