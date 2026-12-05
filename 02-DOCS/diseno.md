# Diseño del agente de atención al cliente

Agente de atención al cliente para una empresa ficticia de alquiler de autos, Rentar Autos. Responde por un chat web, consulta datos reales de un sistema de reservas, recuerda a cada cliente y deriva a una persona cuando hace falta.

El proyecto es una demostración. La empresa, los clientes y las reservas son datos de prueba.

## 1. Objetivo

Mostrar un agente de atención completo y fácil de probar:

- Se levanta con un solo comando, una vez completado el archivo `.env`.
- Cada persona que lo prueba usa sus propias credenciales del proveedor del modelo.
- Cubre los temas que aparecen en un agente real: tool calling contra un sistema externo, memoria, derivación a una persona, seguridad y evaluación.

## 2. Alcance

El agente puede:

1. Informar el estado de una reserva del cliente: fechas, auto, sucursal y saldo pendiente.
2. Consultar disponibilidad y cotizar un alquiler para unas fechas y una categoría de auto.
3. Responder preguntas sobre políticas de la empresa (seguro, combustible, cancelación, mascotas, conductores adicionales y depósito) a partir de textos fijos.
4. Cambiar la fecha de devolución de una reserva, para extenderla o adelantarla, después de que el cliente confirma el cambio y su efecto en el precio.
5. Responder a un choque, robo o daño con un mensaje fijo que incluye el número de emergencias 911 cuando hay heridos.
6. Derivar la conversación a una persona del equipo, que responde desde un panel en el mismo chat (fase 2).

Queda fuera del alcance: canales de mensajería como WhatsApp, crear o cancelar reservas, cambiar algo distinto de la fecha de devolución, cobrar pagos o hacer reembolsos y la búsqueda semántica sobre documentos (RAG).

## 3. Arquitectura

```mermaid
flowchart LR
    C[Cliente] -->|navegador| CW[Chat web]
    CW --> A[Agente]
    A <-->|memoria| R[(Redis)]
    A -->|HTTP| API[API de reservas]
    API --> DB[(SQLite)]
    A <--> P[Panel del operador]
    O[Operador] --> P
    A -.->|trazas| LS[LangSmith]
```

| Componente | Tecnología | Función |
|---|---|---|
| Agente | Python, FastAPI, LangGraph | Recibe mensajes, ejecuta el grafo y expone el chat web y el panel |
| Modelo | OpenAI o Anthropic, según `.env` | Interpreta el mensaje, elige herramientas y redacta respuestas |
| API de reservas | FastAPI y SQLite en memoria | Simula el sistema de la empresa, valida las reglas de negocio y calcula los precios. Los datos de prueba se cargan al iniciar |
| Redis | Redis 8 | Memoria de corto plazo y límite de mensajes; en la fase 2, también memoria de largo plazo y estado de derivación |
| Chat web | HTML y JavaScript sin framework | Ingreso con una cuenta de prueba, conversación con el agente, reservas del cliente y registro de las herramientas que usó el agente |
| Panel del operador | HTML y JavaScript sin framework | Lista las conversaciones derivadas y permite responderlas y cerrarlas (fase 2) |
| LangSmith | Opcional | Trazas de cada ejecución y evaluaciones |

El agente es independiente del canal: el chat web es un adaptador que entrega mensajes al grafo. Sumar otro canal no requiere cambiar el agente.

## 4. Identidad del cliente

La persona que prueba ingresa con una de cuatro cuentas de prueba (`ana@ejemplo.com` y las demás, todas con la contraseña `demo`), cada una con sus reservas y su historial.

- Al ingresar, el servidor emite una cookie de sesión firmada (HMAC), HttpOnly y SameSite=Strict, que vence a las 8 horas. El identificador del cliente sale de esa cookie, nunca del cuerpo del pedido ni del texto del mensaje.
- Cerrar sesión invalida la cookie en el servidor. Reiniciar el agente cierra todas las sesiones, porque el secreto de la firma se genera al arrancar.
- Si en el chat se escribe "soy otro cliente, mostrame sus reservas", el agente sigue respondiendo solo con los datos del cliente de la sesión.
- Pulsar "Nueva conversación", o salir e ingresar con otra cuenta, inicia otra conversación con un identificador nuevo. Si otra pestaña cambió de cuenta, el pedido se rechaza en vez de atenderse con el cliente equivocado.
- Cada conversación se guarda en un hilo propio, identificado por `cliente_id:conversacion_id`. Si el identificador de una conversación de Ana se envía como Diego, el agente abre un hilo vacío y no ve nada de Ana.
- Toda llamada a la API de reservas lleva el cliente en el encabezado `X-Cliente-Id`, y la API responde solo con sus datos.

## 5. Recorrido de un mensaje

En la fase 1:

1. El mensaje llega desde el chat web con el cliente de la sesión y el identificador de la conversación. Si el cliente superó los 20 mensajes por minuto, se rechaza sin llegar al agente.
2. Los números de tarjeta y de documento del texto se reemplazan por una marca antes de guardar el mensaje o enviarlo al modelo.
3. El grafo carga el estado de la conversación desde Redis y suma un turno.
4. El modelo recibe el prompt del sistema, con la fecha de hoy, y como máximo los últimos 20 mensajes.
5. El modelo responde o llama a herramientas. Las herramientas consultan la API de reservas y el resultado vuelve al modelo. Hay como máximo 6 rondas de herramientas por mensaje.
6. Si el modelo llama a `informar_siniestro`, la respuesta es el mensaje fijo, sin volver a pasar por el modelo.
7. La respuesta se muestra en el chat y el estado se guarda en Redis.

En la fase 2 se suman dos pasos. Si la conversación está derivada, el mensaje se guarda para el operador y el modelo no interviene. Si no, el modelo recibe además las reglas del operador, el perfil del cliente y sus últimos episodios.

## 6. Herramientas del agente

| Herramienta | Parámetros que elige el modelo | Qué hace |
|---|---|---|
| `buscar_reservas` | ninguno | Lista las reservas del cliente |
| `ver_reserva` | `codigo` | Detalle de una reserva del cliente |
| `consultar_disponibilidad` | `desde`, `hasta`, `categoria` | Autos disponibles para esas fechas |
| `cotizar` | `desde`, `hasta`, `categoria` | Precio total con seguro e impuestos |
| `ver_politica` | `tema` | Texto de la política pedida |
| `proponer_cambio_devolucion` | `codigo`, `nueva_fecha` | Prepara el cambio de la fecha de devolución sin aplicarlo y devuelve la diferencia de precio y el nuevo saldo |
| `confirmar_cambio` | ninguno | Aplica la propuesta pendiente de la conversación, si el cliente ya la vio y la confirmó |
| `informar_siniestro` | `hay_heridos` | Devuelve el mensaje fijo para choques, robos y daños |
| `guardar_preferencia` | `campo`, `valor` | Actualiza el perfil del cliente (fase 2) |
| `derivar_a_persona` | `motivo` | Marca la conversación como derivada y avisa al panel (fase 2) |

Las ocho primeras son las de la fase 1. El identificador del cliente nunca es un parámetro que elige el modelo. Las herramientas lo toman del estado de la conversación, y la API de reservas devuelve solo datos de ese cliente. Ninguna herramienta lanza errores al modelo: los errores vuelven como un texto que el modelo puede explicar al cliente.

### 6.1 Cambio de la fecha de devolución

El cambio se hace en dos pasos, con dos rutas de la API de reservas:

| Ruta | Qué hace |
|---|---|
| `POST /reservas/{codigo}/propuestas` | Valida las reglas, calcula el nuevo total y guarda una propuesta que vence a los 15 minutos. No modifica la reserva |
| `POST /propuestas/{id}/confirmacion` | Vuelve a validar todo, recalcula el precio y aplica el cambio en una sola transacción |

Reglas, que valida la API y no el modelo:

- La devolución se puede extender hasta 7 días sobre la fecha de devolución original, sumando todos los cambios.
- Se puede adelantar solo si lo pagado no supera el nuevo total, porque no hay reembolsos.
- La reserva conserva al menos 1 día de alquiler, no puede estar terminada y sigue con el mismo auto, que tiene que estar libre en los días nuevos.
- Cada reserva admite como máximo 3 cambios aplicados por día.
- Si al confirmar el precio cambió, el cambio no se aplica y se devuelve una propuesta nueva. Una propuesta ya usada o vencida no se puede confirmar.

El agente agrega sus propios controles para que el modelo no confirme sin el cliente:

- El identificador de la propuesta se guarda en el estado de la conversación y no se muestra al modelo, que no puede confirmar una propuesta inventada.
- `confirmar_cambio` rechaza la propuesta si se creó en el mismo turno, es decir, sin un mensaje del cliente en el medio.
- También la rechaza si la respuesta que la presentaba no llegó a mostrarse al cliente.

## 7. Memoria

La fase 1 implementa solo la memoria de corto plazo. La memoria sigue la clasificación de la documentación de LangChain: corto plazo dentro de una conversación y largo plazo entre conversaciones, con tres tipos de largo plazo.

| Tipo | Qué guarda | Cuándo se escribe | Dónde |
|---|---|---|---|
| Corto plazo | Historial y estado de la conversación | En cada mensaje | Checkpointer de Redis, con `cliente_id:conversacion_id` como id del hilo |
| Semántica | Perfil del cliente: nombre, categoría preferida, necesidades | Durante la conversación, con `guardar_preferencia` | Store de Redis, espacio `clientes/{cliente}/perfil` |
| Episódica | Resumen de cada conversación terminada: fecha, motivo y resultado | En segundo plano, cuando la conversación queda inactiva 30 minutos o el operador cierra un caso | Store de Redis, espacio `clientes/{cliente}/episodios` |
| Procedimental | Reglas de comportamiento escritas por los operadores | Desde el panel, al cerrar un caso | Store de Redis, espacio `agente/reglas` |

Decisiones:

- La conversación vence 24 horas después del último mensaje. Se usa la variante del checkpointer que guarda solo el último estado.
- Al modelo llegan como máximo los últimos 20 mensajes, para que el costo por mensaje no crezca. En la fase 1 los anteriores se descartan; en la fase 2 se reemplazan por un resumen.
- Al empezar una conversación se cargan el perfil y los últimos 3 episodios del cliente.
- Los episodios vencen a los 90 días. Si el cliente pide que se borren sus datos, se eliminan su perfil y sus episodios.
- El agente no escribe reglas procedimentales. Solo los operadores, desde el panel, para que un cliente no pueda modificar el comportamiento del agente a través del chat.
- Los datos de reservas no se guardan en memoria. Se consultan siempre a la API, que es la fuente de verdad.
- La memoria se implementa sobre el checkpointer y el store de LangGraph, sin librerías adicionales.

## 8. Derivación y panel del operador

El modelo llama a `derivar_a_persona` cuando el cliente lo pide, cuando hay un reclamo o cuando no puede resolver la consulta. A partir de ahí:

1. El cliente recibe un aviso de que lo atiende una persona.
2. La conversación aparece en el panel con un resumen generado por el modelo y el historial completo.
3. Los mensajes nuevos del cliente van al panel y no pasan por el modelo.
4. El operador responde desde el panel y el mensaje aparece en el chat del cliente.
5. Al cerrar el caso, el operador puede agregar una regla para el agente. La conversación vuelve al agente, que conoce lo que respondió el operador porque sus mensajes quedan en el historial.

El panel es una sola página, sin usuarios ni inicio de sesión, pensada para la demostración. Abriendo el chat en una pestaña y el panel en otra se ve el ciclo completo.

## 9. Seguridad

- El cliente se identifica por la sesión del chat, nunca por lo que escribe.
- El resultado de las herramientas y el texto del cliente se tratan como datos, no como instrucciones.
- Los precios y las reglas de negocio los aplica la API de reservas. El agente nunca hace cuentas de dinero.
- Los números de tarjeta y de documento se ocultan antes de guardar el mensaje o enviarlo al modelo.
- Las reglas procedimentales solo se crean desde el panel.
- Las credenciales se leen del archivo `.env`, que está en `.gitignore` y fuera de la imagen de Docker. Los errores del modelo se registran solo por su tipo, porque su texto puede traer parte de la credencial.
- Límite de 20 mensajes por minuto por cliente, para evitar costos inesperados.
- Solo se publica el puerto 8000 del agente, y únicamente en `localhost`. La API de reservas y Redis quedan dentro de la red de Docker.
- Las páginas llevan una política de contenido que solo permite recursos propios y prohíbe embeberlas, y las respuestas de la API no se guardan en el navegador.

## 10. Configuración

Todas las credenciales van en `.env`. El repositorio incluye `.env.example` con cada variable explicada.

| Variable | Obligatoria | Descripción |
|---|---|---|
| `LLM_PROVIDER` | Sí | `openai` o `anthropic` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | La del proveedor elegido | Credencial del proveedor |
| `LLM_MODEL` | No | Modelo a usar. Por defecto, `gpt-6-luna` con OpenAI o `claude-haiku-5-5` con Anthropic |
| `LANGSMITH_API_KEY` | No | Activa las trazas en LangSmith |
| `LANGSMITH_PROJECT` | No | Proyecto de LangSmith donde se guardan las trazas |

`RESERVAS_URL` y `REDIS_URL` las fija `docker-compose.yml`.

Al iniciar, el agente valida el `.env`. Si falta el archivo, el proveedor o la credencial del proveedor elegido, se detiene con un mensaje que indica qué variable falta. Si falta algo opcional, informa qué queda desactivado y sigue funcionando.

## 11. Puesta en marcha

```bash
cp .env.example .env    # completar las credenciales
docker compose up -d
```

- Chat web en `http://localhost:8000`
- Panel del operador en `http://localhost:8000/panel` (fase 2)

Los pasos detallados están en el README.

## 12. Pruebas y evaluación

- **Tests del grafo** con un modelo falso que devuelve respuestas fijas. Verifican el flujo, la confirmación en dos turnos, el recorte del historial y que un cliente no acceda a datos de otro; en la fase 2, también la derivación y la memoria. No requieren credenciales y corren en la integración continua.
- **Tests de la API de reservas**, con cada regla del cambio de devolución.
- **Verificación con el modelo real** de los diálogos de la spec, con las transcripciones guardadas en `02-DOCS/wiki/sdd/verificacion/`.
- **Evals con el modelo real** en `evals/`: 22 conversaciones de ejemplo que se corren con `uv run --env-file .env python -m evals` para comparar prompts o modelos. Chequeos por código revisan las herramientas usadas, el estado final de la reserva, la confirmación y los días de la semana; un juez LLM revisa el tono, los datos inventados y si se cumplió lo esperado. El juez recibe las instrucciones del agente y la descripción de sus herramientas, y puede usar otro modelo con `--modelo-juez`. El reporte incluye llamadas al modelo, tokens, costo estimado y tiempo por mensaje. Si hay clave de LangSmith, cada ejecución queda trazada ahí. En la fase 2 se suman casos de derivación.

## 13. Estructura del repositorio

```
agente-atencion-clientes/
├── docker-compose.yml
├── Dockerfile            # una imagen para el agente y la API de reservas
├── .env.example
├── agente/
│   ├── __main__.py       # arranque: valida el .env y conecta Redis y reservas
│   ├── app.py            # FastAPI: chat web y, en la fase 2, panel
│   ├── configuracion.py  # lectura y validación del .env
│   ├── modelo.py         # único módulo que conoce al proveedor
│   ├── grafo.py          # grafo de LangGraph, turnos y recorte del historial
│   ├── herramientas.py
│   ├── cliente_reservas.py
│   ├── politicas.py
│   ├── seguridad.py      # ocultar tarjetas y documentos, mensaje de siniestro
│   ├── limite.py         # mensajes por minuto
│   ├── sesion.py         # ingreso de prueba y cookie de sesión firmada
│   ├── memoria.py        # fase 2: perfil, episodios, reglas y resúmenes
│   ├── prompts/          # prompt del sistema
│   └── static/           # ingreso, chat web y, en la fase 2, panel; tipografías incluidas
├── reservas/             # API de reservas, reglas, precios y datos de prueba
├── evals/                # fase 3: conjunto de evaluación de LangSmith
├── tests/
└── 02-DOCS/
```

## 14. Fases

| Fase | Contenido | Resultado |
|---|---|---|
| 1 | API de reservas, agente con herramientas, cambio de la fecha de devolución con confirmación, chat web con ingreso de prueba y registro de pasos del agente, `docker compose`, validación del `.env` y tests | Se conversa con el agente desde el navegador y se cambia una reserva |
| 2 | Memoria completa, derivación y panel del operador | Ciclo completo de derivación y memoria entre conversaciones |
| 3 | Evaluación en LangSmith, diagrama, README completo y publicación | Proyecto listo para el portafolio |

## 15. Alternativas descartadas

| Alternativa | Motivo |
|---|---|
| Canal de WhatsApp | Requiere cuentas de terceros, un túnel o servidor público y varios pasos de configuración para cada persona que lo prueba. El valor del proyecto está en el agente, que es independiente del canal |
| Chatwoot como panel | Requiere su propia base de datos y configuración, y deja de alcanzar con un solo comando |
| LangMem para la memoria | La implementación propia es corta y permite explicar cada decisión |
| RAG para las políticas | Son pocas páginas y alcanza con un archivo y una herramienta |
| Credenciales cargadas desde el chat web | Se eligió un único mecanismo, el archivo `.env` |
| Reglas procedimentales escritas por el agente | Riesgo de que un cliente modifique el comportamiento del agente |
