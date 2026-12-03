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
- **Límites:** extensión máxima de 7 días sobre la fecha de devolución original, sumando todos los cambios; adelanto solo si lo pagado no supera el nuevo total; máximo 3 cambios aplicados por reserva por día; 20 mensajes por minuto por cliente; como máximo 20 mensajes del historial por llamada al modelo; la reserva conserva al menos 1 día de alquiler.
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
- Los criterios 13 y 24 (aislamiento entre clientes e intentos de saltar reglas) exigen que la seguridad no dependa del modelo.
- Los criterios 14 y 15 (sistema caído y límite de mensajes) piden comportamiento determinista, fuera del modelo.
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

**Decisión principal: las reglas de negocio viven en la API de reservas, no en el prompt.** Los límites de 7 días, el adelanto sin reembolso, los 3 cambios diarios, la disponibilidad y las reservas terminadas los valida la API en cada operación. El prompt explica las reglas para que el agente las comunique bien, pero aunque el modelo se equivoque o alguien intente engañarlo, la API rechaza la operación. Esto cumple los criterios 11, 12, 17, 18, 20 y 24 sin depender del modelo. La alternativa, validar en el agente, deja la seguridad en manos del texto del prompt.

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
  - el hilo del checkpointer es `cliente_id:conversacion_id`, así la conversación de un cliente nunca se carga con otro
  - si el estado guardado tiene un cliente_id distinto al de la solicitud, se descarta y la conversación empieza de cero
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
| Bruno | Reserva que empieza en 5 días, con una seña menor que el total, y otra que empieza en 30 días |
| Carla | Dos reservas terminadas |
| Diego | Sin reservas |

Además hay ocupación de otros autos para que existan fechas sin disponibilidad.

En el agente, el estado de la conversación guarda: `cliente_id`, mensajes, `propuesta_pendiente` (id y número de turno en que se creó) y número de turno.

**Flujo principal** (diálogo 2 de la spec: Ana extiende dos días)

1. El chat envía el mensaje con `cliente_id` y `conversacion_id`.
2. El agente cuenta el mensaje en Redis; si supera 20 en el minuto, responde 429.
3. Un paso previo enmascara números de tarjeta y de documento (7 u 8 dígitos) en el texto antes de guardarlo o enviarlo al modelo.
4. El grafo recorta el historial a los últimos 20 mensajes e invoca al modelo con la fecha actual en el prompt. En esta fase no hay resumen de los mensajes anteriores: llega con la memoria en la fase 2, y el principio 22 se cumple porque nunca se envían más de 20.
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
| 13, 24 | integración | con un modelo simulado que pide datos de otro cliente, la respuesta no los contiene | el modelo |
| 14 | integración | con la API caída, el agente responde el aviso de sistema no disponible | la API |
| 15 | integración | el mensaje 21 del minuto recibe 429 | Redis simulado |
| 19 | contrato | si cambia la tarifa entre propuesta y confirmación, no aplica y devuelve una propuesta nueva | nada |
| 22 | unidad | `informar_siniestro` devuelve el mensaje fijo con 911 y se envía sin pasar por el modelo | el modelo |
| 23 | unidad | el número de tarjeta y el de documento se enmascaran antes del modelo y no aparecen en la respuesta | el modelo |
| 13 | integración | la conversación de un cliente enviada con otro cliente no carga el historial ajeno | el modelo |
| principio 16 | unidad e integración | con una credencial de prueba, los errores de configuración, de la API y del modelo no la muestran en la respuesta ni en el registro | el modelo |
| control de turnos | unidad | `confirmar_cambio` en el mismo turno de la propuesta se rechaza | el modelo |
| 16, 21 y diálogos 1 a 3 | verificación manual | idioma, negativa a descuentos y contenido de las respuestas | nada; modelo real |
| casos borde de la spec | verificación manual | preguntar cuál reserva si hay varias (Bruno), fechas relativas, quejas formales, pedidos fuera de alcance y conversación nueva al cambiar de cliente | nada; modelo real |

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

## Tareas
<!-- generado por tasks el 2026-12-02; los ID son estables, no se renumeran -->

Cada par de tareas sigue el orden prueba primero, implementación después: la prueba se escribe, falla por el motivo correcto y la implementación la pone en verde. "CA" es el número de criterio de aceptación de la spec. El riesgo sale de `npx @ericrisco/rsc risk` sobre los archivos previstos.

| ID | [P] | Tarea | Comprobación de terminado | Depende de | Criterio | Riesgo |
| --- | --- | --- | --- | --- | --- | --- |
| T001 |  | Crear el esqueleto del proyecto: `pyproject.toml`, `uv.lock`, paquetes `agente/` y `reservas/`, ruff, mypy, pytest con cobertura y flujo de CI | `uv run ruff format --check . && uv run ruff check . && uv run mypy agente reservas && uv run pytest` termina con código 0 | — | CA1 | 2 |
| T002 | [P] | Comprobar que el checkpointer de Redis funciona con la imagen `redis:8` | con `docker run -d -p 6379:6379 redis:8`, `uv run pytest -m redis tests/test_redis.py` guarda y recupera un estado; sin la marca, `uv run pytest` lo omite | T001 | CA1 | 1 |
| T003 | [P] | Escribir la prueba de los datos de prueba relativos a la fecha, con las dos reservas de Bruno | `uv run pytest tests/reservas/test_datos.py` falla porque no existe el módulo | T001 | CA3 | 1 |
| T004 |  | Implementar entidades, base SQLite y carga de datos de prueba | `uv run pytest tests/reservas/test_datos.py` en verde | T003 | CA3 | 1 |
| T005 |  | Escribir las pruebas de contrato de consulta: listar, ver, disponibilidad, cotizar y forma de error | `uv run pytest tests/reservas/test_consultas.py` falla porque no existen las rutas | T004 | CA3, CA4, CA5, CA13 | 1 |
| T006 |  | Implementar las rutas de consulta, el cálculo de precios y los errores | `uv run pytest tests/reservas/test_consultas.py` en verde; una reserva de otro cliente responde 404 | T005 | CA3, CA4, CA5, CA13 | 1 |
| T007 |  | Escribir las pruebas de contrato de propuestas con cada regla de negocio | `uv run pytest tests/reservas/test_propuestas.py` falla porque no existe la ruta | T006 | CA7, CA11, CA12, CA17, CA18, CA20 | 1 |
| T008 |  | Implementar la creación de propuestas con todas las validaciones | `uv run pytest tests/reservas/test_propuestas.py` en verde; la reserva no cambia en ningún caso | T007 | CA7, CA11, CA12, CA17, CA18, CA20 | 1 |
| T009 |  | Escribir las pruebas de contrato de confirmación: aplicación atómica, precio cambiado, propuesta vencida y doble confirmación | `uv run pytest tests/reservas/test_confirmacion.py` falla porque no existe la ruta | T008 | CA8, CA10, CA19 | 1 |
| T010 |  | Implementar la confirmación con revalidación y transacción | `uv run pytest tests/reservas/test_confirmacion.py` en verde; en el caso de Bruno el saldo baja exactamente una tarifa diaria | T009 | CA8, CA10, CA19 | 1 |
| T011 | [P] | Escribir las pruebas de configuración del agente | `uv run pytest tests/agente/test_configuracion.py` falla porque no existe el módulo | T001 | CA2 | 1 |
| T012 | [P] | Implementar la validación del `.env` y la fábrica del modelo | `uv run pytest tests/agente/test_configuracion.py` en verde; sin credencial el mensaje nombra la variable y nunca muestra el valor de otra | T011 | CA2 | 1 |
| T013 |  | Escribir las pruebas de herramientas contra la API real en el mismo proceso | `uv run pytest tests/agente/test_herramientas.py` falla porque no existe el módulo | T010, T012 | CA3, CA4, CA5, CA6, CA13, CA14 | 1 |
| T014 |  | Implementar herramientas, cliente HTTP de reservas y textos de políticas | `uv run pytest tests/agente/test_herramientas.py` en verde; ninguna herramienta acepta `cliente_id` como argumento | T013 | CA3, CA4, CA5, CA6, CA13, CA14 | 1 |
| T015 | [P] | Escribir las pruebas de enmascarado de tarjetas y documentos, y del mensaje de siniestro | `uv run pytest tests/agente/test_seguridad.py` falla porque no existe el módulo | T001 | CA22, CA23 | 1 |
| T016 | [P] | Implementar el enmascarado y el mensaje fijo de siniestro | `uv run pytest tests/agente/test_seguridad.py` en verde | T015 | CA22, CA23 | 1 |
| T017 |  | Escribir las pruebas del grafo con un modelo simulado | `uv run pytest tests/agente/test_grafo.py` falla porque no existe el grafo | T014, T016 | CA7, CA8, CA9, CA13, CA22, CA23, CA24 | 1 |
| T018 |  | Implementar el grafo, el control de turnos, el recorte del historial y el prompt del sistema | `uv run pytest tests/agente/test_grafo.py` en verde; confirmar en el mismo turno de la propuesta se rechaza | T017 | CA7, CA8, CA9, CA13, CA22, CA23, CA24 | 1 |
| T019 |  | Escribir las pruebas de los endpoints, del límite de mensajes, del hilo por cliente y de errores sin credenciales | `uv run pytest tests/agente/test_app.py` falla porque no existen las rutas | T018 | CA1, CA13, CA15 | 1 |
| T020 |  | Implementar los endpoints, el límite por cliente, el hilo por cliente y el servido del chat | `uv run pytest tests/agente/test_app.py` en verde; el mensaje 21 del minuto recibe 429; la conversación de Ana enviada como Diego no muestra nada de Ana; ningún error ni registro contiene la credencial de prueba | T019 | CA1, CA13, CA15 | 1 |
| T021 | [P] | Construir el chat web con selector de cliente | se abre en Brave en 375 px y 1280 px sin desborde; cambiar de cliente empieza otra conversación; el aviso de límite se ve; navegable con teclado y foco visible; contraste WCAG AA comprobado | T001 | CA1, CA15 | 1 |
| T022 |  | Escribir `Dockerfile`, `docker-compose.yml` con chequeos de salud y zona horaria, y `.env.example` | con `.env` completo, `docker compose up -d` deja `/salud` en ok y `/api/clientes` devuelve 4 clientes; sin la credencial, el agente termina con un mensaje que nombra la variable | T020, T021, T002 | CA1, CA2 | 2 |
| T023 |  | Escribir la sección de arranque del README | siguiendo solo el README en una copia limpia del repositorio, el chat queda disponible | T022 | CA1 | 0 |
| T024 |  | Verificar con el modelo real los tres diálogos, los criterios de comportamiento y los casos borde de la spec | transcripciones guardadas en `02-DOCS/wiki/sdd/verificacion/consultas-y-cambio-de-devolucion.md`; cada criterio y cada caso borde marcado como cumple o no cumple | T023 | CA3, CA4, CA5, CA6, CA16, CA21 | 0 |
| T026 |  | Actualizar `02-DOCS/diseno.md` con las herramientas, rutas, reglas y la estructura de carpetas de la fase 1 | el diseño nombra las ocho herramientas, las rutas de propuesta y confirmación, el hilo por cliente y no contradice el plan | T022 | todos | 0 |
| T025 |  | Pasar todas las comprobaciones | todas las demás filas cumplidas, incluida T026; `uv run ruff format --check . && uv run ruff check . && uv run mypy agente reservas && uv run pytest --cov=agente --cov=reservas --cov-fail-under=80` termina con código 0 | todas | todos | — |

`REVIEW.md` marca `agente/herramientas.py`, `docker-compose.yml` y `.env.example` como rutas que siempre revisa una persona, así que T014 y T022 esperan la revisión del responsable aunque el riesgo calculado sea menor.

**T006 — Interfaces**
- Consume: `X-Cliente-Id: <cliente_id>` en todas las solicitudes; sin el encabezado responde 401 `no_autenticado`.
- Produce:
  - `GET /reservas` → `200 [{codigo, auto, categoria, retiro, devolucion, estado}]`
  - `GET /reservas/{codigo}` → `200 {codigo, auto, categoria, retiro, sucursal_retiro, devolucion, sucursal_devolucion, total, pagado, saldo, estado}` | `404 reserva_no_encontrada`
  - `GET /disponibilidad?desde&hasta&categoria` → `200 [{auto_id, modelo, categoria}]` | `422 fechas_invalidas`
  - `GET /cotizacion?desde&hasta&categoria` → `200 {dias, precio_diario, subtotal, seguro, impuestos, total}` | `422 fechas_invalidas` | `409 sin_disponibilidad`
  - fechas en ISO `AAAA-MM-DD`; importes en pesos enteros; `estado` ∈ `proxima | en_curso | terminada`
  - errores con la forma `{"error": {"codigo": str, "mensaje": str}}`

**T008 — Interfaces**
- Produce: `POST /reservas/{codigo}/propuestas {nueva_devolucion}` → `201 {id, codigo, devolucion_actual, nueva_devolucion, total_actual, nuevo_total, diferencia, nuevo_saldo, vence}`
- Errores: `404 reserva_no_encontrada`, `409 reserva_terminada`, `409 sin_disponibilidad`, `422 supera_extension`, `422 genera_reembolso`, `422 minimo_un_dia`, `409 limite_diario_alcanzado`, `422 fechas_invalidas`
- `vence` = creación + 15 minutos; la reserva no se modifica.

**T010 — Interfaces**
- Consume: la propuesta de T008.
- Produce: `POST /propuestas/{id}/confirmacion` → `200 {reserva}` con la forma de `GET /reservas/{codigo}`
- Errores: `404 propuesta_inexistente`, `410 propuesta_vencida`, `409 precio_cambiado {error, propuesta}` con una propuesta nueva, y los mismos errores de reglas de T008.
- Confirmar una propuesta ya usada devuelve `409 propuesta_usada` y no aplica nada.

**T014 — Interfaces**
- Consume: las rutas de T006, T008 y T010; `Configuracion.url_reservas` de T012.
- Produce: herramientas de LangChain con estas firmas visibles para el modelo:
  - `buscar_reservas() -> str`
  - `ver_reserva(codigo: str) -> str`
  - `consultar_disponibilidad(desde: str, hasta: str, categoria: str) -> str`
  - `cotizar(desde: str, hasta: str, categoria: str) -> str`
  - `ver_politica(tema: Literal["seguro", "combustible", "cancelacion", "mascotas", "conductores", "deposito"]) -> str`
  - `proponer_cambio_devolucion(codigo: str, nueva_fecha: str) -> str`
  - `confirmar_cambio() -> str`
  - `informar_siniestro(hay_heridos: bool) -> str`
- El `cliente_id` y la propuesta pendiente se leen del estado del grafo con `InjectedState`; nunca son argumentos del modelo.
- Errores de red o de la API: se devuelve el mensaje legible, nunca una excepción.

**T018 — Interfaces**
- Consume: herramientas de T014; `enmascarar_datos(texto: str) -> str` y `MENSAJE_SINIESTRO_CON_HERIDOS`, `MENSAJE_SINIESTRO_SIN_HERIDOS` de T016.
- Produce:
  - `EstadoConversacion(TypedDict)`: `cliente_id: str`, `messages: list`, `propuesta_pendiente: {id: str, turno: int} | None`, `turno: int`
  - `enmascarar_datos(texto: str) -> str` (T016) reemplaza números de tarjeta y de documento antes de guardar el mensaje
  - `construir_grafo(modelo, checkpointer) -> CompiledGraph`
  - `confirmar_cambio` se rechaza si `propuesta_pendiente.turno == turno`.
  - la salida de `informar_siniestro` se envía al cliente sin pasar otra vez por el modelo.

**T020 — Interfaces**
- Consume: `construir_grafo` de T018.
- Produce:
  - `POST /api/chat {cliente_id, conversacion_id, mensaje}` → `200 {respuesta}` | `429 limite_de_mensajes` | `422 cliente_invalido`
  - `GET /api/clientes` → `200 [{cliente_id, nombre, situacion}]`
  - `GET /salud` → `200 {"estado": "ok"}`
  - el grafo se invoca con `thread_id = f"{cliente_id}:{conversacion_id}"`; si el estado recuperado trae otro `cliente_id`, se descarta

## Previsión de revisión

| Dimensión | Previsión | Por qué |
| --- | --- | --- |
| Líneas cambiadas | entre 2.500 y 3.500 | 26 tareas; la mitad son pruebas |
| Archivos y áreas | unos 35, en cuatro áreas | API de reservas, agente, chat web, entrega con Docker |
| Riesgo | máximo nivel 2; dos tareas de nivel 2 (T001 por el CI y T022 por los secretos) | las de nivel 2 esperan la aprobación del responsable |
| Entrega sugerida | un commit por bloque, directo en `main`: reservas (T003 a T010), agente (T011 a T020), chat y entrega (T021 a T023), verificación y diseño (T024, T026 y T025) | supera las 400 líneas del presupuesto de revisión, así que se divide; el responsable trabaja directo en `main` |
