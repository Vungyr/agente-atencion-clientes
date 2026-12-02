# Guía de revisión

Lo que el revisor mira primero en este repositorio. Complementa a `02-DOCS/wiki/sdd/constitution.md`.

## Qué es un fallo grave aquí

- Una herramienta o consulta que devuelve datos de un cliente distinto al de la conversación.
- Un identificador de cliente tomado de un parámetro que eligió el modelo o del texto del mensaje, y no de la sesión.
- Una credencial escrita en un registro, en una respuesta de error o en el repositorio.
- Una memoria de largo plazo guardada sin vencimiento.
- Una regla procedimental creada por el agente en lugar del panel.
- Un mensaje de una conversación derivada que llega al modelo.
- Un cambio que obliga a un paso manual además de `docker compose up`.

## Rutas que no se revisan

- `uv.lock`
- `reservas/datos/` (datos de prueba)
- `.rsc/`, `.claude/` y `02-DOCS/wiki/harness/`

## Límite de observaciones menores

Como máximo 3 observaciones menores por revisión. Las demás se descartan.

## Rutas que siempre revisa una persona

- `agente/herramientas.py` (identidad del cliente)
- `agente/memoria.py` (vencimientos y borrado)
- `docker-compose.yml` y `.env.example`

## Formato del resumen

El resumen empieza con el conteo, por ejemplo: "3 hallazgos: 1 bloqueante, 2 menores".
