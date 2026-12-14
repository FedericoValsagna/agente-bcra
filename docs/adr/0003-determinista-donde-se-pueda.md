# 3. Código determinista donde alcance

## Contexto

Un modelo puede equivocarse en una cuenta, y sus respuestas varían de una
corrida a otra. Los datos en vivo cambian todos los días.

## Decisión

- Las cuentas son una herramienta (`percent_change`), no algo que el modelo hace
  de cabeza. El system prompt le pide usarla y una eval revisa que lo haga.
- Las series largas se achican en la herramienta, que siempre devuelve exactos
  el primer valor, el último, el mínimo y el máximo. El modelo recibe lo que
  necesita para responder sin 250 números en su contexto.
- Las evals leen respuestas del BCRA grabadas el 2026-12-12 (`fixtures/`), así
  que las respuestas esperadas son fijas. Lo único que varía es el modelo, y
  `--repeat` mide cuánto.
- Las evals corrigen primero con código (números en la respuesta, serie leída,
  herramientas usadas). Un modelo chico y barato que hace de juez revisa solo lo
  que el código no puede, como "dice que el BCRA no publica este dato".

## Consecuencias

- Los fixtures van a quedar viejos. Volver a grabarlos implica actualizar los
  números esperados en `evals/cases.json`.
