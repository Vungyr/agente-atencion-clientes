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
_IMPORTE_DESPUES = re.compile(r"\s*(?:pesos|ars)\b", re.IGNORECASE)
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
    if antes.endswith("+"):
        return bloque  # teléfono con prefijo internacional
    grupos = [len(g) for g in _SEPARADORES.split(bloque)]
    digitos = sum(grupos)
    if digitos >= 13:
        return TARJETA_OCULTA
    if grupos in _GRUPOS_DE_DOCUMENTO:
        es_importe = antes.endswith("$") or _IMPORTE_DESPUES.match(texto, coincidencia.end())
        return bloque if es_importe else DOCUMENTO_OCULTO
    return bloque


def enmascarar_datos(texto: str) -> str:
    """Reemplaza números de tarjeta (13 o más dígitos) y de documento (7 u 8 dígitos).

    Deja como están los teléfonos con prefijo +, los importes con $ o "pesos", las fechas,
    los códigos de reserva y los números de otra longitud.
    """
    return _BLOQUE.sub(_reemplazo, texto)
