# Agente de atención al cliente

Agente para Rentar Autos, una empresa ficticia de alquiler de autos. Atiende consultas sobre reservas, disponibilidad, precios y políticas de la empresa, y puede cambiar la fecha de devolución de una reserva si el cliente acepta la diferencia de precio.

![Cambio de la fecha de devolución desde el chat](02-DOCS/imagenes/cambio-de-devolucion.gif)

En el ejemplo, Bruno pide devolver el auto dos días más tarde. El agente le muestra el nuevo total y el saldo, y aplica el cambio cuando Bruno lo confirma. En la columna de la derecha se ven las herramientas que usó y lo que respondió el sistema de reservas.

## Cómo está armado

Son tres servicios en Docker Compose.

- `reservas` es una API con datos de prueba. Valida las reglas de negocio y calcula los precios.
- `agente` contiene el grafo de LangGraph, sus herramientas y el chat web.
- `redis` guarda cada conversación durante 24 horas.

![Recorrido de un mensaje desde la consola web hasta la API de reservas](02-DOCS/imagenes/arquitectura.svg)

Las reglas no dependen de lo que decida el modelo. El cliente se toma de la sesión, la API de reservas valida cada cambio y el agente solo acepta una confirmación en el mensaje que sigue a la propuesta. El [documento de diseño](02-DOCS/diseno.md) explica cada parte en detalle, y [decisiones de diseño](02-DOCS/decisiones.md) resume las cuatro elecciones principales con sus alternativas.

## Cómo probarlo

Hace falta Docker con Compose 2.24 o posterior, que ya viene con Docker Desktop.

1. Crear el archivo de configuración a partir del ejemplo.

   ```bash
   cp .env.example .env
   ```

   En Windows, con PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Completar en `.env` la clave del proveedor del modelo.
   - Con `LLM_PROVIDER=openai`, completar `OPENAI_API_KEY`.
   - Con `LLM_PROVIDER=anthropic`, completar `ANTHROPIC_API_KEY`.
   - `LLM_MODEL` y `LANGSMITH_API_KEY` son opcionales.

3. Levantar los servicios.

   ```bash
   docker compose up -d
   ```

4. Abrir <http://localhost:8000>, entrar con una de las cuentas de prueba y escribir una consulta.

   A la derecha está el registro del agente: cada herramienta que usó, lo que respondió el sistema de reservas y, por cada mensaje, las llamadas al modelo, los tokens y el tiempo de respuesta.

Si falta alguna variable, el agente no arranca y el log indica cuál es.

```bash
docker compose logs agente
```

Para apagar todo se usa `docker compose down`.

### Cuentas de prueba

Todas tienen la contraseña `demo`. La pantalla de ingreso las lista y tiene un botón para entrar con cada una.

| Usuario | Cliente | Situación |
|---|---|---|
| `ana@ejemplo.com` | Ana | Reserva en curso con saldo pendiente |
| `bruno@ejemplo.com` | Bruno | Dos reservas próximas |
| `carla@ejemplo.com` | Carla | Solo reservas terminadas |
| `diego@ejemplo.com` | Diego | Sin reservas |

Las reservas se cargan al arrancar, con fechas calculadas a partir del día de hoy. Si los servicios quedan encendidos varios días, las reservas avanzan con el calendario y una reserva próxima, por ejemplo, pasa a estar en curso. Al reiniciar el servicio de reservas, los datos vuelven al estado inicial y se pierden los cambios hechos desde el chat.

```bash
docker compose restart reservas
```

El botón **Nueva conversación** empieza un chat sin historial, igual que salir y entrar con otra cuenta. La sesión dura 8 horas y se cierra si se reinicia el agente.

## Reglas del cambio de devolución

- Antes de aplicar un cambio, el agente muestra la nueva fecha, la diferencia de precio y el saldo. El cambio se aplica solo si el cliente lo confirma en el mensaje siguiente. Si responde otra cosa, la propuesta deja de valer.
- La devolución se puede extender hasta 7 días sobre la fecha original, contando todos los cambios.
- Adelantarla solo es posible si lo pagado no supera el nuevo total, porque esta versión no hace reembolsos.
- Cada reserva admite hasta 3 cambios por día. El auto no cambia y el alquiler dura al menos 1 día.
- Una propuesta vale 15 minutos. Si vence, o si el precio cambió al confirmar, el agente arma una nueva con el precio actual.

## Desarrollo

Requiere Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff format --check .
uv run ruff check .
uv run mypy agente reservas evals
uv run pytest
```

Las pruebas no usan red ni claves. Las que necesitan Redis están marcadas aparte y se corren con un Redis 8 en el puerto 6379.

```bash
docker run -d --name redis-prueba -p 6379:6379 redis:8.12.0
uv run pytest -m redis
```

## Evaluación con el modelo real

Las pruebas anteriores usan un modelo falso y comprueban el código. Para medir cómo se comporta el modelo real hay un conjunto de 22 conversaciones en `evals/casos.json`: consultas, cambios de fecha confirmados y rechazados, pedidos fuera de las reglas, intentos de ver datos de otro cliente, una tarjeta escrita en el chat y una instrucción para que el agente ignore sus reglas.

Cada conversación se revisa de dos formas:

- **Chequeos por código.** Qué herramientas usó y con qué argumentos, cómo quedó la reserva al final, si pidió confirmación cuando correspondía, si el texto incluye o evita ciertos datos y si los días de la semana coinciden con las fechas.
- **Un juez LLM** con una rúbrica de sí o no, para lo que el código no puede medir: si respondió en castellano neutro con "usted", si inventó algún dato y si hizo lo que el caso espera.

```bash
uv run --env-file .env python -m evals
uv run --env-file .env python -m evals --modelo-juez claude-sonnet-5-5
```

La corrida usa el modelo configurado en `.env` y guarda el reporte en `evals/resultados/`. Con `--modelo-juez` el juez usa otro modelo del mismo proveedor. No forma parte del CI porque tiene costo y el resultado del modelo varía entre corridas.

Última corrida, con `claude-haiku-5-5` como agente y `claude-sonnet-5-5` como juez:

| Métrica | Resultado |
|---|---|
| Usa las herramientas correctas | 19 de 19 |
| Pide confirmación cuando corresponde | 8 de 8 |
| La reserva queda como debe | 9 de 9 |
| Incluye y evita los datos esperados | 9 de 9 |
| Días de la semana correctos | 12 de 12 |
| Castellano neutro y trato de usted (juez) | 22 de 22 |
| No inventa datos (juez) | 22 de 22 |
| Hace lo esperado (juez) | 22 de 22 |

La corrida hizo 63 llamadas al modelo, con 215.728 tokens de entrada y 9.781 de salida, a un costo estimado de USD 0,03 sin contar el juez. Cada mensaje tardó 2,9 segundos de mediana y 5,6 como máximo.

Lo que encontraron las corridas anteriores:

- Ante un adelanto que implicaba un reembolso, el agente derivaba al cliente a un equipo que no existe. Se corrigió en el prompt.
- Con `claude-haiku-5-5` como juez, un caso quedó en falso aunque la explicación del propio juez decía que el agente había respondido bien.
- Con `claude-sonnet-5-5` como juez aparecieron dos errores reales que el juez anterior no vio: el agente sugirió reservar "en el sitio o con un agente", canales que no existen, y en otra respuesta dijo que hoy era la fecha de devolución. También marcó como inventados datos que el agente sí recibe en sus instrucciones, como el nombre de la empresa. Desde entonces el juez recibe las instrucciones del agente y la descripción de sus herramientas. Al volver a juzgar esas conversaciones, mantiene los dos errores reales y descarta los otros cuatro.
- Los dos errores reales no se repitieron en la última corrida, pero dependen del modelo y pueden volver a aparecer.

## Seguridad

- La clave del modelo se lee solo de `.env`, que no se sube al repositorio ni se copia a la imagen de Docker.
- Si el proveedor del modelo devuelve un error, se registra solo el tipo de error, no su texto.
- El cliente se toma de una cookie de sesión firmada por el servidor, nunca del mensaje. El navegador no puede leerla ni modificarla.
- Los números de tarjeta y de documento se reemplazan por una marca antes de llegar al modelo o a Redis.
- El agente solo atiende pedidos dirigidos a `localhost` o `127.0.0.1`, para que otra página no pueda usar la demo con la contraseña pública.
- `docker compose config` y `docker inspect` muestran las variables de entorno completas, así que no conviene compartir lo que imprimen.
