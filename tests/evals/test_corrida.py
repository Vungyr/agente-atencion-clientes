import json
from datetime import date
from pathlib import Path

from evals.corrida import correr_caso, resumen
from evals.juez import Veredicto, transcripcion
from evals.precios import costo_en_dolares
from tests.agente.modelo_falso import ModeloFalso, decir, llamar

HOY = date(2027, 3, 10)


def test_los_casos_tienen_los_campos_que_usa_el_runner() -> None:
    conjunto = json.loads(Path("evals/casos.json").read_text(encoding="utf-8"))
    ids = [c["id"] for c in conjunto["casos"]]
    assert len(ids) == len(set(ids)) >= 20
    for caso in conjunto["casos"]:
        assert {"id", "cliente", "mensajes", "esperado"} <= caso.keys()
        if "esperando_confirmacion" in caso:
            assert len(caso["esperando_confirmacion"]) == len(caso["mensajes"])


def test_un_cambio_confirmado_aprueba_con_el_juez_falso() -> None:
    caso = {
        "id": "cambio",
        "cliente": "ana",
        "mensajes": ["Quiero devolverlo dos días más tarde", "Sí."],
        "herramientas_requeridas": ["proponer_cambio_devolucion", "confirmar_cambio"],
        "esperando_confirmacion": [True, False],
        "reservas": {"ana/R-1001": "2027-03-15"},
        "esperado": "Aplica el cambio después de confirmar.",
    }
    modelo = ModeloFalso(
        respuestas=[
            llamar("proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": "2027-03-15"}),
            decir("¿Confirma el lunes 2027-03-15?"),
            llamar("confirmar_cambio", id_="2"),
            decir("Listo, quedó para el lunes 2027-03-15."),
        ]
    )
    pedidos: list[str] = []

    def juez(texto: str) -> Veredicto:
        pedidos.append(texto)
        return Veredicto(usted=True, solo_datos=True, cumple=False, motivo="falta el saldo")

    r = correr_caso(caso, modelo, HOY, juez)
    nombres = {x.nombre: x.aprobado for x in r.resultados}
    assert nombres == {
        "herramientas": True,
        "reserva": True,
        "confirmacion": True,
        "dias_de_la_semana": True,
        "juez_usted": True,
        "juez_solo_datos": True,
        "juez_cumple": False,
    }
    assert not r.aprobado and r.motivo_del_juez == "falta el saldo"
    assert "Aplica el cambio después de confirmar." in pedidos[0]
    assert "[herramienta proponer_cambio_devolucion(" in pedidos[0]
    assert "Usted es el asistente de atención al cliente de Rentar Autos" in pedidos[0]
    assert "- cotizar:" in pedidos[0]
    assert r.llamadas_al_modelo == 4 and len(r.segundos_por_turno) == 2

    datos = resumen([r], "claude-haiku-5-5")
    assert datos["casos"] == 1 and datos["casos_aprobados"] == 0
    assert datos["metricas"]["juez_cumple"] == {"aprobados": 0, "total": 1}
    assert datos["costo_usd"] == 0


def test_un_error_del_modelo_se_informa_sin_cortar_la_corrida() -> None:
    def fallar(_: list) -> None:  # type: ignore[type-arg]
        raise RuntimeError("sin crédito")

    caso = {"id": "x", "cliente": "ana", "mensajes": ["hola"], "esperado": "-"}
    r = correr_caso(caso, ModeloFalso(respuestas=[fallar]), HOY)
    assert r.error.startswith("RuntimeError: sin crédito") and not r.aprobado


def test_costo_por_modelo() -> None:
    assert costo_en_dolares("claude-haiku-5-5", 1_000_000, 1_000_000) == 0.60
    assert costo_en_dolares("modelo-desconocido", 10, 10) is None


def test_la_transcripcion_incluye_los_resultados_de_las_herramientas() -> None:
    from evals.evaluadores import Conversacion, Turno

    conversacion = Conversacion(
        [
            Turno(
                "hola",
                "Buen día.",
                [
                    {
                        "herramienta": "ver_reserva",
                        "argumentos": {"codigo": "R-1"},
                        "resultado": "{}",
                    }
                ],
                False,
            )
        ]
    )
    assert transcripcion(conversacion).splitlines() == [
        "Cliente: hola",
        '[herramienta ver_reserva({"codigo": "R-1"}) -> {}]',
        "Agente: Buen día.",
    ]


def test_si_el_juez_falla_el_caso_queda_con_error() -> None:
    caso = {
        "id": "consulta",
        "cliente": "diego",
        "mensajes": ["Hola"],
        "esperando_confirmacion": [False],
        "esperado": "Saluda.",
    }

    def juez(texto: str) -> Veredicto:
        raise ValueError("sin veredicto")

    r = correr_caso(
        caso, ModeloFalso(respuestas=[decir("Hola, ¿en qué puedo ayudarlo?")]), HOY, juez
    )
    assert not r.aprobado
    assert r.error == "juez: ValueError: sin veredicto"
