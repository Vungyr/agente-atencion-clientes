"""Fábrica del modelo. Es el único módulo que conoce a los proveedores."""

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from agente.configuracion import Configuracion


def crear_modelo(config: Configuracion) -> BaseChatModel:
    # Sin `temperature`: los modelos actuales de Anthropic rechazan el pedido si se envía.
    credencial = config.credencial
    if config.proveedor == "openai":
        return ChatOpenAI(model=config.modelo, api_key=credencial)
    return ChatAnthropic(model_name=config.modelo, api_key=credencial, timeout=None, stop=None)
