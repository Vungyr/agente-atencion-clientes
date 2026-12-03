---
type: plan
title: Plan — Consultas y cambio de fecha de devolución
description: Plan técnico de la fase 1, con componentes, contratos, flujos, pruebas, secuencia y riesgos.
tags: [sdd, plan]
timestamp: 2026-12-03T00:40:00Z
topic: sdd
slug: consultas-y-cambio-de-devolucion
status: approved
---

# Plan — Consultas y cambio de fecha de devolución

> Spec: [../specs/consultas-y-cambio-de-devolucion.md](../specs/consultas-y-cambio-de-devolucion.md) · Constitución: [../constitution.md](../constitution.md) · Estado: aprobado
> Última actualización: 2026-12-02

## 0. Restricciones globales

- **Lenguaje y dependencias:** Python 3.12, uv, un solo `pyproject.toml` y un solo `uv.lock` en la raíz.
- **Componentes fijos:** FastAPI, LangGraph, `langgraph-checkpoint-redis`, Redis 8.
- **Modelo:** `LLM_PROVIDER` vale `openai` o `anthropic`; solo el módulo `agente/modelo.py` conoce al proveedor.
- **Credenciales:** solo en `.env`. Nunca en registros, respuestas de error ni en el repositorio.
- **Identidad:** el `cliente_id` sale de la sesión del chat. Ninguna herramienta lo recibe como argumento del modelo. Toda llamada a la API de reservas lleva el cliente en el encabezado `X-Cliente-Id`.
- **Límites:** extensión máxima de 7 días; adelanto solo si lo pagado no supera el nuevo total; máximo 3 cambios aplicados por reserva por día; 20 mensajes por minuto por cliente; como máximo 20 mensajes del historial por llamada al modelo; la reserva conserva al menos 1 día de alquiler.
- **Mensaje de siniestro:** texto fijo, con el número de emergencias 911 cuando hay heridos.
- **Idioma:** el agente responde en castellano neutro.
- **Errores de la API de reservas:** `{"error": {"codigo": "...", "mensaje": "..."}}` con el código HTTP correspondiente.
- **Precios:** los calcula únicamente la API de reservas. El agente nunca hace cuentas de dinero.
- **Nombres:** español sin tildes, `snake_case`.
- **Calidad:** `ruff format`, `ruff check` y `mypy` sin errores; cobertura de líneas de al menos 80 % en `agente/` y `reservas/`; las pruebas no usan credenciales ni red.
- **Commits:** gitmoji con Conventional Commits, autoría humana, sin `Co-Authored-By`.
- **Arranque:** `docker compose up` con un `.env` completo levanta todo, sin pasos manuales.

## 1. Contexto y restricciones

- Los criterios 7 a 11 y 17 a 20 (cambios de devolución) definen la pieza más delicada: la propuesta y la confirmación.
- Los criterios 12 y 24 (aislamiento entre clientes e intentos de saltar reglas) exigen que la seguridad no dependa del modelo.
- Los criterios 13 y 14 (sistema caído y límite de mensajes) piden comportamiento determinista, fuera del modelo.
- Constitución: principios 2, 3, 5, 15 a 20 y 22.
- Fuera de alcance que el diseño no debe tocar: memoria entre conversaciones, derivación, panel, pagos, crear o cancelar reservas.

## 2. Arquitectura

```text
[ navegador: chat web ] --HTTP--> [ agente ] --HTTP + X-Cliente-Id--> [ API de reservas ] --> [ SQLite ]
                                     |
                                     +--> [ Redis 8 ]   (estado de la conversación y límite de mensajes)
                                     |
                                     +--> [ proveedor del modelo ]   (externo: OpenAI o Anthropic)
```

- **Chat web** (interno) — página estática servida por el agente, con selector de cliente y conversación.
- **Agente** (interno) — recibe el mensaje, aplica controles deterministas, ejecuta el grafo y devuelve la respuesta.
- **API de reservas** (interno) — fuente de verdad de reservas, precios y reglas de negocio de los cambios.
- **Redis** (interno) — guarda el estado de cada conversación y cuenta los mensajes por minuto.
- **Proveedor del modelo** (externo) — interpreta el lenguaje y decide qué herramienta usar.

**Decisión principal: las reglas de negocio viven en la API de reservas, no en el prompt.** Los límites de 7 días, el adelanto sin reembolso, los 3 cambios diarios, la disponibilidad y las reservas terminadas los valida la API en cada operación. El prompt explica las reglas para que el agente las comunique bien, pero aunque el modelo se equivoque o alguien intente engañarlo, la API rechaza la operación. Esto cumple los criterios 12, 17, 18, 20 y 24 sin depender del modelo. La alternativa, validar en el agente, deja la seguridad en manos del texto del prompt.

**Segunda decisión: el cambio se hace en dos pasos con un control entre turnos.** Primero la herramienta `proponer_cambio_devolucion` crea una propuesta en la API, sin aplicar nada. Después `confirmar_cambio` la aplica. El grafo solo permite confirmar una propuesta creada en un turno anterior del cliente, así el modelo no puede proponer y confirmar en la misma respuesta sin que el cliente haya dicho que sí.

## 3. Interfaces y contratos

**API de reservas** (todas las operaciones exigen `X-Cliente-Id`; una reserva de otro cliente responde como inexistente)

```text
reservas.listar(cliente) -> [ResumenReserva]
reservas.ver(cliente, codigo) -> Reserva | NoEncontrada
reservas.disponibilidad(desde, hasta, categoria) -> [AutoDisponible] | FechasInvalidas
reservas.cotizar(desde, hasta, categoria) -> Cotizacion | FechasInvalidas | SinDisponibilidad
reservas.proponer_cambio(cliente, codigo, nueva_devolucion) -> Propuesta
    | NoEncontrada | ReservaTerminada | SinDisponibilidad | SuperaExtension
    | GeneraReembolso | MinimoUnDia | LimiteDiarioAlcanzado
  - no modifica la reserva
  - la propuesta guarda el precio calculado y vence a los 15 minutos
reservas.confirmar_cambio(cliente, propuesta_id) -> ReservaActualizada
    | PropuestaInexistente | PropuestaVencida | PrecioCambiado(nueva_propuesta) | (los mismos errores de reglas)
  - vuelve a validar todas las reglas y a calcular el precio al confirmar
  - si el precio difiere del propuesto, no aplica y devuelve una propuesta nueva
  - aplicar es atómico: fecha, total, saldo y contador diario cambian juntos o nada cambia
  - confirmar dos veces la misma propuesta no aplica el cambio dos veces
```

**Agente**

```text
POST /api/chat {cliente_id, conversacion_id, mensaje} -> {respuesta}
    | 429 LimiteDeMensajes | 422 ClienteInvalido
  - cliente_id debe ser uno de los cuatro clientes de prueba
  - conversacion_id lo genera el chat al elegir cliente; cambiar de cliente genera uno nuevo
GET /api/clientes -> [ClientePrueba {cliente_id, nombre, situacion}]
GET /salud -> ok
```

**Herramientas que ve el modelo**

```text
buscar_reservas() -> [ResumenReserva]
ver_reserva(codigo) -> Reserva | mensaje de error legible
consultar_disponibilidad(desde, hasta, categoria) -> [AutoDisponible] | mensaje
cotizar(desde, hasta, categoria) -> Cotizacion | mensaje
ver_politica(tema: seguro | combustible | cancelacion | mascotas | conductores | deposito) -> texto
proponer_cambio_devolucion(codigo, nueva_fecha) -> Propuesta | mensaje con el motivo del rechazo
confirmar_cambio() -> ReservaActualizada | mensaje
  - usa la propuesta pendiente del estado; rechaza si se creó en el mismo turno
informar_siniestro(hay_heridos: bool) -> mensaje fijo que se envía tal cual al cliente
```

Ninguna herramienta propaga excepciones al modelo: todo error se convierte en un mensaje legible.

**Configuración**

```text
cargar_configuracion(entorno) -> Configuracion | ErrorDeConfiguracion(variable_faltante)
  - falta LLM_PROVIDER o la credencial del proveedor: el proceso termina con código distinto de cero y un mensaje que nombra la variable
  - falta LANGSMITH_API_KEY: avisa que las trazas quedan desactivadas y continúa
```

## 4. Modelo de datos y flujo

**Entidades**

- **Cliente** — id, nombre. Cuatro filas de prueba.
- **Auto** — id, categoría, modelo, patente ficticia.
- **Tarifa** — categoría, precio diario, seguro diario, porcentaje de impuestos.
- **Reserva** — código, cliente, auto, fecha y sucursal de retiro, fecha y sucursal de devolución, total, pagado, saldo, estado (próxima, en curso, terminada).
- **Propuesta** — id, reserva, nueva fecha, nuevo total, nuevo saldo, creada, vence.
- **Cambio aplicado** — reserva, fecha y hora; sirve para contar los cambios del día.

Los datos de prueba se generan al iniciar la API con fechas relativas a la fecha actual:

| Cliente | Datos |
|---|---|
| Ana | Reserva en curso que termina en 3 días, con parte pagada y saldo pendiente |
| Bruno | Reserva que empieza en 5 días, con una seña menor que el total |
| Carla | Dos reservas terminadas |
| Diego | Sin reservas |

Además hay ocupación de otros autos para que existan fechas sin disponibilidad.

En el agente, el estado de la conversación guarda: `cliente_id`, mensajes, `propuesta_pendiente` (id y número de turno en que se creó) y número de turno.

**Flujo principal** (diálogo 2 de la spec: Ana extiende dos días)

1. El chat envía el mensaje con `cliente_id` y `conversacion_id`.
2. El agente cuenta el mensaje en Redis; si supera 20 en el minuto, responde 429.
3. Un paso previo enmascara números de tarjeta en el texto antes de guardarlo o enviarlo al modelo.
4. El grafo recorta el historial a los últimos 20 mensajes e invoca al modelo con la fecha actual en el prompt.
5. El modelo llama a `buscar_reservas` y luego a `proponer_cambio_devolucion`. La API valida las reglas, calcula el precio y crea la propuesta.
6. El agente guarda la propuesta pendiente con el turno actual y el modelo le presenta al cliente la diferencia y el nuevo saldo.
7. En el turno siguiente el cliente confirma; el modelo llama a `confirmar_cambio`. El control de turnos lo permite, la API revalida y aplica.

- **Consistencia:** la confirmación es una transacción en SQLite; la propuesta queda marcada como usada en la misma transacción.
- **Migraciones:** ninguna. La base se crea y se carga desde cero en cada arranque, porque son datos de prueba.

## 5. Estrategia de pruebas

Las pruebas automáticas usan un modelo simulado que devuelve llamadas a herramientas fijas. Prueban todo lo determinista. Lo que depende del criterio del modelo (idioma, redacción, negarse a un descuento) se comprueba con el modelo real en la verificación manual.

| Criterio | Nivel | Qué verifica | Qué se simula |
|---|---|---|---|
| 1 | integración | el arranque responde salud y lista los cuatro clientes | nada; se corre con `docker compose` en la verificación |
| 2 | unidad | falta de credencial termina el proceso y nombra la variable | entorno de prueba |
| 3, 4, 5 | integración | herramientas contra la API real devuelven los datos de prueba | el modelo |
| 6 | unidad | `ver_politica` devuelve el texto de cada tema | nada |
| 7, 8, 9 | integración | propuesta sin aplicar; confirmar aplica; sin confirmar no cambia | el modelo |
| 10 | contrato | adelantar un día baja el saldo en un día de tarifa | nada |
| 11, 12, 17, 18, 20 | contrato | la API rechaza cada caso y la reserva no cambia | nada |
| 12, 24 | integración | con un modelo simulado que pide datos de otro cliente, la respuesta no los contiene | el modelo |
| 13 | integración | con la API caída, el agente responde el aviso de sistema no disponible | la API |
| 14 | integración | el mensaje 21 del minuto recibe 429 | Redis simulado |
| 19 | contrato | si cambia la tarifa entre propuesta y confirmación, no aplica y devuelve una propuesta nueva | nada |
| 22 | unidad | `informar_siniestro` devuelve el mensaje fijo con 911 y se envía sin pasar por el modelo | el modelo |
| 23 | unidad | el número de tarjeta se enmascara antes del modelo y no aparece en la respuesta | el modelo |
| control de turnos | unidad | `confirmar_cambio` en el mismo turno de la propuesta se rechaza | el modelo |
| 15, 21 y diálogos 1 a 3 | verificación manual | idioma, negativa a descuentos y contenido de las respuestas | nada; modelo real |

- En las pruebas, la API de reservas corre dentro del mismo proceso con una base en memoria. Es real, no simulada, porque las reglas de negocio son lo que se prueba.
- El checkpointer en pruebas es el de memoria de LangGraph; el de Redis se verifica en la ejecución con `docker compose`.
- La fecha actual se puede fijar en las pruebas para que sean repetibles.

## 6. Secuencia y dependencias

1. Esqueleto del proyecto: dependencias, ruff, mypy, pytest con cobertura e integración continua — depende de: nada — serial.
2. API de reservas, parte de consulta: entidades, datos de prueba relativos a la fecha, listar, ver, disponibilidad y cotizar, con sus pruebas — depende de: 1 — en paralelo con 4.
3. API de reservas, parte de cambios: propuesta, confirmación y todas las reglas, con sus pruebas — depende de: 2 — serial.
4. Configuración del agente: validación del `.env` y fábrica del modelo — depende de: 1 — en paralelo con 2.
5. Herramientas del agente y políticas, contra la API real en proceso — depende de: 3 y 4.
6. Grafo del agente: enmascarado de tarjetas, recorte del historial, control de turnos y siniestro directo, con pruebas de modelo simulado — depende de: 5.
7. Endpoint del chat, límite de mensajes y chat web con selector — depende de: 6; la página estática puede hacerse en paralelo con 6.
8. Imagen de Docker, `docker-compose.yml` con chequeos de salud, `.env.example` y README de arranque — depende de: 7.
9. Verificación con el modelo real: los tres diálogos y los criterios 15 y 21, con las transcripciones guardadas — depende de: 8.

## 7. Riesgos y decisiones abiertas

**Riesgos**

| Riesgo | Disparador | Impacto | Mitigación |
|---|---|---|---|
| El modelo confirma un cambio sin que el cliente acepte | Propone y confirma en el mismo turno | Cambio no autorizado | Control de turnos en el grafo y revalidación en la API |
| El modelo inventa un precio o una disponibilidad | Responde sin llamar a la herramienta | Información falsa al cliente | Prompt con la regla explícita; verificación manual; evaluación en la fase 3 |
| El checkpointer de Redis necesita módulos que la imagen no trae | Arranque con Redis 8 | No arranca | Comprobarlo en el paso 1 con una prueba mínima |
| Cambios de interfaz entre versiones de LangChain y LangGraph | Actualizaciones de librerías | El código deja de compilar | Versiones fijadas en `uv.lock`; revisar la documentación vigente al implementar |
| Los criterios de comportamiento del modelo no se prueban automáticamente | Cualquier cambio de prompt o modelo | Regresiones invisibles | Verificación manual ahora y conjunto de evaluación en la fase 3 |
| Diferencias de zona horaria en las fechas | Contenedor en UTC | "Mañana" calculado mal | Zona horaria fija America/Argentina/Buenos_Aires en todos los servicios |
| `docker compose up` falla en Windows | Fin de línea o rutas | El arranque de un comando no se cumple | Probarlo en la PC del responsable en el paso 8 |

**Decisiones abiertas**

- Modelo por defecto de cada proveedor: se elige en el paso 4 con la lista de modelos vigente, priorizando uno chico y económico.
- Aislamiento del trabajo: el responsable trabaja directo en `main` cuando colabora desde el chat, decisión registrada en sus preferencias. No se usa worktree.
