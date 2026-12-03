# Una sola imagen para los dos servicios de Python: la API de reservas y el agente.
FROM python:3.12.16-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Primero las dependencias, para que un cambio en el código no las reinstale.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY reservas ./reservas
COPY agente ./agente

RUN useradd --create-home --uid 1000 app
USER app

EXPOSE 8000 8001
CMD ["python", "-m", "agente"]
