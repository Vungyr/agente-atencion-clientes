---
type: decisions
title: agente-atencion-clientes — Decisiones
description: Registro de decisiones significativas del proyecto, en orden cronológico.
tags: [sdd, decisions]
topic: sdd
---

# Decisiones

| Fecha | Decisión | Opciones consideradas | Motivo |
|---|---|---|---|
| 2026-12-02 | Sin canal de WhatsApp; el agente se prueba con un chat web | WhatsApp por Meta, WhatsApp por Twilio, chat web | WhatsApp exige cuentas de terceros y una URL pública para cada persona que prueba el proyecto. El valor está en el agente, que es independiente del canal |
| 2026-12-02 | Credenciales solo por `.env` | `.env`, carga desde el chat web, ambas | Un único mecanismo, más simple y habitual |
| 2026-12-02 | Panel del operador propio | Panel propio, Chatwoot | Chatwoot requiere su propia base y configuración, y deja de alcanzar con un solo comando |
| 2026-12-02 | Memoria de corto plazo y de largo plazo semántica, episódica y procedimental, implementada sobre LangGraph | Implementación propia, LangMem | Pocas piezas, y cada decisión se puede explicar |
| 2026-12-02 | Reglas procedimentales solo desde el panel | Escritas por el agente, propuestas por el agente y aprobadas por el operador, solo el operador | Evita que un cliente modifique el comportamiento del agente |
| 2026-12-02 | Proveedor del modelo configurable entre OpenAI y Anthropic | Un solo proveedor, ambos | Cada persona usa la credencial que tenga |
| 2026-12-02 | Constitución v1.0.0 ratificada | — | Inicio del proyecto |
| 2026-12-02 | La fase 1 incluye cambiar la fecha de devolución con confirmación del cliente | Solo consultas, sumar una acción simple, acciones completas | Un agente que solo consulta es fácil de objetar como demostración; una acción con confirmación muestra el patrón sin agrandar demasiado el alcance |
| 2026-12-02 | Cuatro clientes de prueba con situaciones distintas, fechas relativas a hoy, respuestas solo en castellano y pedidos fuera de alcance explicados sin derivar | Las alternativas presentadas en la especificación | Recomendaciones aceptadas por el responsable |
| 2026-12-02 | Límites del agente en casos sensibles: extiende hasta 7 días y adelanta sin generar reembolsos, con confirmación; máximo 3 cambios por reserva por día; nunca descuentos, siniestros, quejas legales, cambios de titular ni datos de tarjeta | Que el agente resuelva todo, que no aplique ningún cambio, límites por caso | El agente no decide nada que mueva dinero a favor del cliente, tenga consecuencias legales o requiera criterio humano |
| 2026-12-02 | Las reglas de negocio de los cambios se validan en la API de reservas, no en el prompt | Validar en el agente, validar en la API | La seguridad no puede depender del modelo; la API rechaza aunque el modelo se equivoque o lo engañen |
| 2026-12-02 | El cambio se hace en dos pasos, propuesta y confirmación, y el grafo solo permite confirmar una propuesta de un turno anterior | Un solo paso, dos pasos sin control, dos pasos con control de turnos | Impide que el modelo confirme sin que el cliente lo haya aceptado |
| 2026-12-02 | El mensaje de siniestro y el enmascarado de tarjetas son deterministas, fuera del modelo | Delegarlo en el prompt, resolverlo en código | Son casos donde una respuesta incorrecta del modelo tiene consecuencias |
| 2026-12-02 | El trabajo se hace directo en main, sin worktree | Worktree por funcionalidad, directo en main | Preferencia del responsable cuando trabaja desde el chat |
| 2026-12-02 | La conversación se guarda con el hilo cliente_id:conversacion_id y se descarta un estado de otro cliente | Hilo por conversación, hilo por cliente y conversación | Evita que el historial de un cliente se cargue con otro |
| 2026-12-02 | En la fase 1 el historial se recorta a 20 mensajes sin resumen; el resumen llega con la memoria en la fase 2 | Resumen ahora, resumen en la fase 2 | El principio 22 fija un máximo; el resumen es parte de la memoria |
| 2026-12-02 | Se enmascaran números de tarjeta y de documento antes del modelo | Solo tarjetas, tarjetas y documentos, solo en el prompt | La spec pide no repetir ninguno de los dos |
| 2026-12-02 | La propuesta de cambio vence a los 15 minutos | Sin vencimiento, 15 minutos | Evita confirmar un precio viejo |
| 2026-12-02 | Los criterios 16 y 21 se verifican con el modelo real y desde la fase 3 con evaluaciones | Prueba con modelo simulado, verificación manual | Un modelo simulado no demuestra el criterio del modelo real |
| 2026-12-02 | El tope de 7 días de extensión se mide contra la fecha de devolución original y suma todos los cambios | Por cambio, acumulado | Con 3 cambios por día, el tope por cambio permitía extender 21 días sin intervención de una persona |
| 2026-12-02 | Confirmar una propuesta hecha sobre una fecha que ya cambió responde propuesta_desactualizada | Recalcular sobre la fecha nueva, rechazar | Evita aplicar un cambio calculado sobre datos viejos |
| 2026-12-03 | Ingreso de prueba con cookie de sesión firmada en lugar del selector de cliente | Selector de cliente, ingreso de prueba con sesión, verificación dentro del chat, login real | El cliente sale de la sesión del servidor y nunca del navegador; se ve como una aplicación real y sigue arrancando con un solo comando |
| 2026-12-03 | Consola de demostración con el registro de pasos del agente, diseñada con Hallmark (tema Cobalt en modo oscuro) | Chat solo, chat con pasos plegables, consola de tres columnas | Quien revisa el repositorio ve qué herramientas usó el agente y qué respondió el sistema |
| 2026-12-03 | La fábrica del modelo no envía `temperature` | Enviar 0, no enviarlo | claude-haiku-5-5 rechaza el parámetro |
| 2026-12-03 | La app del agente solo acepta pedidos con Host `localhost` o `127.0.0.1` | Sin validación, revisar el encabezado Origin, lista de hosts permitidos | Con DNS rebinding una página ajena podía entrar con la clave pública de la demo y gastar las credenciales del modelo |
| 2026-12-03 | El grafo deja pasar una sola llamada a proponer o confirmar por paso | Desactivar las llamadas en paralelo en el modelo, reducer en el estado, guarda en el grafo | No depende del proveedor y las consultas siguen en paralelo, así un turno usa menos rondas |
| 2026-12-03 | Una propuesta solo se confirma en el mensaje que sigue a la propuesta | Mientras no venza, solo en el mensaje siguiente | La spec indica que si el cliente rechaza o responde otra cosa, el cambio no se aplica |
| 2026-12-03 | Una propuesta vencida se vuelve a proponer con el precio vigente; la propuesta pendiente guarda la reserva y la fecha pedidas | Informar solo el error, volver a proponer | Lo pide la tabla de límites de la spec |
| 2026-12-03 | Cuatro grupos de 4 dígitos separados por comas o separadores largos se ocultan como tarjeta solo si cumplen el dígito verificador (Luhn) | Ocultar cualquier grupo así, exigir el dígito verificador | Una tarjeta real siempre lo cumple; una lista de precios, años o kilómetros casi nunca |
| 2026-12-03 | El registro del agente muestra las llamadas al modelo, los tokens y el tiempo de cada mensaje y de toda la conversación | Solo en las evals, en la consola, ambas | Quien prueba la demo ve cuánto consume cada respuesta sin correr las evals |
| 2026-12-05 | El juez de las evals puede usar otro modelo (`--modelo-juez`) y recibe las instrucciones del agente y la descripción de sus herramientas | Mismo modelo que el agente, juez más fuerte; rúbrica sola, rúbrica con instrucciones | Haiku como juez se contradijo en un caso; Sonnet encontró dos errores reales pero marcaba como inventados datos que estaban en las instrucciones |
