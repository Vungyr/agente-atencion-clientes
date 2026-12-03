"""Validación del .env y fábrica del modelo."""

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from agente.configuracion import (
    MODELO_POR_DEFECTO,
    VARIABLE_DE_CREDENCIAL,
    ErrorDeConfiguracion,
    cargar_configuracion,
)
from agente.modelo import crear_modelo

CLAVE_FALSA = "sk-prueba-0123456789-no-es-real"


def test_falta_el_proveedor() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion({})
    assert error.value.variable == "LLM_PROVIDER"
    assert "LLM_PROVIDER" in str(error.value)


def test_proveedor_desconocido() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion({"LLM_PROVIDER": "otro", "OPENAI_API_KEY": CLAVE_FALSA})
    assert error.value.variable == "LLM_PROVIDER"
    assert CLAVE_FALSA not in str(error.value)


@pytest.mark.parametrize(
    ("proveedor", "variable"),
    [("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")],
)
def test_falta_la_credencial_del_proveedor_elegido(proveedor: str, variable: str) -> None:
    otra = {"openai": "ANTHROPIC_API_KEY", "anthropic": "OPENAI_API_KEY"}[proveedor]
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion({"LLM_PROVIDER": proveedor, otra: CLAVE_FALSA})
    assert error.value.variable == variable
    assert variable in str(error.value)
    assert CLAVE_FALSA not in str(error.value)


def test_una_credencial_en_blanco_cuenta_como_faltante() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "   "})
    assert error.value.variable == "OPENAI_API_KEY"


@pytest.mark.parametrize(
    ("proveedor", "variable", "modelo"),
    [
        ("openai", "OPENAI_API_KEY", "gpt-6-luna"),
        ("anthropic", "ANTHROPIC_API_KEY", "claude-haiku-5-5"),
    ],
)
def test_configuracion_valida_con_valores_por_defecto(
    proveedor: str, variable: str, modelo: str
) -> None:
    config = cargar_configuracion({"LLM_PROVIDER": proveedor, variable: CLAVE_FALSA})
    assert config.proveedor == proveedor
    assert config.modelo == modelo
    assert config.credencial.get_secret_value() == CLAVE_FALSA
    assert config.url_reservas == "http://reservas:8001"
    assert config.url_redis == "redis://redis:6379"


def test_el_proveedor_admite_mayusculas_y_espacios() -> None:
    config = cargar_configuracion({"LLM_PROVIDER": " OpenAI ", "OPENAI_API_KEY": CLAVE_FALSA})
    assert config.proveedor == "openai"


def test_el_modelo_y_las_urls_se_pueden_cambiar() -> None:
    config = cargar_configuracion(
        {
            "LLM_PROVIDER": "openai",
            "OPENAI_API_KEY": CLAVE_FALSA,
            "LLM_MODEL": "gpt-6.1-terra",
            "RESERVAS_URL": "http://localhost:8001",
            "REDIS_URL": "redis://localhost:6379",
        }
    )
    assert config.modelo == "gpt-6.1-terra"
    assert config.url_reservas == "http://localhost:8001"
    assert config.url_redis == "redis://localhost:6379"


def test_sin_langsmith_avisa_que_no_hay_trazas() -> None:
    config = cargar_configuracion({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": CLAVE_FALSA})
    assert not config.trazas_activas
    assert any("LANGSMITH_API_KEY" in aviso for aviso in config.avisos)


def test_con_langsmith_las_trazas_quedan_activas() -> None:
    config = cargar_configuracion(
        {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": CLAVE_FALSA, "LANGSMITH_API_KEY": "ls-x"}
    )
    assert config.trazas_activas
    assert config.avisos == []


def test_la_credencial_no_aparece_al_mostrar_la_configuracion() -> None:
    config = cargar_configuracion({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": CLAVE_FALSA})
    assert CLAVE_FALSA not in repr(config)
    assert CLAVE_FALSA not in str(config)
    assert CLAVE_FALSA not in str(dataclasses.asdict(config))


@pytest.mark.parametrize(
    ("proveedor", "variable", "clase"),
    [
        ("openai", "OPENAI_API_KEY", "ChatOpenAI"),
        ("anthropic", "ANTHROPIC_API_KEY", "ChatAnthropic"),
    ],
)
def test_la_fabrica_crea_el_modelo_del_proveedor(proveedor: str, variable: str, clase: str) -> None:
    config = cargar_configuracion({"LLM_PROVIDER": proveedor, variable: CLAVE_FALSA})
    modelo = crear_modelo(config)
    assert type(modelo).__name__ == clase
    assert CLAVE_FALSA not in repr(modelo)


def test_la_fabrica_usa_el_modelo_y_la_clave_de_la_configuracion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "clave-del-entorno")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-del-entorno")
    openai = crear_modelo(
        cargar_configuracion(
            {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": CLAVE_FALSA, "LLM_MODEL": "modelo-a"}
        )
    )
    anthropic = crear_modelo(
        cargar_configuracion(
            {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": CLAVE_FALSA, "LLM_MODEL": "modelo-b"}
        )
    )
    assert openai.model_name == "modelo-a"  # type: ignore[attr-defined]
    assert openai.openai_api_key.get_secret_value() == CLAVE_FALSA  # type: ignore[attr-defined]
    assert anthropic.model == "modelo-b"  # type: ignore[attr-defined]
    assert anthropic.anthropic_api_key.get_secret_value() == CLAVE_FALSA  # type: ignore[attr-defined]


@pytest.mark.parametrize("valor", ['"sk-con-comillas"', "'sk-con-comillas'", ' "sk-con-comillas" '])
def test_las_comillas_alrededor_del_valor_se_quitan(valor: str) -> None:
    config = cargar_configuracion({"LLM_PROVIDER": '"openai"', "OPENAI_API_KEY": valor})
    assert config.proveedor == "openai"
    assert config.credencial.get_secret_value() == "sk-con-comillas"


def test_un_modelo_en_blanco_usa_el_de_por_defecto() -> None:
    config = cargar_configuracion(
        {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": CLAVE_FALSA, "LLM_MODEL": "  "}
    )
    assert config.modelo == "gpt-6-luna"


def test_el_error_de_proveedor_no_muestra_ninguna_clave() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion(
            {
                "LLM_PROVIDER": "otro",
                "OPENAI_API_KEY": CLAVE_FALSA,
                "ANTHROPIC_API_KEY": CLAVE_FALSA,
            }
        )
    assert CLAVE_FALSA not in str(error.value)


def _leer_env_example() -> dict[str, str]:
    ruta = Path(__file__).parents[2] / ".env.example"
    valores: dict[str, str] = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#"):
            nombre, _, valor = linea.partition("=")
            valores[nombre.strip()] = valor
    return valores


class EntornoEspia(dict[str, str]):
    """Anota cada variable que lee la configuración."""

    def __init__(self, valores: dict[str, str]) -> None:
        super().__init__(valores)
        self.leidas: set[str] = set()

    def get(self, clave: str, defecto: Any = None) -> Any:
        self.leidas.add(clave)
        return super().get(clave, defecto)


def test_el_env_example_sin_completar_pide_la_credencial() -> None:
    with pytest.raises(ErrorDeConfiguracion) as error:
        cargar_configuracion(_leer_env_example())
    assert error.value.variable == "OPENAI_API_KEY"


def test_el_env_example_tiene_todas_las_variables_que_se_leen() -> None:
    ejemplo = _leer_env_example()
    for proveedor, variable in VARIABLE_DE_CREDENCIAL.items():
        entorno = EntornoEspia({**ejemplo, "LLM_PROVIDER": proveedor, variable: "clave-falsa"})
        config = cargar_configuracion(entorno)
        assert config.modelo == MODELO_POR_DEFECTO[proveedor]
        # RESERVAS_URL y REDIS_URL las fija docker-compose.yml, no el .env.
        assert entorno.leidas - {"RESERVAS_URL", "REDIS_URL"} <= set(ejemplo)


@pytest.mark.parametrize("proveedor", ["openai", "anthropic"])
def test_la_fabrica_no_envia_temperature(proveedor: str) -> None:
    variable = VARIABLE_DE_CREDENCIAL["openai" if proveedor == "openai" else "anthropic"]
    modelo = crear_modelo(cargar_configuracion({"LLM_PROVIDER": proveedor, variable: "clave"}))
    assert getattr(modelo, "temperature", None) is None
