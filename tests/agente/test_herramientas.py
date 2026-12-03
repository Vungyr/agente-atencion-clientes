"""Herramientas del agente contra la API de reservas real, en el mismo proceso."""

import json
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agente.cliente_reservas import ClienteReservas, ErrorReservas
from agente.estado import EstadoConversacion
from agente.herramientas import PROPUESTA_DE_OTRO_TURNO, crear_herramientas
from agente.politicas import POLITICAS
from agente.seguridad import MENSAJE_SINIESTRO_CON_HERIDOS, MENSAJE_SINIESTRO_SIN_HERIDOS
from reservas.base import BaseReservas
from reservas.modelos import Tarifa
from tests.agente.conftest import HOY, Ejecutar, reservas_caidas, texto


def dia(n: int) -> str:
    return (HOY + timedelta(days=n)).isoformat()


def mostrada(propuesta: dict[str, Any]) -> dict[str, Any]:
    """La propuesta como queda cuando el turno terminó con una respuesta al cliente."""
    return {**propuesta, "mostrada": True}


def test_ninguna_herramienta_recibe_el_cliente_como_argumento(cliente_reservas: Any) -> None:
    for herramienta in crear_herramientas(cliente_reservas):
        visibles = herramienta.tool_call_schema.model_json_schema().get("properties", {})
        assert "cliente_id" not in visibles
        assert "state" not in visibles


def test_buscar_reservas_devuelve_las_del_cliente_de_la_sesion(ejecutar: Ejecutar) -> None:
    resultado = texto(ejecutar("buscar_reservas", cliente_id="ana"))
    assert "R-1001" in resultado and "Fiat Cronos" in resultado
    assert "R-1002" not in resultado


def test_buscar_reservas_sin_reservas(ejecutar: Ejecutar) -> None:
    assert "no tiene reservas" in texto(ejecutar("buscar_reservas", cliente_id="diego"))


def test_ver_reserva_incluye_saldo_y_devolucion(ejecutar: Ejecutar) -> None:
    datos = json.loads(texto(ejecutar("ver_reserva", {"codigo": "R-1001"}, cliente_id="ana")))
    assert datos["saldo"] == 152_500
    assert datos["devolucion"] == dia(3)
    assert datos["sucursal_devolucion"] == "Aeropuerto"


@pytest.mark.parametrize("cliente_id", ["diego", "bruno"])
def test_ver_la_reserva_de_otro_cliente_no_muestra_datos(
    ejecutar: Ejecutar, cliente_id: str
) -> None:
    resultado = texto(ejecutar("ver_reserva", {"codigo": "R-1001"}, cliente_id=cliente_id))
    assert "No existe esa reserva" in resultado
    assert "Fiat" not in resultado and "152" not in resultado


def test_consultar_disponibilidad(ejecutar: Ejecutar) -> None:
    resultado = texto(
        ejecutar(
            "consultar_disponibilidad",
            {"desde": dia(5), "hasta": dia(9), "categoria": "compacto"},
            cliente_id="diego",
        )
    )
    assert "Volkswagen Polo" in resultado and "Toyota Yaris" not in resultado


def test_consultar_disponibilidad_sin_autos(ejecutar: Ejecutar) -> None:
    resultado = texto(
        ejecutar(
            "consultar_disponibilidad",
            {"desde": dia(2), "hasta": dia(5), "categoria": "suv"},
            cliente_id="diego",
        )
    )
    assert "No hay autos disponibles" in resultado


def test_cotizar_devuelve_el_total_del_sistema(ejecutar: Ejecutar) -> None:
    datos = json.loads(
        texto(
            ejecutar(
                "cotizar",
                {"desde": dia(5), "hasta": dia(8), "categoria": "economico"},
                cliente_id="diego",
            )
        )
    )
    assert datos["total"] == 181_500


def test_cotizar_con_fechas_invalidas_devuelve_un_mensaje_legible(ejecutar: Ejecutar) -> None:
    resultado = texto(
        ejecutar(
            "cotizar", {"desde": dia(5), "hasta": dia(5), "categoria": "suv"}, cliente_id="diego"
        )
    )
    assert resultado.startswith("No se pudo")


@pytest.mark.parametrize("tema", sorted(POLITICAS))
def test_ver_politica(ejecutar: Ejecutar, tema: str) -> None:
    assert texto(ejecutar("ver_politica", {"tema": tema})) == POLITICAS[tema]


def test_hay_seis_politicas() -> None:
    assert set(POLITICAS) == {
        "seguro",
        "combustible",
        "cancelacion",
        "mascotas",
        "conductores",
        "deposito",
    }


def test_proponer_guarda_la_propuesta_pendiente_con_el_turno(ejecutar: Ejecutar) -> None:
    resultado = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=4
    )
    pendiente = resultado["propuesta_pendiente"]
    assert pendiente["turno"] == 4 and pendiente["id"]
    assert pendiente["codigo"] == "R-1001" and pendiente["nueva_fecha"] == dia(5)
    datos = json.loads(texto(resultado))
    assert datos["diferencia"] == 121_000
    assert datos["nuevo_saldo"] == 273_500
    assert "id" not in datos


def test_proponer_fuera_de_reglas_explica_el_motivo(ejecutar: Ejecutar) -> None:
    resultado = ejecutar("proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(11)})
    assert "persona del equipo" in texto(resultado)
    assert resultado.get("propuesta_pendiente") is None


def test_un_cuarto_cambio_en_el_dia_no_se_propone(
    ejecutar: Ejecutar, base: BaseReservas, ahora: datetime
) -> None:
    for _ in range(3):
        base.registrar_cambio("R-1001", ahora)
    resultado = ejecutar("proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)})
    assert "(limite_diario_alcanzado)" in texto(resultado)
    assert resultado.get("propuesta_pendiente") is None


def test_confirmar_dos_turnos_despues_de_la_propuesta_se_rechaza(ejecutar: Ejecutar) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=2
    )["propuesta_pendiente"]
    resultado = ejecutar("confirmar_cambio", turno=4, propuesta_pendiente=mostrada(propuesta))
    assert texto(resultado) == PROPUESTA_DE_OTRO_TURNO
    datos = json.loads(texto(ejecutar("ver_reserva", {"codigo": "R-1001"})))
    assert datos["devolucion"] == dia(3)


def test_una_propuesta_desactualizada_no_se_vuelve_a_proponer(ejecutar: Ejecutar) -> None:
    primera = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=2
    )["propuesta_pendiente"]
    segunda = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(4)}, turno=2
    )["propuesta_pendiente"]
    ejecutar("confirmar_cambio", turno=3, propuesta_pendiente=mostrada(primera))
    resultado = ejecutar("confirmar_cambio", turno=3, propuesta_pendiente=mostrada(segunda))
    assert "(propuesta_desactualizada)" in texto(resultado)
    assert resultado["propuesta_pendiente"] is None


def test_confirmar_sin_propuesta_pendiente(ejecutar: Ejecutar) -> None:
    assert "No hay ninguna propuesta" in texto(ejecutar("confirmar_cambio"))


def test_confirmar_en_el_mismo_turno_de_la_propuesta_se_rechaza(ejecutar: Ejecutar) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=2
    )["propuesta_pendiente"]
    resultado = ejecutar("confirmar_cambio", turno=2, propuesta_pendiente=propuesta)
    assert "esperar" in texto(resultado)
    assert resultado["propuesta_pendiente"] == propuesta
    datos = json.loads(texto(ejecutar("ver_reserva", {"codigo": "R-1001"})))
    assert datos["devolucion"] == dia(3)


def test_confirmar_en_el_turno_siguiente_aplica_el_cambio(ejecutar: Ejecutar) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=2
    )["propuesta_pendiente"]
    resultado = ejecutar("confirmar_cambio", turno=3, propuesta_pendiente=mostrada(propuesta))
    assert resultado["propuesta_pendiente"] is None
    assert json.loads(texto(resultado))["devolucion"] == dia(5)


def test_confirmar_una_propuesta_que_no_se_mostro_se_rechaza(
    ejecutar: Ejecutar, base: BaseReservas
) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=1
    )["propuesta_pendiente"]
    resultado = ejecutar("confirmar_cambio", turno=2, propuesta_pendiente=propuesta)
    assert "no llegó a mostrarse" in texto(resultado)
    assert base.obtener_reserva("ana", "R-1001").devolucion == HOY + timedelta(days=3)  # type: ignore[union-attr]


def test_confirmar_la_propuesta_de_otro_cliente_no_aplica_nada(ejecutar: Ejecutar) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=1
    )["propuesta_pendiente"]
    resultado = ejecutar(
        "confirmar_cambio", cliente_id="diego", turno=2, propuesta_pendiente=mostrada(propuesta)
    )
    assert texto(resultado).startswith("No se pudo")
    assert resultado["propuesta_pendiente"] is None
    datos = json.loads(texto(ejecutar("ver_reserva", {"codigo": "R-1001"})))
    assert datos["devolucion"] == dia(3)


def test_informar_siniestro_devuelve_el_mensaje_fijo(ejecutar: Ejecutar) -> None:
    assert (
        texto(ejecutar("informar_siniestro", {"hay_heridos": True}))
        == MENSAJE_SINIESTRO_CON_HERIDOS
    )
    assert (
        texto(ejecutar("informar_siniestro", {"hay_heridos": False}))
        == MENSAJE_SINIESTRO_SIN_HERIDOS
    )


@pytest.mark.parametrize(
    ("nombre", "argumentos"),
    [
        ("buscar_reservas", {}),
        ("ver_reserva", {"codigo": "R-1001"}),
        (
            "consultar_disponibilidad",
            {"desde": "2027-03-15", "hasta": "2027-03-18", "categoria": "suv"},
        ),
        ("cotizar", {"desde": "2027-03-15", "hasta": "2027-03-18", "categoria": "suv"}),
        ("proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": "2027-03-15"}),
    ],
)
def test_con_el_sistema_caido_avisa_y_no_inventa(nombre: str, argumentos: dict[str, Any]) -> None:
    grafo = StateGraph(EstadoConversacion)
    grafo.add_node("h", ToolNode(crear_herramientas(reservas_caidas())))
    grafo.add_edge(START, "h")
    grafo.add_edge("h", END)
    resultado = grafo.compile().invoke(
        {
            "cliente_id": "ana",
            "turno": 1,
            "messages": [
                AIMessage(content="", tool_calls=[{"name": nombre, "args": argumentos, "id": "1"}])
            ],
        }
    )
    assert "no responde" in texto(resultado)


def test_todas_las_herramientas_tienen_descripcion(cliente_reservas: Any) -> None:
    assert all(h.description.strip() for h in crear_herramientas(cliente_reservas))


@pytest.mark.parametrize(
    "codigo",
    ["../reservas", "../salud", "R-1001?x=1", "R-1001/../R-1002", "R-1001\n", "", "R 1001"],
)
def test_un_codigo_malicioso_no_cambia_la_ruta(ejecutar: Ejecutar, codigo: str) -> None:
    for nombre, argumentos in (
        ("ver_reserva", {"codigo": codigo}),
        ("proponer_cambio_devolucion", {"codigo": codigo, "nueva_fecha": dia(5)}),
    ):
        resultado = ejecutar(nombre, argumentos)
        assert "no es válido" in texto(resultado)
        assert resultado.get("propuesta_pendiente") is None


def test_no_se_puede_confirmar_desde_proponer_con_un_codigo_armado(
    ejecutar: Ejecutar, base: BaseReservas
) -> None:
    propuesta = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=1
    )["propuesta_pendiente"]
    ejecutar(
        "proponer_cambio_devolucion",
        {"codigo": f"../propuestas/{propuesta['id']}/confirmacion?", "nueva_fecha": dia(5)},
        turno=1,
    )
    assert base.obtener_reserva("ana", "R-1001").devolucion == HOY + timedelta(days=3)  # type: ignore[union-attr]


def test_una_respuesta_que_no_es_json_cuenta_como_sistema_caido() -> None:
    def html(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>proxy</html>")

    reservas = ClienteReservas(
        httpx.Client(transport=httpx.MockTransport(html), base_url="http://x")
    )
    with pytest.raises(ErrorReservas) as error:
        reservas.listar("ana")
    assert error.value.codigo == "sistema_no_disponible"


def test_confirmar_con_el_sistema_caido_avisa_y_limpia_la_pendiente() -> None:
    grafo = StateGraph(EstadoConversacion)
    grafo.add_node("h", ToolNode(crear_herramientas(reservas_caidas())))
    grafo.add_edge(START, "h")
    grafo.add_edge("h", END)
    resultado = grafo.compile().invoke(
        {
            "cliente_id": "ana",
            "turno": 2,
            "propuesta_pendiente": {"id": "a" * 32, "turno": 1, "mostrada": True},
            "messages": [
                AIMessage(
                    content="", tool_calls=[{"name": "confirmar_cambio", "args": {}, "id": "1"}]
                )
            ],
        }
    )
    assert "no responde" in texto(resultado)
    assert resultado["propuesta_pendiente"] is None


def test_si_el_precio_cambio_hay_que_confirmar_la_nueva_en_otro_turno(
    ejecutar: Ejecutar, base: BaseReservas
) -> None:
    vieja = ejecutar(
        "proponer_cambio_devolucion", {"codigo": "R-1001", "nueva_fecha": dia(5)}, turno=1
    )["propuesta_pendiente"]
    base.guardar_tarifa(
        Tarifa("economico", precio_diario=45_000, seguro_diario=10_000, impuestos_porcentaje=21)
    )

    resultado = ejecutar("confirmar_cambio", turno=2, propuesta_pendiente=mostrada(vieja))

    assert "El precio cambió" in texto(resultado)
    # El id de la propuesta nueva no se muestra: el modelo no puede usarlo ni llega al navegador.
    assert '"id"' not in texto(resultado)
    nueva = resultado["propuesta_pendiente"]
    assert nueva["id"] != vieja["id"] and nueva["turno"] == 2
    # La propuesta nueva todavía no se mostró y conserva reserva y fecha por si vence.
    assert "mostrada" not in nueva
    assert nueva["codigo"] == "R-1001" and nueva["nueva_fecha"] == dia(5)
    assert base.obtener_reserva("ana", "R-1001").devolucion == HOY + timedelta(days=3)  # type: ignore[union-attr]
    assert "esperar" in texto(ejecutar("confirmar_cambio", turno=2, propuesta_pendiente=nueva))
    aplicada = ejecutar("confirmar_cambio", turno=3, propuesta_pendiente=mostrada(nueva))
    assert json.loads(texto(aplicada))["total"] == 7 * 66_550


def test_un_precio_cambiado_sin_propuesta_nueva_no_rompe_la_herramienta() -> None:
    def respuesta(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            json={"error": {"codigo": "precio_cambiado", "mensaje": "cambió"}, "propuesta": {}},
        )

    reservas = ClienteReservas(
        httpx.Client(transport=httpx.MockTransport(respuesta), base_url="http://x")
    )
    grafo = StateGraph(EstadoConversacion)
    grafo.add_node("h", ToolNode(crear_herramientas(reservas)))
    grafo.add_edge(START, "h")
    grafo.add_edge("h", END)
    resultado = grafo.compile().invoke(
        {
            "cliente_id": "ana",
            "turno": 2,
            "propuesta_pendiente": {"id": "a" * 32, "turno": 1, "mostrada": True},
            "messages": [
                AIMessage(
                    content="", tool_calls=[{"name": "confirmar_cambio", "args": {}, "id": "1"}]
                )
            ],
        }
    )
    assert texto(resultado).startswith("No se pudo")
    assert resultado["propuesta_pendiente"] is None


def test_cada_fecha_viene_con_su_dia_de_la_semana(ejecutar: Ejecutar) -> None:
    [reserva] = json.loads(texto(ejecutar("buscar_reservas")))
    for campo in ("retiro", "devolucion"):
        dia = date.fromisoformat(reserva[campo])
        nombres = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
        assert reserva[f"{campo}_dia"] == nombres[dia.weekday()]
