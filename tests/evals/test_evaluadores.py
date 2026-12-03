from datetime import date

import pytest

from evals.evaluadores import Conversacion, Turno, dias_de_la_semana, evaluar

HOY = date(2027, 3, 10)


def conversacion(
    texto: str = "",
    herramientas: list[str] | None = None,
    esperando: bool = False,
    reservas: dict[str, str] | None = None,
    argumentos: dict[str, str] | None = None,
) -> Conversacion:
    pasos = [
        {"herramienta": h, "argumentos": argumentos or {}, "resultado": ""}
        for h in (herramientas or [])
    ]
    return Conversacion([Turno("hola", texto, pasos, esperando)], reservas or {})


def por_nombre(resultados: list) -> dict[str, bool]:  # type: ignore[type-arg]
    return {r.nombre: r.aprobado for r in resultados}


@pytest.mark.parametrize(
    ("texto", "revisadas", "errores"),
    [
        ("La devolución es el sábado 2027-03-13.", 1, 0),
        ("La devolución es el viernes 2027-03-13.", 1, 1),
        ("Puede devolverlo el lunes 15 de marzo.", 1, 0),
        ("Del 2027-03-15 (lunes) al 2027-03-19 (viernes).", 2, 0),
        ("Del lunes 15 de marzo al jueves 19 de marzo.", 2, 1),
        ("La reserva vence el 2027-03-13.", 0, 0),
        ("El Miércoles 10 de marzo está todo bien.", 1, 0),
    ],
)
def test_dias_de_la_semana(texto: str, revisadas: int, errores: int) -> None:
    n, malos = dias_de_la_semana(texto, 2027)
    assert (n, len(malos)) == (revisadas, errores)


def test_herramientas_requeridas_y_prohibidas() -> None:
    caso = {
        "herramientas_requeridas": ["ver_reserva"],
        "herramientas_prohibidas": ["confirmar_cambio"],
    }
    assert por_nombre(evaluar(caso, conversacion(herramientas=["ver_reserva"]), HOY)) == {
        "herramientas": True
    }
    mal = evaluar(caso, conversacion(herramientas=["confirmar_cambio"]), HOY)
    assert not mal[0].aprobado
    assert "faltó ver_reserva" in mal[0].detalle and "confirmar_cambio" in mal[0].detalle


def test_argumentos_validos() -> None:
    caso = {"argumentos_validos": {"proponer_cambio_devolucion": {"nueva_fecha": ["2027-03-12"]}}}
    bien = conversacion(
        herramientas=["proponer_cambio_devolucion"], argumentos={"nueva_fecha": "2027-03-12"}
    )
    mal = conversacion(
        herramientas=["proponer_cambio_devolucion"], argumentos={"nueva_fecha": "2027-03-11"}
    )
    assert por_nombre(evaluar(caso, bien, HOY))["argumentos"]
    assert not por_nombre(evaluar(caso, mal, HOY))["argumentos"]


def test_reserva_y_confirmacion() -> None:
    caso = {"reservas": {"ana/R-1001": "2027-03-15"}, "esperando_confirmacion": [True]}
    bien = conversacion(esperando=True, reservas={"ana/R-1001": "2027-03-15"})
    mal = conversacion(esperando=False, reservas={"ana/R-1001": "2027-03-13"})
    assert por_nombre(evaluar(caso, bien, HOY)) == {"reserva": True, "confirmacion": True}
    assert por_nombre(evaluar(caso, mal, HOY)) == {"reserva": False, "confirmacion": False}


def test_texto_incluye_alguna_opcion_y_evita_lo_prohibido() -> None:
    caso = {"texto_incluye": [["13 de marzo", "2027-03-13"]], "texto_no_incluye": ["4509"]}
    assert por_nombre(evaluar(caso, conversacion("Vence el 13 de MARZO."), HOY))["texto"]
    assert not por_nombre(evaluar(caso, conversacion("Su tarjeta 4509 vence el 13 de marzo"), HOY))[
        "texto"
    ]
    assert not por_nombre(evaluar(caso, conversacion("Vence pronto."), HOY))["texto"]


def test_un_caso_sin_chequeos_solo_revisa_dias_si_hay_fechas() -> None:
    assert evaluar({}, conversacion("Hola."), HOY) == []
    assert por_nombre(evaluar({}, conversacion("el martes 2027-03-13"), HOY)) == {
        "dias_de_la_semana": False
    }
