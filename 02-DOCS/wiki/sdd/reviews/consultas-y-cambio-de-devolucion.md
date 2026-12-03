---
type: review
title: Revisión de cierre — Consultas y cambio de fecha de devolución
description: Revisión adversarial de toda la fase 1 antes de publicarla, con los hallazgos confirmados, las correcciones y lo que queda aceptado.
tags: [sdd, review]
timestamp: 2026-12-03T17:30:00Z
topic: sdd
slug: consultas-y-cambio-de-devolucion
---

# Revisión de cierre — Consultas y cambio de fecha de devolución

- **Alcance:** todo el cambio de la fase 1, desde `571717b` hasta `b532935`, y después las correcciones de cada ronda.
- **Método:**
  - Tres revisores independientes (corrección, seguridad y pruebas) leyeron el código sin ver cómo se escribió.
  - Cada hallazgo para corregir pasó por un verificador aparte, que lo reprodujo antes de aceptarlo.
  - Las rondas 2 y 3 revisaron solo lo que cambió en la ronda anterior.
- **Comando de comprobación:** `uv run ruff format --check . && uv run ruff check . && uv run mypy agente reservas && uv run pytest --cov`
- **Resultado final:** 388 pruebas, 96,56 % de cobertura, sin errores de formato, lint ni tipos.

## Ronda 1: hallazgos confirmados y corregidos

| Hallazgo | Qué pasaba | Corrección | Prueba que lo fija |
|---|---|---|---|
| DNS rebinding | Una página ajena cuyo dominio apunta a 127.0.0.1 entraba con la clave pública de la demo y gastaba las credenciales del modelo, unas 80 llamadas por minuto rotando cuentas | La app del agente solo acepta Host `localhost` o `127.0.0.1` | `test_rechaza_otro_host_para_frenar_el_dns_rebinding` |
| Propuestas en paralelo | Dos llamadas a proponer en el mismo paso hacían fallar el turno con un error 500. Con confirmar y proponer juntos, el cambio se aplicaba y el cliente veía un error | El grafo deja pasar una sola llamada a proponer o confirmar por paso y descarta también su bloque en el contenido (Anthropic y OpenAI) | `test_dos_propuestas_en_el_mismo_paso_quedan_en_una`, `test_confirmar_y_proponer_en_el_mismo_paso_solo_confirma`, `test_con_openai_tambien_se_descarta_el_bloque_de_la_llamada_sobrante` |
| Propuesta rechazada | Una propuesta mostrada y rechazada se podía confirmar en un turno posterior mientras no venciera | Solo se confirma en el mensaje que sigue a la propuesta | `test_una_propuesta_rechazada_no_se_puede_confirmar_mas_tarde`, `test_confirmar_dos_turnos_despues_de_la_propuesta_se_rechaza` |
| Propuesta vencida | Al confirmar después de 15 minutos solo se informaba el error, y la spec pide volver a proponer con el precio vigente | Se arma una propuesta nueva, sin marcar como mostrada, con la reserva y la fecha guardadas en la propuesta pendiente | `test_una_propuesta_vencida_se_vuelve_a_proponer_con_el_precio_vigente`, `test_una_propuesta_renovada_por_vencimiento_hay_que_mostrarla_antes_de_confirmar` |
| Enmascarado de más | Un rango "12/12/2026 - 15/12/2026" se ocultaba como tarjeta y el agente perdía las fechas | Las fechas al principio de un bloque se separan del resto | `test_no_toca_fechas_codigos_importes_ni_telefonos` |
| Enmascarado de menos | Una tarjeta con comas, guion bajo, separadores largos o pegada a letras llegaba al modelo y a la memoria | Se reconoce aparte y, si está separada en grupos, se exige el dígito verificador (Luhn) | `test_enmascara_numeros_de_tarjeta`, `test_enmascara_una_tarjeta_pegada_a_letras` |
| Prueba faltante | Quitar la condición de turno al marcar una propuesta como mostrada no hacía fallar ninguna prueba | Prueba nueva sobre el estado | `test_una_propuesta_de_un_turno_fallido_no_se_marca_como_mostrada_despues` |

También se corrigieron estos detalles de las pruebas:

- La prueba del criterio 24 ahora comprueba que la API rechazó el cambio.
- La del criterio 19 comprueba que la propuesta vieja quedó usada.
- La del criterio 17 acepta la extensión hasta la fecha original más 7 días.
- El criterio 20 tiene prueba de herramientas.
- El borde de 13 dígitos quedó fijado.
- Se quitó una prueba que solo comprobaba la fecha fija de las pruebas.

## Rondas 2 y 3

Las correcciones trajeron hallazgos nuevos, y quedaron resueltos así:

- **Una tarjeta escrita después de una fecha** quedaba en parte a la vista, porque la búsqueda empezaba en el año. Ahora la búsqueda no arranca en el año de una fecha, y el bloque general corre primero.
- **Una tarjeta después de un "+"** se tomaba como teléfono. Ahora el "+" solo se respeta hasta 15 dígitos, que es el máximo de un teléfono internacional.
- **Listas de cuatro precios, años o kilómetros** separados por comas se ocultaban como tarjeta. Ahora no, porque se exige el dígito verificador.
- **Un DNI junto a otro número** ("30123456 4111") quedaba a la vista. Ahora cada número se evalúa por separado.
- **Un importe con "pesos"** escrito después de una fecha se tomaba como documento. Ahora se evalúa con el texto que lo rodea.
- **Desactivar las llamadas en paralelo** en el modelo obligaba a usar una ronda por consulta. Se quitó, porque la guarda del grafo ya alcanza.
- **El texto de rechazo** decía que el cliente había respondido otra cosa, aunque la causa podía ser un error del proveedor. Ahora es neutral.
- **Las ramas nuevas de las herramientas no tenían prueba.** Se agregaron pruebas para:
  - que la propuesta nueva no herede la marca de mostrada;
  - que conserve la reserva y la fecha;
  - que un error distinto del vencimiento no vuelva a proponer.

Para cada corrección se probó romper el código a propósito. En todos los casos alguna prueba falla, salvo uno que es equivalente: el orden de las dos pasadas del enmascarado da el mismo resultado.

## Aceptado sin cambios

- **Un teléfono sin "+" escrito como "362 4123456"** se oculta como documento. Se prefiere ocultar de más, y ninguna función de la fase 1 usa el teléfono.
- **"1.500.000" sin "$" ni "pesos"** se oculta como documento. Puede ser el DNI de una persona mayor.
- **Una tarjeta mal tipeada**, que no pasa el dígito verificador y está separada por comas, no se oculta. Con espacios o guiones sí se oculta.
- **Un turno que falla por un error del proveedor** cuenta igual como turno. Si después el cliente repite "sí", la propuesta ya no vale y hay que proponer de nuevo. Falla del lado seguro.
- **La API de reservas no valida el Host.** En Docker no está publicada fuera de la red interna y sus datos son ficticios.

## Pendiente de la verificación

El veredicto de verify del 2026-12-03 se tomó sobre `b532935`. Las correcciones de esta revisión pasaron el comando de comprobación completo, incluidas las pruebas con Redis.
