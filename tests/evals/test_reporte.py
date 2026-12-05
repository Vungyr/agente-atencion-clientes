from pydantic import SecretStr

from agente.configuracion import Configuracion
from evals.__main__ import configuracion_del_juez, reporte_markdown


def _config() -> Configuracion:
    return Configuracion(
        proveedor="anthropic",
        modelo="claude-haiku-5-5",
        credencial=SecretStr("x"),
        url_reservas="http://reservas:8001",
        url_redis="redis://redis:6379",
        trazas_activas=False,
    )


def test_el_juez_usa_el_modelo_del_agente_si_no_se_pide_otro() -> None:
    config = _config()
    assert configuracion_del_juez(config, None) is config


def test_el_juez_cambia_solo_el_modelo() -> None:
    juez = configuracion_del_juez(_config(), "claude-sonnet-5-5")
    assert juez.modelo == "claude-sonnet-5-5"
    assert juez.proveedor == "anthropic"
    assert juez.credencial.get_secret_value() == "x"


def _datos(juez: str | None) -> dict[str, object]:
    return {
        "fecha": "2026-12-04 10:00",
        "modelo": "claude-haiku-5-5",
        "juez": juez,
        "casos": 2,
        "casos_aprobados": 2,
        "metricas": {"herramientas": {"aprobados": 1, "total": 1}},
        "llamadas_al_modelo": 2,
        "tokens_entrada": 1000,
        "tokens_salida": 50,
        "costo_usd": 0.0001,
        "segundos_por_turno_mediana": 1.0,
        "segundos_por_turno_maximo": 1.0,
    }


def test_el_reporte_dice_que_modelo_juzgo() -> None:
    texto = reporte_markdown(_datos("claude-sonnet-5-5"), [])
    assert "Modelo `claude-haiku-5-5`, juez `claude-sonnet-5-5`, 2 casos" in texto


def test_el_reporte_aclara_cuando_no_hubo_juez() -> None:
    assert "sin juez" in reporte_markdown(_datos(None), [])
