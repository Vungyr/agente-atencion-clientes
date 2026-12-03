"""Enmascarado de tarjetas y documentos, y mensajes fijos de siniestro."""

import pytest

from agente.seguridad import (
    MENSAJE_SINIESTRO_CON_HERIDOS,
    MENSAJE_SINIESTRO_SIN_HERIDOS,
    enmascarar_datos,
)

TARJETAS = [
    "4111111111111111",
    "4111 1111 1111 1111",
    "4111-1111-1111-1111",
    "4111.1111.1111.1111",
    "4111  1111  1111  1111",
    "4111\n1111\n1111\n1111",
    "4111\u00a01111\u00a01111\u00a01111",
    "4111 \u2013 1111 \u2013 1111 \u2013 1111",
    "4111/1111/1111/1111",
    "378282246310005",
    "6011 0009 9013 9424 123",
    "12345678901234567890",
    "4111111111111111111111",
]


@pytest.mark.parametrize("numero", TARJETAS)
@pytest.mark.parametrize(
    ("antes", "despues"), [("mi tarjeta es ", ", gracias"), ("tarjeta-", "-"), ("", ".")]
)
def test_enmascara_numeros_de_tarjeta(numero: str, antes: str, despues: str) -> None:
    resultado = enmascarar_datos(f"{antes}{numero}{despues}")
    assert resultado == f"{antes}[tarjeta oculta]{despues}"


@pytest.mark.parametrize(
    "numero", ["12.345.678", "12345678", "1234567", "9.876.543", "30 123 456", "30-123-456"]
)
@pytest.mark.parametrize(
    ("antes", "despues"), [("mi DNI es ", ""), ("DNI: ", "."), ("DNI ", ", ok"), ("", "-")]
)
def test_enmascara_numeros_de_documento(numero: str, antes: str, despues: str) -> None:
    assert enmascarar_datos(f"{antes}{numero}{despues}") == f"{antes}[documento oculto]{despues}"


@pytest.mark.parametrize(
    "texto",
    [
        "quiero devolver el auto el 2027-03-12",
        "el 12/03/2027 o el 12.03.2027",
        "mi reserva es la R-1001",
        "el saldo es de $152.500",
        "son $ 1.302.500",
        "son 1.302.500 pesos",
        "pagué $1302500",
        "pagué 150000 pesos",
        "llamé al 0800-555-7368",
        "mi celular es +54 9 362 412-3456",
        "o al +5493624123456",
        "fijo 3624-123456",
        "son 3 días, del 10/03 al 13/03 a las 10:30",
        "número de vuelo 411111111111",
    ],
)
def test_no_toca_fechas_codigos_importes_ni_telefonos(texto: str) -> None:
    assert enmascarar_datos(texto) == texto


def test_enmascara_varios_datos_en_el_mismo_mensaje() -> None:
    resultado = enmascarar_datos("tarjeta 4111 1111 1111 1111 y DNI 30.123.456.")
    assert resultado == "tarjeta [tarjeta oculta] y DNI [documento oculto]."


def test_el_mensaje_con_heridos_incluye_el_911_primero() -> None:
    assert MENSAJE_SINIESTRO_CON_HERIDOS.startswith("Si hay personas heridas, llame ya al 911.")
    assert "0800-555-7368" in MENSAJE_SINIESTRO_CON_HERIDOS


def test_el_mensaje_sin_heridos_no_menciona_el_911() -> None:
    assert "911" not in MENSAJE_SINIESTRO_SIN_HERIDOS
    assert "0800-555-7368" in MENSAJE_SINIESTRO_SIN_HERIDOS
