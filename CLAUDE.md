# agente-bcra

Agente que responde preguntas sobre estadísticas del BCRA (Banco Central de la República Argentina).
Arquitectura y decisiones: README.md y docs/adr/.

## Estructura
- `src/agente_bcra/agent.py`: el loop de tool use (Messages API de Claude). Acá no va código de MCP
  ni del BCRA.
- `src/agente_bcra/server.py`: servidor MCP con las herramientas. Los docstrings de las herramientas
  son las descripciones que lee Claude: cambiarlos con cuidado y correr las evals después.
- `src/agente_bcra/search.py`: búsqueda en el catálogo por palabras, por embeddings (modelo local
  con fastembed) o híbrida. `AGENTE_BCRA_SEARCH` elige el modo (ADR 4).
- `src/agente_bcra/bcra.py`: cliente de la API del BCRA, solo con la biblioteca estándar.
- `src/agente_bcra/models.py`: los modelos de Claude que se pueden usar y sus precios. Haiku por
  defecto; `--model` o `AGENTE_BCRA_MODEL` para cambiarlo.
- `evals/`: casos con respuesta conocida sobre `fixtures/` (datos grabados el 2026-12-12).

## Comandos
- `pytest`: tests unitarios, sin API key ni modelo de embeddings. Tienen que pasar antes de cada
  commit.
- `python evals/retrieval.py`: mide solo la búsqueda, gratis. Correrlo después de tocar
  `search.py` o de cambiar el modelo de embeddings.
- `ruff check . && ruff format .`
- `python evals/run_evals.py`: usa la API real de Claude y cuesta plata. Correrlo después de cambiar
  el system prompt, la descripción de una herramienta o el loop, y comparar con el último archivo
  de `evals/results/`.

## Reglas
- Las cuentas van en herramientas, no en la respuesta del modelo (ADR 3).
- Nunca escribir un valor del BCRA a mano fuera de `fixtures/` y `evals/cases.json`.
- Las fallas que el modelo puede corregir (fecha mal escrita, id inexistente) lanzan `ToolError`
  con un mensaje que dice cómo corregirlas.
- El código, los nombres y los comentarios van en inglés; la documentación, en español.
