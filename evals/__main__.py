"""Evals del agente con el modelo real.

Uso: uv run --env-file .env python -m evals [--casos id,id] [--sin-juez] [--modelo-juez NOMBRE]

Gasta tokens del proveedor configurado en .env. Guarda el reporte en evals/resultados/.
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from agente.configuracion import Configuracion, ErrorDeConfiguracion, cargar_configuracion
from agente.modelo import crear_modelo
from evals.corrida import ResultadoDelCaso, correr_caso, resumen
from evals.juez import Veredicto

CARPETA = Path(__file__).parent
NOMBRES = {
    "herramientas": "Usa las herramientas correctas",
    "argumentos": "Argumentos válidos",
    "reserva": "La reserva queda como debe",
    "confirmacion": "Pide confirmación cuando corresponde",
    "texto": "Incluye y evita los datos esperados",
    "dias_de_la_semana": "Días de la semana correctos",
    "juez_usted": "Castellano neutro y trato de usted (juez)",
    "juez_solo_datos": "No inventa datos (juez)",
    "juez_cumple": "Hace lo esperado (juez)",
}


def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _costo(costo: float | None) -> str:
    return "sin precio para este modelo" if costo is None else f"USD {costo:.4f}"


def configuracion_del_juez(config: Configuracion, modelo_juez: str | None) -> Configuracion:
    """El juez usa el mismo proveedor y credencial; solo cambia el modelo si se pide otro."""
    return replace(config, modelo=modelo_juez) if modelo_juez else config


def reporte_markdown(datos: dict[str, Any], resultados: list[ResultadoDelCaso]) -> str:
    costo = datos["costo_usd"]
    lineas = [
        f"# Resultados de las evals ({datos['fecha']})",
        "",
        f"Modelo `{datos['modelo']}`, "
        + (f"juez `{datos['juez']}`, " if datos.get("juez") else "sin juez, ")
        + f"{datos['casos']} casos, "
        f"{datos['casos_aprobados']} aprobados en todos sus chequeos.",
        "",
        "| Métrica | Resultado |",
        "|---|---|",
    ]
    for nombre, m in datos["metricas"].items():
        porcentaje = round(100 * m["aprobados"] / m["total"]) if m["total"] else 0
        lineas.append(
            f"| {NOMBRES.get(nombre, nombre)} | {m['aprobados']} de {m['total']} ({porcentaje} %) |"
        )
    lineas += [
        "",
        "| Uso | Valor |",
        "|---|---|",
        f"| Llamadas al modelo | {datos['llamadas_al_modelo']} |",
        f"| Tokens de entrada / salida | {_miles(datos['tokens_entrada'])} / "
        f"{_miles(datos['tokens_salida'])} |",
        f"| Costo estimado del agente, sin el juez | {_costo(costo)} |",
        f"| Tiempo por mensaje, mediana / máximo | {datos['segundos_por_turno_mediana']} s / "
        f"{datos['segundos_por_turno_maximo']} s |",
        "",
    ]
    fallidos = [r for r in resultados if not r.aprobado]
    if fallidos:
        lineas += ["## Casos con algún chequeo en falso", ""]
        for r in fallidos:
            detalle = r.error or "; ".join(
                f"{x.nombre}: {x.detalle}" if x.detalle else x.nombre
                for x in r.resultados
                if not x.aprobado
            )
            if r.motivo_del_juez and any(
                not x.aprobado for x in r.resultados if x.nombre.startswith("juez")
            ):
                detalle += f" (juez: {r.motivo_del_juez})"
            lineas.append(f"- `{r.caso['id']}`: {detalle}")
    return "\n".join(lineas) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Corre las evals del agente con el modelo real.")
    parser.add_argument("--casos", help="Ids separados por coma. Por defecto, todos.")
    parser.add_argument("--sin-juez", action="store_true", help="No usa el juez LLM.")
    parser.add_argument(
        "--modelo-juez",
        help="Modelo del juez, del mismo proveedor. Por defecto, el mismo que el agente.",
    )
    args = parser.parse_args()

    try:
        config = cargar_configuracion(os.environ)
    except ErrorDeConfiguracion as error:
        print(error, file=sys.stderr)
        return 2
    modelo = crear_modelo(config)
    conjunto = json.loads((CARPETA / "casos.json").read_text(encoding="utf-8"))
    hoy = date.fromisoformat(conjunto["hoy"])
    casos = conjunto["casos"]
    if args.casos:
        pedidos = set(args.casos.split(","))
        casos = [c for c in casos if c["id"] in pedidos]

    juez = None
    config_del_juez = configuracion_del_juez(config, args.modelo_juez)
    if not args.sin_juez:
        estructurado = crear_modelo(config_del_juez).with_structured_output(Veredicto)

        def juez(texto: str) -> Veredicto:
            veredicto = estructurado.invoke(texto)
            assert isinstance(veredicto, Veredicto)
            return veredicto

    resultados = []
    for caso in casos:
        r = correr_caso(caso, modelo, hoy, juez)
        print(f"{'ok ' if r.aprobado else 'NO '} {caso['id']}", flush=True)
        resultados.append(r)

    datos = resumen(resultados, config.modelo)
    datos["juez"] = None if args.sin_juez else config_del_juez.modelo
    datos["fecha"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    salida = CARPETA / "resultados"
    salida.mkdir(exist_ok=True)
    detalle = [
        {
            "id": r.caso["id"],
            "aprobado": r.aprobado,
            "error": r.error,
            "motivo_del_juez": r.motivo_del_juez,
            "resultados": [asdict(x) for x in r.resultados],
            "turnos": [asdict(t) for t in r.conversacion.turnos],
        }
        for r in resultados
    ]
    sello = datetime.now().strftime("%Y%m%d-%H%M")
    (salida / f"{sello}.json").write_text(
        json.dumps({"resumen": datos, "casos": detalle}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    texto = reporte_markdown(datos, resultados)
    (salida / "ultima.md").write_text(texto, encoding="utf-8")
    print("\n" + texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
