"""Firma y lectura de la sesión, sin pasar por HTTP."""

from datetime import datetime, timedelta

from agente.sesion import DURACION_DE_LA_SESION, Sesiones, autenticar
from reservas.datos import ZONA_HORARIA

AHORA = datetime(2027, 3, 10, 10, 0, tzinfo=ZONA_HORARIA)


def test_la_sesion_firmada_se_lee_con_el_mismo_secreto() -> None:
    sesiones = Sesiones(b"secreto")
    valor = sesiones.crear("ana", AHORA)
    assert sesiones.leer(valor, AHORA) == "ana"
    assert Sesiones(b"otro").leer(valor, AHORA) is None


def test_cambiar_el_cliente_invalida_la_firma() -> None:
    sesiones = Sesiones(b"secreto")
    _, vence, firma = sesiones.crear("ana", AHORA).split(".")
    assert sesiones.leer(f"diego.{vence}.{firma}", AHORA) is None


def test_la_sesion_vence() -> None:
    sesiones = Sesiones(b"secreto")
    valor = sesiones.crear("ana", AHORA)
    assert sesiones.leer(valor, AHORA + DURACION_DE_LA_SESION - timedelta(seconds=1)) == "ana"
    assert sesiones.leer(valor, AHORA + DURACION_DE_LA_SESION) is None


def test_un_cliente_firmado_que_no_es_de_prueba_no_da_sesion() -> None:
    sesiones = Sesiones(b"secreto")
    assert sesiones.leer(sesiones.crear("otros", AHORA), AHORA) is None


def test_autenticar() -> None:
    assert autenticar("bruno@ejemplo.com", "demo") is not None
    assert autenticar("bruno@ejemplo.com", "Demo") is None
    assert autenticar("", "demo") is None


def test_una_cookie_con_caracteres_no_ascii_no_da_sesion() -> None:
    assert Sesiones(b"secreto").leer("ana.1.\xe9", AHORA) is None


def test_una_sesion_cerrada_no_vuelve_a_servir() -> None:
    sesiones = Sesiones(b"secreto")
    valor = sesiones.crear("ana", AHORA)
    sesiones.cerrar(valor, AHORA)
    assert sesiones.leer(valor, AHORA) is None


def test_cerrar_solo_guarda_sesiones_validas_y_olvida_las_vencidas() -> None:
    sesiones = Sesiones(b"secreto")
    for i in range(100):
        sesiones.cerrar(f"inventada.{i}.firma", AHORA)
    assert sesiones._cerradas == {}
    valor = sesiones.crear("ana", AHORA)
    sesiones.cerrar(valor, AHORA)
    assert len(sesiones._cerradas) == 1
    sesiones.cerrar(None, AHORA + DURACION_DE_LA_SESION)
    assert sesiones._cerradas == {}


def test_una_firma_vacia_o_recortada_no_da_sesion() -> None:
    sesiones = Sesiones(b"secreto")
    cliente, vence, firma = sesiones.crear("ana", AHORA).split(".")
    for parcial in ("", firma[:8], firma[:-1]):
        assert sesiones.leer(f"{cliente}.{vence}.{parcial}", AHORA) is None
