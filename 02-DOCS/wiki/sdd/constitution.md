---
type: constitution
title: agente-atencion-clientes — Constitución
description: Principios no negociables que respeta cada fase de rsc-sdd.
tags: [sdd, constitution]
timestamp: 2026-12-02T23:30:00Z
topic: sdd
version: v1.0.0
---

# agente-atencion-clientes — Constitución

> Versión: v1.0.0 · Ratificada: 2026-12-02 · Última enmienda: 2026-12-02
> Principios que respeta cada fase de rsc-sdd. El detalle técnico está en
> `02-DOCS/diseno.md`; este archivo fija la regla y enlaza el detalle.

## 1. Stack

1. Python 3.12, con dependencias gestionadas por uv. Un solo `uv.lock`, versionado.
2. Componentes fijos: FastAPI para el agente y la API de reservas, LangGraph para el grafo,
   `langgraph-checkpoint-redis` para la memoria y Redis 8. Reemplazar uno es una enmienda MAYOR.
3. El modelo se elige con `LLM_PROVIDER` (`openai` o `anthropic`). Ningún módulo fuera de la
   fábrica del modelo depende de un proveedor concreto.
4. El chat web y el panel son HTML, CSS y JavaScript sin framework ni paso de compilación.
5. Con un `.env` completo, `docker compose up` levanta el sistema entero, con los datos de prueba
   cargados. No existe ningún paso manual adicional.

## 2. Calidad

6. `ruff format` y `ruff check` pasan sin errores en cada commit y en CI.
7. Toda función pública tiene anotaciones de tipo y `mypy` pasa sin errores en `agente/` y
   `reservas/`.
8. Los tests corren con pytest, sin credenciales ni red: el modelo se reemplaza por uno falso.
   La cobertura de líneas de `agente/` y `reservas/` es de al menos 80 %.
9. Cada herramienta del agente y cada tipo de memoria tiene al menos un test. Existe un test que
   verifica que un cliente no puede leer datos de otro.

## 3. Convenciones

10. La estructura de carpetas sigue `02-DOCS/diseno.md` § 13. El código usa nombres en español,
    sin tildes, en `snake_case`. Los textos que ve el usuario están en castellano neutro.
11. La API de reservas responde los errores como `{"error": {"codigo": ..., "mensaje": ...}}` con
    el código HTTP correspondiente. Las herramientas del agente nunca propagan una excepción al
    modelo: devuelven un mensaje de error legible.
12. Los commits siguen gitmoji y Conventional Commits, por ejemplo `✨ feat(agente): ...`.

## 4. Ramas y publicación

13. Los cambios van directo a `main`, y cada commit deja los tests en verde. Publicar en GitHub
    requiere la aprobación explícita del responsable.
14. **La autoría de git es humana.** Sin `Co-Authored-By` de una IA y sin pie de "generado con".
    Se controla en la fase `ship`.

## 5. Seguridad y privacidad

15. Ningún secreto entra al repositorio. Las credenciales viven solo en `.env`, que está en
    `.gitignore`; `.env.example` no lleva valores reales.
16. Ninguna credencial aparece en los registros ni en las respuestas de error.
17. El identificador del cliente proviene de la sesión del chat. Ninguna herramienta lo recibe
    como parámetro elegido por el modelo, y la API de reservas solo devuelve datos de ese cliente.
18. Las reglas procedimentales solo se crean desde el panel del operador. El agente no puede
    escribirlas.
19. Cada cliente tiene un límite de mensajes por minuto.
20. Toda memoria de largo plazo tiene vencimiento, y existe una forma de borrar los datos de un
    cliente.

## 6. Interfaz

21. El chat y el panel se usan con teclado, muestran el foco y cumplen el contraste WCAG 2.2 AA.
    Funcionan en pantallas de 375 px de ancho.

## 7. Presupuestos

22. Cada llamada al modelo incluye como máximo los últimos 20 mensajes y un resumen de los
    anteriores.

## 8. Conocimiento y decisiones

23. Cada decisión significativa se registra en `02-DOCS/wiki/sdd/decisions.md` con fecha,
    opciones y motivo. La constitución es el registro de mayor jerarquía.
24. `02-DOCS/diseno.md` se actualiza en el mismo cambio que modifica la arquitectura.

## Definición de terminado (lo que revisa `verify`)

Un cambio se publica solo si se cumple todo lo siguiente:

- [ ] Formato y lint sin errores (principio 6).
- [ ] `mypy` sin errores (principio 7).
- [ ] Tests en verde y cobertura de al menos 80 % (principios 8 y 9).
- [ ] Convenciones respetadas (principios 10 a 12).
- [ ] Autoría humana y aprobación para publicar (principios 13 y 14).
- [ ] Sin secretos ni credenciales expuestas y aislamiento entre clientes intacto (principios 15 a 20).
- [ ] Interfaz accesible si el cambio toca el chat o el panel (principio 21).
- [ ] Presupuesto de contexto respetado (principio 22).
- [ ] Decisiones registradas y diseño actualizado (principios 23 y 24).
- [ ] `docker compose up` sigue levantando el sistema sin pasos extra (principio 5).

## Registro de enmiendas (solo se agrega)

| Fecha | Versión | Cambio | Motivo |
|------|---------|--------|-----|
| 2026-12-02 | draft | Borrador generado por `rsc onboard`. | El flujo SDD necesita una constitución. |
| 2026-12-02 | draft | Borrador completo con 24 principios, sin canal de WhatsApp. | Fase `constitution`. |
| 2026-12-02 | v1.0.0 | Constitución ratificada por el responsable del proyecto. | Inicio del proyecto. |
