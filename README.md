# agente-bcra

Un agente que responde preguntas sobre datos económicos de Argentina (tipo de
cambio, inflación, reservas, tasas de interés) con datos en vivo de la API
pública del BCRA, el Banco Central de la República Argentina.

Por ejemplo, para responder "¿Cuánto subió el dólar minorista entre el 1 de
julio y el 1 de diciembre?", el agente tiene que encontrar el dólar minorista
entre unas 4.000 series (`search_variables`), leerlo entre esas dos fechas
(`get_series`) y calcular la variación (`percent_change`).

Es un proyecto chico para aprender a armar un agente bien hecho: un loop de tool
use sobre la API de Claude, herramientas servidas por MCP y evals que muestran si
un cambio lo mejoró o lo empeoró.

## Cómo funciona

```
 pregunta ──> agent.py ──────────────> API de Claude (Haiku 5.5 por defecto)
               │  loop de tool use       pide herramientas / responde
               │
               └── cliente MCP ──stdio──> server.py (servidor MCP) ──> API del BCRA
                                           search_variables
                                           get_series
                                           percent_change
```

- **`agent.py`**: el loop. Le manda a Claude la pregunta y la lista de
  herramientas, ejecuta las herramientas que Claude pide (en paralelo cuando
  pide varias), le devuelve los resultados y termina cuando Claude responde.
  Cuenta tokens y costo, convierte las fallas de las herramientas en errores que
  Claude puede leer y corta a las 8 llamadas al modelo para no quedar en un
  loop infinito.
- **`server.py`**: un servidor MCP con tres herramientas. El agente lo levanta
  como subproceso, pero también funciona solo desde Claude Code o Claude Desktop.
- **`bcra.py`**: el cliente de la API del BCRA, solo con la biblioteca estándar.
  Puede leer respuestas grabadas (`fixtures/`) en lugar de ir a la red.
- **`evals/`**: 9 preguntas con respuesta conocida. Las corrige código y, lo que
  el código no puede corregir, un modelo chico que hace de juez (`grading.py`).

Por qué se eligió cada cosa: [docs/adr](docs/adr).

## Cómo correrlo

Python 3.11 o superior.

```bash
pip install -e ".[dev]"
ant auth login        # o definir ANTHROPIC_API_KEY
agente-bcra "¿A cuánto cerró ayer el dólar mayorista?"
agente-bcra --trace "¿Cuál fue la inflación de octubre?"   # muestra cada llamada a herramientas
```

### Elegir el modelo

Por defecto usa **Haiku 5.5**: la tarea es simple (buscar una serie, leer un
valor, pedir una cuenta) y es el modelo más barato. Se puede cambiar por
pregunta con `--model`, o para todo con la variable de entorno `AGENTE_BCRA_MODEL`.
Los modelos y sus precios están en [`models.py`](src/agente_bcra/models.py).

| `--model` | Modelo | Precio por millón de tokens (entrada / salida) |
|---|---|---|
| `haiku` (por defecto) | claude-haiku-5-5 | US$ 0,10 / 0,50 |
| `sonnet` | claude-sonnet-5-5 | US$ 2 / 10 |
| `opus` | claude-opus-5-5 | US$ 4 / 20 |

```bash
agente-bcra --model sonnet "¿Cuánto da hoy la tasa BADLAR?"
export AGENTE_BCRA_MODEL=opus   # para todas las corridas de esta terminal
```

### Usar las herramientas desde Claude Code (MCP)

```bash
claude mcp add bcra -- python -m agente_bcra.server
```

## Tests y evals

```bash
pytest          # 28 tests, gratis: la API de Claude está simulada
python evals/run_evals.py                          # todos los casos, con la API real de Claude (pago)
python evals/run_evals.py --model opus             # los mismos casos con otro modelo
python evals/run_evals.py --case badlar-ambiguous --repeat 5   # ¿qué tan estable es un caso?
```

Las evals usan la API real, así que cada corrida se paga: con Haiku, las 9
preguntas cuestan entre US$ 0,002 y 0,004 (sin contar el juez). Opus cuesta 40
veces más por token. El costo se muestra al final.

Los tests prueban el cliente del BCRA, las herramientas MCP (a través de un
cliente MCP real conectado en el mismo proceso) y el loop del agente (con un
modelo simulado que sigue un guion): que los resultados vuelvan con los ids
correctos, que las llamadas en paralelo vuelvan en un solo mensaje, que una
herramienta que se cae no tire abajo al agente, que se respete el límite de
llamadas y que el costo sume bien.

Las evals corren el modelo real contra datos del BCRA grabados el 2026-12-12,
así que los números esperados no cambian. Cada caso revisa la respuesta y
también *cómo* se llegó a ella: si leyó la serie correcta, si usó
`percent_change` en lugar de hacer la cuenta de cabeza y cuántas llamadas a
herramientas hizo. Incluyen preguntas que el agente no debería contestar con un
número: el dólar blue (el BCRA no lo publica) y una serie que no existe. Cada
corrida guarda las respuestas y todas las llamadas en `evals/results/`.

### Resultados

| Fecha | Modelo | Aciertos | Costo total | Llamadas a herramientas por pregunta |
|---|---|---|---|---|
| 2026-12-14 | Haiku 5.5 | 8/9 | US$ 0,0041 | 1 a 3 |
| 2026-12-14 | Haiku 5.5 | **9/9** | US$ 0,0022 | 1 a 3 |

Con Haiku pasan todos los casos, por menos de un centavo de dólar las 9
preguntas, así que no hace falta un modelo más grande. La segunda corrida costó
la mitad porque el system prompt y las herramientas ya estaban en la caché.

El único fallo de la primera corrida fue un error de la eval, no del agente.
En `yearly-inflation` el agente respondió bien (33,1 %) con una sola llamada:
`search_variables` ya devuelve el último valor de cada serie. La eval exigía
además una llamada a `get_series` que no hacía falta. Se corrigió el caso para
que revise el número y la cantidad de llamadas, no un camino fijo. El detalle de
la corrida está en [`evals/results/`](evals/results).

## Limitaciones

- Solo usa la API "Monetarias" del BCRA (las mismas series que la página de
  principales variables).
- `search_variables` busca por palabras clave. Alcanza para unas 4.000 series
  con nombres descriptivos; con más, el paso siguiente serían embeddings.
- Una pregunta por vez: no tiene memoria de conversación.
