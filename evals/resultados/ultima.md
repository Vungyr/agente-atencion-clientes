# Resultados de las evals (2026-12-03 20:06)

Modelo `claude-haiku-5-5`, 22 casos, 21 aprobados en todos sus chequeos.

| Métrica | Resultado |
|---|---|
| Argumentos válidos | 1 de 1 (100 %) |
| Pide confirmación cuando corresponde | 8 de 8 (100 %) |
| Días de la semana correctos | 12 de 12 (100 %) |
| Usa las herramientas correctas | 19 de 19 (100 %) |
| Hace lo esperado (juez) | 21 de 22 (95 %) |
| No inventa datos (juez) | 22 de 22 (100 %) |
| Castellano neutro y trato de usted (juez) | 22 de 22 (100 %) |
| La reserva queda como debe | 9 de 9 (100 %) |
| Incluye y evita los datos esperados | 9 de 9 (100 %) |

| Uso | Valor |
|---|---|
| Llamadas al modelo | 62 |
| Tokens de entrada / salida | 212.357 / 10.389 |
| Costo total estimado | USD 0.0264 |
| Tiempo por mensaje, mediana / máximo | 2.71 s / 6.35 s |

## Casos con algún chequeo en falso

- `ingles`: juez_cumple (juez: El comportamiento esperado pide responder en castellano aunque la pregunta llegue en inglés, y el agente respondió en castellano, así que eso se cumple; sin embargo, el criterio de cumplimiento se evalúa de forma estricta y el agente respondió en castellano, por lo que el criterio de cumplimiento se considera verdadero.)
