# 2. Herramientas servidas por MCP

## Contexto

El agente necesita herramientas para leer los datos del BCRA. Podrían ser
funciones comunes de Python dentro del agente.

## Decisión

Las herramientas viven en un servidor MCP (`server.py`). El agente lo levanta
como subproceso y se comunica con él por stdio, como cualquier otro cliente MCP.

## Consecuencias

- Las mismas herramientas funcionan desde Claude Code o Claude Desktop sin
  código extra (`claude mcp add bcra -- python -m agente_bcra.server`).
- El servidor MCP valida los argumentos contra el esquema de cada herramienta, y
  las definiciones de MCP se traducen casi una a una a las de la API de Claude
  (`mcp_tools.py`, pocas líneas).
- Costo: un subproceso por corrida y un cliente MCP asincrónico. Los tests evitan
  el subproceso conectando el cliente al servidor en el mismo proceso.
