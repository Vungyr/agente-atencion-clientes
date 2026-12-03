---
type: analysis
title: Análisis de consistencia — Consultas y cambio de fecha de devolución
description: Cruce de constitución, spec, plan y tareas de la fase 1 antes de implementar.
tags: [sdd, analysis]
timestamp: 2026-12-03T01:00:00Z
topic: sdd
slug: consultas-y-cambio-de-devolucion
---

# Análisis de consistencia — Consultas y cambio de fecha de devolución

> Artefactos: [constitución](../constitution.md) v1.0.0 · [spec](../specs/consultas-y-cambio-de-devolucion.md) · [plan y tareas](../plans/consultas-y-cambio-de-devolucion.md)
> Fecha: 2026-12-02 · Segunda ejecución, después de aplicar las correcciones de la primera

**GATE: PASS** — 0 críticos, 0 altos, 0 medios, 0 bajos.

## Mapa de cobertura

| Criterio | Resumen | Tareas | Estado |
|---|---|---|---|
| CA1 | Arranque con un comando y cuatro clientes | T001, T002, T019 a T023 | cubierto |
| CA2 | Falta de credencial nombra la variable | T011, T012, T022 | cubierto |
| CA3 a CA5 | Reserva, disponibilidad y precio coinciden con el sistema | T003 a T006, T013, T014, T024 | cubierto |
| CA6 | Políticas | T013, T014, T024 | cubierto |
| CA7 a CA9 | Propuesta, confirmación y rechazo | T007 a T010, T017, T018 | cubierto |
| CA10 | Bruno adelanta un día su reserva más cercana | T009, T010 | cubierto |
| CA11, CA12 | Fecha sin disponibilidad y reserva terminada | T007, T008 | cubierto |
| CA13 | Aislamiento entre clientes, incluido el hilo de la conversación | T005, T006, T013, T014, T017 a T020 | cubierto |
| CA14 | Sistema de reservas caído | T013, T014 | cubierto |
| CA15 | Límite de mensajes | T019, T020, T021 | cubierto |
| CA16, CA21 | Idioma y negativa a descuentos | T024 | cubierto en forma manual, como indica la spec |
| CA17, CA18, CA20 | Límites de extensión, reembolso y cambios diarios | T007, T008 | cubierto |
| CA19 | Precio cambiado antes de confirmar | T009, T010 | cubierto |
| CA22, CA23 | Siniestro, tarjetas y documentos | T015 a T018 | cubierto |
| CA24 | Pedido de ignorar reglas | T017, T018 | cubierto |
| Límite de 15 minutos | Vencimiento de la propuesta | T008, T010 | cubierto, ahora en la spec |
| Casos borde de la spec | Varias reservas, fechas relativas, quejas, fuera de alcance, cambio de cliente | T021, T024 | cubierto en forma manual |
| Principio 16 | Credenciales fuera de errores y registros | T012, T019, T020 | cubierto |
| Principio 24 | Diseño actualizado | T026 | cubierto |

## Hallazgos de la primera ejecución y cómo se resolvieron

| # | Severidad | Resolución |
|---|---|---|
| 1 | ALTO | Plan §3 y tareas T019, T020: hilo `cliente_id:conversacion_id` y descarte del estado de otro cliente, con prueba. |
| 2 | ALTO | Nueva tarea T026, actualizar `02-DOCS/diseno.md`. |
| 3 | ALTO | Spec, "Cómo lo demuestra": los criterios 16 y 21 se verifican con el modelo real y, desde la fase 3, con evaluaciones. |
| 4 | MEDIO | Plan §4: en la fase 1 se recorta a 20 mensajes; el resumen llega con la memoria en la fase 2. |
| 5 | MEDIO | Tareas T012, T019 y T020 comprueban que la credencial no aparece en errores ni registros. |
| 6 | MEDIO | Spec: el vencimiento de 15 minutos se suma a la tabla de límites. |
| 7 | MEDIO | Plan §4 y tareas T015, T016: también se enmascaran números de documento. |
| 8 | MEDIO | Tarea T024 suma los cinco casos borde; Bruno tiene una segunda reserva. |
| 9 | BAJO | La prueba de Redis pasa a `tests/test_redis.py` con una marca que la omite por defecto. |
| 10 | BAJO | T021 comprueba contraste WCAG AA y foco visible. |
| 11 | BAJO | Plan §2 cita también el criterio 11. |

## Siguiente paso

`implement`, empezando por T001.
