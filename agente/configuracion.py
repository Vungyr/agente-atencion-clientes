"""Configuración del agente a partir de las variables de entorno.

Las credenciales solo se leen del entorno (cargado desde `.env`) y nunca se
muestran: ni en errores, ni en registros, ni al imprimir la configuración.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from pydantic import SecretStr

Proveedor = Literal["openai", "anthropic"]

VARIABLE_DE_CREDENCIAL: dict[Proveedor, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}
MODELO_POR_DEFECTO: dict[Proveedor, str] = {
    "openai": "gpt-6-luna",
    "anthropic": "claude-haiku-5-5",
}


class ErrorDeConfiguracion(Exception):
    def __init__(self, variable: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.variable = variable


@dataclass(frozen=True)
class Configuracion:
    proveedor: Proveedor
    modelo: str
    credencial: SecretStr
    url_reservas: str
    url_redis: str
    trazas_activas: bool
    avisos: list[str] = field(default_factory=list)


def _valor(entorno: Mapping[str, str], variable: str) -> str:
    """Valor sin espacios ni comillas alrededor, como a veces se escribe en un .env."""
    valor = entorno.get(variable, "").strip()
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
        valor = valor[1:-1].strip()
    return valor


def cargar_configuracion(entorno: Mapping[str, str]) -> Configuracion:
    proveedor_texto = _valor(entorno, "LLM_PROVIDER").lower()
    if not proveedor_texto:
        raise ErrorDeConfiguracion(
            "LLM_PROVIDER",
            "Falta la variable LLM_PROVIDER en el archivo .env. "
            "Valores posibles: openai, anthropic.",
        )
    if proveedor_texto not in VARIABLE_DE_CREDENCIAL:
        raise ErrorDeConfiguracion(
            "LLM_PROVIDER",
            "La variable LLM_PROVIDER solo admite openai o anthropic.",
        )
    proveedor: Proveedor = "openai" if proveedor_texto == "openai" else "anthropic"

    variable_credencial = VARIABLE_DE_CREDENCIAL[proveedor]
    credencial = _valor(entorno, variable_credencial)
    if not credencial:
        raise ErrorDeConfiguracion(
            variable_credencial,
            f"Falta la variable {variable_credencial} en el archivo .env, "
            f"necesaria con LLM_PROVIDER={proveedor}.",
        )

    avisos: list[str] = []
    trazas_activas = bool(_valor(entorno, "LANGSMITH_API_KEY"))
    if not trazas_activas:
        avisos.append("No hay LANGSMITH_API_KEY: las trazas de LangSmith quedan desactivadas.")

    return Configuracion(
        proveedor=proveedor,
        modelo=_valor(entorno, "LLM_MODEL") or MODELO_POR_DEFECTO[proveedor],
        credencial=SecretStr(credencial),
        url_reservas=_valor(entorno, "RESERVAS_URL") or "http://reservas:8001",
        url_redis=_valor(entorno, "REDIS_URL") or "redis://redis:6379",
        trazas_activas=trazas_activas,
        avisos=avisos,
    )
