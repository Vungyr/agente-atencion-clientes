"""Prueba mínima de que los dos paquetes del proyecto se importan."""

import importlib


def test_los_paquetes_del_proyecto_se_importan() -> None:
    for nombre in ("agente", "reservas"):
        modulo = importlib.import_module(nombre)
        assert modulo.__name__ == nombre
