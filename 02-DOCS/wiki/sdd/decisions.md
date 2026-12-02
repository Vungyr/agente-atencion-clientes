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
