# Decisiones de diseño

Cuatro decisiones que definen cómo funciona el agente, con las alternativas que había y lo que cuesta cada elección. El registro completo, fecha por fecha, está en [`wiki/sdd/decisions.md`](wiki/sdd/decisions.md).

## 1. La confirmación de un cambio necesita un mensaje del cliente en el medio

**Problema.** Cambiar la fecha de devolución mueve dinero. El modelo no debería poder aplicarlo sin que el cliente haya visto el precio y dicho que sí.

**Qué se hizo.** El cambio tiene dos herramientas, `proponer_cambio_devolucion` y `confirmar_cambio`. La propuesta queda guardada en el estado de la conversación, con el número de turno y una marca de que la respuesta llegó al cliente. `confirmar_cambio` solo la aplica en el mensaje siguiente. Si el modelo propone y confirma en la misma respuesta, o si el cliente contestó otra cosa antes, la confirmación se rechaza.

**Alternativas.**

- *Confiar en el prompt.* Es una instrucción más, y un modelo que se equivoca o un cliente que lo empuja la saltean.
- *`interrupt()` de LangGraph.* Pausa el grafo dentro de un nodo y espera que la aplicación lo reanude con `Command(resume=...)`. Sirve cuando la respuesta es un botón de aprobar o rechazar. Acá el cliente responde en texto libre ("sí, pero mejor el sábado"), y alguien tiene que interpretar eso. Con dos mensajes comunes lo interpreta el modelo, y el código solo controla el orden.

**Costo.** La decisión de confirmar sigue siendo del modelo: si toma un "ok" ambiguo como un sí, el cambio se aplica. Lo acota la API de reservas, que vuelve a validar las reglas y el precio al confirmar.

En el código: `agente/herramientas.py` y los tests de `tests/agente/test_grafo.py` sobre propuestas y turnos.

## 2. Las reglas de negocio las aplica la API, no el modelo

**Problema.** Hay límites que no se pueden romper: extender como máximo 7 días, no adelantar si genera un reembolso, 3 cambios por día por reserva, el auto libre en los días nuevos.

**Qué se hizo.** La API de reservas valida todo al proponer y otra vez al confirmar, en una sola transacción. El prompt explica las reglas para que el modelo las cuente bien, pero no es lo que las hace cumplir.

**Alternativas.** Validar en el prompt, o en las herramientas del agente. Las dos dejan la regla del lado del modelo o del agente, que es justo la parte que se puede engañar.

**Costo.** Algunos rechazos llegan después de una llamada a la API en vez de evitarse antes. Es una ronda más en el peor caso.

En el código: `reservas/` y `tests/reservas/test_confirmacion.py`.

## 3. Lo que no admite errores se resuelve en código

**Problema.** Ante un choque con heridos, una respuesta improvisada puede tener consecuencias. Y un número de tarjeta o de documento no debería llegar al modelo ni quedar guardado.

**Qué se hizo.** Si el modelo llama a `informar_siniestro`, el grafo responde un texto fijo con el 911 y no vuelve a pasar por el modelo. Las tarjetas y los documentos se reemplazan por una marca antes de guardar el mensaje o enviarlo.

**Alternativas.** Pedirle al modelo que responda con cierto texto y que no repita datos sensibles. Funciona casi siempre, y en estos dos casos casi siempre no alcanza.

**Costo.** El texto fijo no se adapta a la situación, y el enmascarado puede ocultar algo que no era una tarjeta. Para acotarlo, cuatro grupos de cuatro dígitos separados por comas o espacios largos se ocultan solo si cumplen el dígito verificador de las tarjetas reales, que una lista de precios o de años casi nunca cumple.

En el código: `agente/seguridad.py` y `agente/grafo.py`.

## 4. Las evals miden con código lo que se puede medir con código

**Problema.** Cambiar el prompt o el modelo puede romper algo que los tests con un modelo falso no ven.

**Qué se hizo.** `evals/` corre 22 conversaciones con el modelo real. La mayoría de los chequeos son por código: qué herramientas usó, con qué argumentos, cómo quedó la reserva, si quedó esperando confirmación, si los días de la semana son correctos. Un juez LLM revisa solo lo que el código no puede: el tono, si inventó datos y si hizo lo esperado.

**Alternativas.** Un juez LLM para todo, o revisar las respuestas a mano. El juez se equivoca y cuesta más; la revisión a mano no se repite cada vez que cambia el prompt.

**Costo.** El juez también falla. Con `claude-haiku-5-5` marcó como incorrecta una respuesta que su propia explicación daba por buena. Con `claude-sonnet-5-5` encontró dos errores reales del agente, pero también marcó como inventados datos que estaban en las instrucciones del agente, hasta que se le pasaron esas instrucciones. Por eso el modelo del juez se elige con `--modelo-juez` y, cuando un caso falla, el reporte muestra el motivo que dio el juez para poder revisarlo.

La primera corrida encontró un error real: ante un adelanto que generaba reembolso, el agente derivaba a un equipo que no existe. Se corrigió en el prompt.

En el código: `evals/` y el resultado en `evals/resultados/ultima.md`.
