# Agente de atención al cliente

Agente de atención al cliente para Rentar Autos, una empresa de alquiler de autos ficticia. Responde consultas sobre las reservas del cliente, la disponibilidad de autos, los precios y las políticas de la empresa, y puede cambiar la fecha de devolución de una reserva después de que el cliente confirma el cambio y la diferencia de precio.

El sistema tiene tres servicios:

- **reservas**, una API con los datos de prueba, que valida las reglas de negocio y calcula los precios.
- **agente**, un grafo de LangGraph con sus herramientas, más el chat web.
- **redis**, donde se guarda la conversación de cada cliente durante 24 horas.

## Arranque

Se necesita Docker con Compose 2.24 o posterior. Docker Desktop actual ya lo incluye.

1. Copie el archivo de ejemplo de configuración.

   ```bash
   cp .env.example .env
   ```

   En Windows con PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Abra `.env` y complete la credencial del proveedor del modelo.
   - Con `LLM_PROVIDER=openai`, complete `OPENAI_API_KEY`.
   - Con `LLM_PROVIDER=anthropic`, complete `ANTHROPIC_API_KEY`.
   - `LLM_MODEL` y `LANGSMITH_API_KEY` son opcionales.

3. Levante los servicios.

   ```bash
   docker compose up -d
   ```

4. Abra <http://localhost:8000> en el navegador, elija un cliente y escriba su consulta.

Si falta una variable, el agente se detiene y el mensaje indica cuál es. Se ve con:

```bash
docker compose logs agente
```

Para detener todo:

```bash
docker compose down
```

### Clientes de prueba

| Cliente | Situación |
|---|---|
| Ana | Reserva en curso con saldo pendiente |
| Bruno | Dos reservas próximas |
| Carla | Solo reservas terminadas |
| Diego | Sin reservas |

Las reservas se crean al arrancar, con fechas relativas al día de hoy. Cada vez que el servicio de reservas se reinicia, los datos vuelven a su estado inicial y se pierden los cambios hechos desde el chat. Si los servicios quedan encendidos varios días, el estado de las reservas avanza con el calendario. Por ejemplo, una reserva próxima pasa a estar en curso. Para empezar de cero:

```bash
docker compose restart reservas
```

Cambiar de cliente en el chat, o pulsar **Nueva conversación**, empieza una conversación sin historial.

## Reglas del cambio de devolución

- El agente primero muestra la nueva fecha, la diferencia de precio y el nuevo saldo, y aplica el cambio solo cuando el cliente lo confirma en un mensaje siguiente.
- La devolución se puede extender hasta 7 días sobre la fecha original, sumando todos los cambios.
- Solo se puede adelantar si lo ya pagado no supera el nuevo total, porque esta fase no hace reembolsos.
- Cada reserva admite como máximo 3 cambios por día, siempre con el mismo auto y al menos 1 día de alquiler.
- Una propuesta vence a los 15 minutos. Si el precio cambió al confirmar, el agente presenta la propuesta nueva.

## Desarrollo

Requiere Python 3.12 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff format --check .
uv run ruff check .
uv run mypy agente reservas
uv run pytest
```

Las pruebas no usan red ni credenciales. Las que necesitan Redis están marcadas y se corren aparte, con un Redis 8 en el puerto 6379:

```bash
docker run -d --name redis-prueba -p 6379:6379 redis:8.12.0
uv run pytest -m redis
```

## Seguridad de la credencial

- La credencial solo se lee de `.env`. Ese archivo no se sube al repositorio y no se copia a la imagen de Docker.
- Los errores del modelo se registran solo por su tipo, sin el texto del proveedor.
- `docker compose config` y `docker inspect` muestran las variables de entorno sin ocultar, así que la salida de esos comandos no se debe compartir.
