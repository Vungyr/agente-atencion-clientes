---
type: verification
title: Verificación de cierre — consultas-y-cambio-de-devolucion — 2026-12-03
description: Veredicto con evidencia de la fase 1 — gate del proyecto, done-check de cada tarea, criterios de aceptación y constitución.
tags: [sdd, verification]
timestamp: 2026-12-03T16:45:00Z
topic: sdd
slug: consultas-y-cambio-de-devolucion
source_state: 0957be2 (clean)
---

# Verificación de cierre — consultas-y-cambio-de-devolucion — 2026-12-03

Se trabajó directo en `main`, así que el alcance es todo lo que entró después del análisis de consistencia: de `1344ac8` a `0957be2`, 11 commits. Todas las cifras salen de una sola ejecución hecha sobre `0957be2` con el árbol limpio. Después de esa ejecución solo cambió `02-DOCS/diseno.md` (ver hallazgos), sin tocar código.

## Gate del proyecto

Comandos de `testing.commands.verify` en `02-DOCS/wiki/sdd/config.yaml`, más los controles agregados:

- `uv run ruff format --check .` → PASS (58 archivos con formato correcto)
- `uv run ruff check .` → PASS
- `uv run mypy agente reservas` → PASS (21 archivos, sin errores)
- `uv run pytest --cov` → PASS (328 pasan, 4 de Redis excluidos por marca; cobertura 96,33 %, umbral `fail_under = 80` configurado en `pyproject.toml`)
- `uv run pytest -m redis` con `redis:8.12.0` en el puerto 6379 → PASS (4 pasan)
- `pip-audit` sobre las dependencias exportadas de `uv.lock`, sin las de desarrollo → PASS (sin vulnerabilidades conocidas)
- `docker compose build` → PASS
- Búsqueda de claves (`git grep -E "sk-ant-|lsv2_pt_"`, sin `uv.lock`) → PASS (ninguna coincidencia). Es un control propio, así que se probó en las dos direcciones antes de confiar en él: con un archivo con una clave falsa encuentra la coincidencia y con uno limpio no. Límite: solo reconoce esos prefijos de claves de Anthropic y LangSmith.

## Done-check de cada tarea

- [x] T001 esqueleto → los cuatro comandos del gate terminan con código 0 (arriba).
- [x] T002 checkpointer en Redis → `tests/test_redis.py` pasa con `-m redis` y se omite sin la marca.
- [x] T003 y T004 datos de prueba → `tests/reservas/test_datos.py` en verde.
- [x] T005 y T006 consultas → `tests/reservas/test_consultas.py` en verde; `test_la_reserva_de_otro_cliente_responde_como_inexistente`.
- [x] T007 y T008 propuestas → `tests/reservas/test_propuestas.py` en verde; `test_cada_regla_rechaza_y_la_reserva_no_cambia`.
- [x] T009 y T010 confirmación → `tests/reservas/test_confirmacion.py` en verde; `test_bruno_adelanta_un_dia_y_el_saldo_baja_un_dia_de_alquiler` (75.020 pesos).
- [x] T011 y T012 configuración → `tests/agente/test_configuracion.py` en verde; el mensaje nombra la variable faltante.
- [x] T013 y T014 herramientas → `tests/agente/test_herramientas.py` en verde; `test_ninguna_herramienta_recibe_el_cliente_como_argumento`.
- [x] T015 y T016 enmascarado y siniestro → `tests/agente/test_seguridad.py` en verde.
- [x] T017 y T018 grafo → `tests/agente/test_grafo.py` en verde; confirmar en el mismo turno se rechaza (`test_confirmar_en_el_mismo_turno_de_la_propuesta_se_rechaza`).
- [x] T019 y T020 endpoints → `tests/agente/test_app.py` en verde; `test_el_mensaje_21_del_minuto_no_llega_al_agente`, `test_un_error_interno_no_muestra_la_credencial`, aislamiento entre clientes.
- [x] T021 chat web → capturas a 375, 1024 y 1440 px sin desborde, recorrido con teclado y foco visible, contraste AA calculado para cada par de colores y linter de Hallmark sin fallas. El done-check hablaba de "selector de cliente": se reemplazó por el ingreso de prueba (decisión del 2026-12-03); salir e ingresar con otra cuenta empieza otra conversación.
- [x] T022 Docker → con `.env` completo, los tres servicios quedan sanos y la API lista las cuatro cuentas (la ruta pasó de `/api/clientes` a `/api/cuentas-de-prueba` con el ingreso); sin credencial, el agente se detiene nombrando la variable.
- [x] T023 README → seguido en una copia limpia del repositorio, el chat queda disponible.
- [x] T024 verificación con el modelo real → `02-DOCS/wiki/sdd/verificacion/consultas-y-cambio-de-devolucion.md`, cada criterio y caso borde marcado.
- [x] T026 diseño → `02-DOCS/diseno.md` nombra las ocho herramientas, las dos rutas del cambio y el hilo `cliente_id:conversacion_id`.
- [x] T025 todas las comprobaciones → el gate de arriba.

## Criterios de aceptación (spec)

Los 24 criterios tienen evidencia observable. El detalle, con las transcripciones, está en `02-DOCS/wiki/sdd/verificacion/consultas-y-cambio-de-devolucion.md`:

- CA1 a CA18 y CA21 a CA24: verificados con el modelo real (`claude-haiku-5-5`) o a mano (CA1, CA2 y CA14), y además cubiertos por pruebas automáticas.
- CA19 (precio cambiado al confirmar) y CA20 (cuarto cambio del día): por pruebas automáticas, porque la tarifa y el contador no se pueden forzar desde afuera con el sistema en marcha.

## Constitución

- Principios 5 a 9, 11 a 17, 19, 21 y 24: cumplen, con la evidencia de arriba.
- 10: cumple. La referencia a `diseno.md` § 13 se había corrido; se corrigió (ver hallazgos).
- 12 y 14: los 15 commits tienen un solo autor (`victor sanabria`), formato gitmoji con Conventional Commits y ningún pie de IA.
- 13: todo se commiteó en `main`; nada se publicó todavía.
- 18 y 20: no aplican en la fase 1 (no hay panel ni memoria de largo plazo).
- 22: al modelo le llegan como máximo 20 mensajes. El resumen de los anteriores queda para la fase 2, según la decisión del 2026-12-02 en `decisions.md`.
- 23: decisiones registradas, incluidas las tres del 2026-12-03.

## Plan de reversión

- Código: `git revert --no-edit 1344ac8^..0957be2` deja `main` como estaba al terminar el análisis. No hay migraciones: la base de reservas es SQLite en memoria y se recrea al arrancar.
- Datos: las conversaciones viven en Redis y vencen solas a las 24 horas; `docker compose down` las borra junto con los contenedores.
- No hay flags ni configuración remota.

## Capas no ejecutadas

- **NO-APLICA** — migraciones: no hay base persistente.
- **NO-APLICA** — build del front: es HTML, CSS y JavaScript sin empaquetador.
- **SUSTITUIDA** — pruebas de mutación: no hay herramienta configurada. Se sustituyó por 43 mutaciones hechas a mano por el revisor de pruebas sobre la sesión, las cookies y los pasos del agente. No cubre la API de reservas ni el grafo fuera de esos puntos.
- **SUSTITUIDA** — cobertura de las líneas cambiadas: se midió la cobertura global (96,33 %), no la de cada diff. La global puede no notar líneas nuevas sin probar.
- **SUSTITUIDA** — evidencia de la fase roja del TDD: las pruebas y la implementación de cada bloque entraron en el mismo commit, así que desde git no se puede reproducir que cada prueba falló antes de su implementación.
- **SUSTITUIDA** — accesibilidad: contraste calculado, recorrido con teclado y capturas con Playwright. No se probó con un lector de pantalla real.

## Hallazgos

- **Falta el archivo de progreso** (`02-DOCS/wiki/sdd/progress/consultas-y-cambio-de-devolucion.md`). La evidencia por tarea quedó en el ledger de revisión de rsc (`.rsc/review-ledger.jsonl`, con rondas para las 26 tareas y paneles de tres revisores en las de mayor riesgo) y en los commits de cada bloque. Queda como hueco de trazabilidad, sin efecto en el comportamiento.
- **Referencia rota en la constitución, corregida.** Al agregar la sección del cambio de fecha, T026 corrió la numeración de `diseno.md` y la estructura del repositorio pasó a § 14, mientras el principio 10 dice § 13. Se volvió a § 13 pasando esa sección a subsección 6.1, sin tocar la constitución.

## Hallazgos descartados

- "El principio 22 no se cumple porque no hay resumen" — descartado: `decisions.md`, fila del 2026-12-02, deja el resumen para la fase 2 junto con la memoria; el límite de 20 mensajes lo cubren `test_el_historial_que_recibe_el_modelo_se_recorta_a_20_mensajes` y `test_recortar_deja_exactamente_los_ultimos_veinte` en `tests/agente/test_grafo.py`.

## Veredicto: PASS

Todas las capas del gate corrieron en verde, cada done-check y cada criterio tienen evidencia, y el plan de reversión está escrito. Sigue `review`.
