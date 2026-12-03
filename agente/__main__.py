"""Arranque del agente: `python -m agente`.

Valida el .env antes de levantar nada: si falta una variable, termina con un
mensaje que la nombra, sin mostrar ninguna credencial.
"""

import logging
import os
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import datetime

import httpx
import redis
import uvicorn
from fastapi import FastAPI
from langgraph.checkpoint.redis import ShallowRedisSaver

from agente.app import crear_app
from agente.cliente_reservas import ClienteReservas
from agente.configuracion import Configuracion, ErrorDeConfiguracion, cargar_configuracion
from agente.grafo import construir_grafo
from agente.herramientas import crear_herramientas
from agente.limite import LimitadorRedis
from agente.modelo import crear_modelo
from reservas.datos import ZONA_HORARIA

# La memoria de corto plazo vence a las 24 horas sin uso.
VENCIMIENTO_DE_CONVERSACION = {"default_ttl": 24 * 60, "refresh_on_read": True}

registro = logging.getLogger("agente")


def crear_app_de_produccion(config: Configuracion) -> FastAPI:
    def reloj() -> datetime:
        return datetime.now(ZONA_HORARIA)

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        with (
            ShallowRedisSaver.from_conn_string(
                config.url_redis, ttl=VENCIMIENTO_DE_CONVERSACION
            ) as memoria,
            httpx.Client(base_url=config.url_reservas, timeout=10) as http,
        ):
            memoria.setup()
            cliente_reservas = ClienteReservas(http)
            app.state.reservas = cliente_reservas
            herramientas = crear_herramientas(cliente_reservas)
            app.state.grafo = construir_grafo(crear_modelo(config), herramientas, memoria, reloj)
            app.state.limitador = LimitadorRedis(redis.Redis.from_url(config.url_redis))
            yield

    return crear_app(reloj=reloj, ciclo_de_vida=ciclo_de_vida)


def main(entorno: Mapping[str, str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        config = cargar_configuracion(os.environ if entorno is None else entorno)
    except ErrorDeConfiguracion as error:
        print(f"Error de configuración: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    for aviso in config.avisos:
        registro.warning(aviso)
    if config.trazas_activas:
        os.environ.setdefault("LANGSMITH_TRACING", "true")
    registro.info("Modelo: %s (%s)", config.modelo, config.proveedor)
    uvicorn.run(crear_app_de_produccion(config), host="0.0.0.0", port=8000)


if __name__ == "__main__":  # pragma: no cover
    main()
