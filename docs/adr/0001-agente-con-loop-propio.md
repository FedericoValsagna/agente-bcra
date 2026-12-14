# 1. Un agente, con un loop escrito a mano

## Contexto

Una pregunta como "¿cuánto subió el dólar desde julio?" lleva varios pasos que
dependen entre sí: encontrar cuál de las ~4.000 series es el dólar minorista,
leerla entre dos fechas y calcular la variación. Los pasos cambian según la
pregunta, así que un script fijo necesitaría un parser para cada forma de
preguntar.

## Decisión

Un agente: Claude elige qué herramientas llamar y en qué orden.

El loop está escrito a mano sobre la Messages API, no con el tool runner del SDK:

- Cada llamada a una herramienta y su resultado quedan registrados, y se suman
  los tokens y el costo de cada pregunta. Las evals lo necesitan para revisar
  *cómo* se llegó a una respuesta.
- Las fallas de las herramientas se convierten en resultados con `is_error` que
  Claude puede leer y de los que se puede recuperar.
- Es corto (unas 60 líneas) y muestra lo que hace un tool runner por debajo.

## Consecuencias

- El loop tiene que resolver lo que resolvería el tool runner: devolver sin
  cambios los bloques de thinking, mandar en un solo mensaje los resultados de
  las llamadas en paralelo y manejar los motivos de corte (`refusal`,
  `max_tokens`). Cada uno tiene un test en `tests/test_agent.py`.
- Un límite de 8 llamadas al modelo evita que el loop no termine nunca.
- Alternativa descartada: Claude Managed Agents, donde Anthropic aloja el loop.
  Eliminaría este código, pero el objetivo del proyecto es entender y controlar
  el loop.
