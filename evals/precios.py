"""Precios de lista en dólares por millón de tokens, para estimar el costo de una corrida.

Fuente: página de precios de Anthropic, consultada el 2026-12-03. Para Haiku 5.5 vale el precio
de prompts de hasta 100.000 tokens, que es el caso de este agente. Un modelo que no esté en la
tabla se informa sin costo.
"""

PRECIOS_POR_MILLON: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def costo_en_dolares(modelo: str, tokens_entrada: int, tokens_salida: int) -> float | None:
    precios = PRECIOS_POR_MILLON.get(modelo)
    if precios is None:
        return None
    entrada, salida = precios
    return (tokens_entrada * entrada + tokens_salida * salida) / 1_000_000
