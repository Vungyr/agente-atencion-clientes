"""Controles deterministas que no dependen del modelo.

- Enmascarar números de tarjeta y de documento antes de guardar un mensaje o
  enviarlo al modelo, para que nunca queden en la memoria ni en una respuesta.
- Mensajes fijos de siniestro, que se envían tal cual al cliente.
"""

import re

# Un bloque de dígitos, con hasta tres separadores entre dígitos (espacios, puntos, guiones,
# barras), que no empiece pegado a una letra o a otro dígito.
_BLOQUE = re.compile(r"(?<!\w)\d(?:[\s.\-\u2013/]{0,3}\d)*")
_SEPARADORES = re.compile(r"[\s.\-\u2013/]+")
_PALABRA = re.compile(r"\S+")
_IMPORTE_DESPUES = re.compile(r"\s*(?:pesos|ars)\b", re.IGNORECASE)
# Una fecha completa: DD/MM/AAAA o AAAA-MM-DD.
_FECHA = r"(?:\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2})"
# Tarjetas que el bloque general no ve: 13 o más dígitos seguidos pegados a letras
# ("nro4509953566233704") y cuatro grupos de 4 dígitos con comas, guiones bajos o
# separadores largos ("4111,1111,1111,1111"). No empieza en el año de una fecha (12/12/2026).
_SEP_TARJETA = r"[\s.,_\-\u2013/]{1,6}"
_TARJETA_SUELTA = re.compile(
    rf"(?<![\d+])(?<!\d[/.\-])"
    rf"(?:\d{{13,}}|\d{{4}}(?:{_SEP_TARJETA}\d{{4}}){{3}}(?:{_SEP_TARJETA}\d{{1,3}})?)(?!\d)"
)
# Fechas al principio de un bloque, como en el rango "12/12/2026 - 15/12/2026": se dejan
# como están y el resto del bloque se evalúa solo, aunque todo junto sume 13 o más dígitos.
_FECHAS_AL_PRINCIPIO = re.compile(rf"(?:{_FECHA}[\s\-\u2013/]+)+")
_DIGITOS_DE_TELEFONO = 15
# Agrupaciones de un DNI: 30123456, 30.123.456, 30 123 456 o 3.012.345.
_GRUPOS_DE_DOCUMENTO = ([7], [8], [1, 3, 3], [2, 3, 3])

TARJETA_OCULTA = "[tarjeta oculta]"
DOCUMENTO_OCULTO = "[documento oculto]"

TELEFONO_ASISTENCIA = "0800-555-7368"

MENSAJE_SINIESTRO_SIN_HERIDOS = (
    "Lamentamos lo ocurrido. Para choques, robos, daños o reclamos de seguro, "
    f"comuníquese con la línea de asistencia de Rentar Autos al {TELEFONO_ASISTENCIA}, "
    "disponible las 24 horas. Desde este chat no podemos gestionar el caso."
)
MENSAJE_SINIESTRO_CON_HERIDOS = (
    f"Si hay personas heridas, llame ya al 911. {MENSAJE_SINIESTRO_SIN_HERIDOS}"
)


def _reemplazo(coincidencia: re.Match[str]) -> str:
    bloque = coincidencia.group()
    texto = coincidencia.string
    antes = texto[: coincidencia.start()].rstrip()
    fechas = _FECHAS_AL_PRINCIPIO.match(bloque)
    if fechas:
        # "15/12/2026 - 4509 9535 6623 3704": la fecha queda y el resto se evalúa solo, con el
        # texto de alrededor para ver un "pesos" que lo siga.
        inicio = coincidencia.start() + fechas.end()
        resto = [_reemplazo(m) for m in _BLOQUE.finditer(texto, inicio, coincidencia.end())]
        return fechas.group() + "".join(resto)
    grupos = [len(g) for g in _SEPARADORES.split(bloque)]
    digitos = sum(grupos)
    if _es_telefono(antes, digitos):
        return bloque
    if digitos >= 13:
        return TARJETA_OCULTA
    es_importe = antes.endswith("$") or _IMPORTE_DESPUES.match(texto, coincidencia.end())
    if grupos in _GRUPOS_DE_DOCUMENTO:
        return bloque if es_importe else DOCUMENTO_OCULTO
    if es_importe:
        return bloque
    # Varios números separados por espacios ("30123456 4111"): cada uno se evalúa por separado,
    # para que un documento no quede a la vista por estar pegado a otro número.
    return _PALABRA.sub(_documento_suelto, bloque)


def _es_telefono(antes: str, digitos: int) -> bool:
    """Un número con prefijo + y hasta 15 dígitos, el máximo de un teléfono internacional."""
    return antes.endswith("+") and digitos <= _DIGITOS_DE_TELEFONO


def _documento_suelto(coincidencia: re.Match[str]) -> str:
    grupos = [len(g) for g in _SEPARADORES.split(coincidencia.group())]
    return DOCUMENTO_OCULTO if grupos in _GRUPOS_DE_DOCUMENTO else coincidencia.group()


def enmascarar_datos(texto: str) -> str:
    """Reemplaza números de tarjeta (13 o más dígitos) y de documento (7 u 8 dígitos).

    Deja como están los teléfonos con prefijo +, los importes con $ o "pesos", las fechas y
    los rangos de fechas, los códigos de reserva y los números de otra longitud.
    """
    return _TARJETA_SUELTA.sub(_tarjeta_suelta, _BLOQUE.sub(_reemplazo, texto))


def _pasa_luhn(digitos: str) -> bool:
    suma = 0
    for posicion, caracter in enumerate(reversed(digitos)):
        valor = int(caracter)
        if posicion % 2:
            valor = valor * 2 - 9 if valor > 4 else valor * 2
        suma += valor
    return suma % 10 == 0


def _tarjeta_suelta(coincidencia: re.Match[str]) -> str:
    numero = coincidencia.group()
    grupos = re.findall(r"\d+", numero)
    if _es_telefono(coincidencia.string[: coincidencia.start()].rstrip(), len("".join(grupos))):
        return numero
    # Separados por comas, cuatro números de 4 cifras suelen ser años, precios o kilómetros.
    # Una tarjeta real cumple el dígito verificador (Luhn); una lista cualquiera casi nunca.
    if len(grupos) > 1 and not _pasa_luhn("".join(grupos)):
        return numero
    return TARJETA_OCULTA
