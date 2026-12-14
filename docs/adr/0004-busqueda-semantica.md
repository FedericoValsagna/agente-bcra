# 4. Búsqueda semántica (embeddings) e híbrida en `search_variables`

## Contexto

`search_variables` buscaba por palabras clave: una serie aparecía solo si su
descripción tenía alguna palabra de la consulta. Muchas preguntas reales usan
otras palabras que las del BCRA: "ajuste de alquileres" no encuentra el "Índice
para Contratos de Locación", y "dólar" no aparece en la descripción de ninguna
serie de tipo de cambio. El catálogo en vivo tiene unas 4.000 series.

## Decisión

- **Búsqueda híbrida por defecto.** Se calculan dos rankings, uno por palabras y
  otro por similitud de embeddings, y se combinan con *reciprocal rank fusion*:
  cada serie suma `1 / (60 + posición)` por cada ranking en el que aparece. Las
  palabras exactas (BADLAR, UVA, un número de serie) siguen pesando, y además se
  encuentran series descriptas con otras palabras. `AGENTE_BCRA_SEARCH` elige
  `keyword`, `semantic` o `hybrid`.
- **Modelo local de embeddings** (fastembed, ONNX), sin API key ni costo por
  consulta. La API de Claude no genera embeddings, así que usarla obligaría a
  sumar otro proveedor y otra clave.
- **El modelo se eligió midiendo.** `evals/retrieval.py` corre 22 consultas
  escritas como las haría una persona, con la serie que tendría que aparecer, y
  no llama a Claude, así que es gratis. Resultados sobre `fixtures/` (cuántas
  veces la serie correcta queda primera / entre las 3 primeras):

  | Modelo | Palabras | Semántica | Híbrida |
  |---|---|---|---|
  | paraphrase-multilingual-MiniLM-L12-v2 (0,2 GB) | 12 / 15 | 9 / 16 | 11 / 17 |
  | paraphrase-multilingual-mpnet-base-v2 (1 GB) | 12 / 15 | 9 / 14 | 11 / 16 |
  | Qwen3-Embedding-0.6B, cuantizado (1,1 GB) | 12 / 15 | 9 / 11 | 12 / 16 |
  | **multilingual-e5-large (2,2 GB)** | 12 / 15 | **16 / 19** | **15 / 19** |

  Se eligió e5-large en modo híbrido: empata con el semántico en el top 3 y no
  depende solo del modelo para las siglas.
- **Se embebe la descripción junto con la unidad.** Las series de tipo de cambio
  dicen "dólar" solo en la unidad ("Pesos argentinos por dólar estadounidense").
  Con MiniLM, sumarla subió el semántico de 13 a 16 en el top 3.
- **Sin umbral de similitud.** e5 da similitudes de entre 0,7 y 0,9 a casi todo,
  así que un corte fijo no separa lo relevante de lo que no lo es. La
  herramienta devuelve las 10 mejores y su descripción le pide a Claude revisar
  que de verdad sean lo que se preguntó. La eval del dólar blue revisa que no
  responda con una serie parecida.
- **Los vectores se guardan en disco** (`~/.cache/agente-bcra/vectors/`), con el
  hash del texto como clave. Embeber el catálogo en vivo lleva más de un minuto;
  después solo se calculan las descripciones nuevas. `agente-bcra --index` lo
  hace por adelantado.

## Qué mostraron las evals del agente

Se sumaron dos casos con palabras que no están en la serie ("el índice que se
usa para actualizar los alquileres", "el techo de la banda del dólar"). Pasaron
con búsqueda híbrida **y también con búsqueda por palabras**: Claude reescribe
la consulta con la jerga del BCRA ("ICL Índice de Contratos de Locación"). Con
este agente y estos casos, la búsqueda semántica mejora la búsqueda en sí, pero
no cambió el resultado final. Donde más aporta es cuando la consulta llega con
las palabras del usuario (otro cliente MCP, un modelo más chico) y cuando las
palabras clave devuelven demasiadas series parecidas entre las 4.000.

## Consecuencias

- La primera búsqueda descarga el modelo (2,2 GB, una sola vez) y cada proceso
  tarda unos 10 segundos en cargarlo. `AGENTE_BCRA_SEARCH=keyword` evita las dos
  cosas.
- Los tests usan un modelo de embeddings falso, así que no descargan nada.
- Las 22 consultas de `evals/retrieval_cases.json` son pocas y las escribió una
  sola persona. Antes de cambiar de modelo, sumar casos.
