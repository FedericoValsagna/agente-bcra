"""The Claude models the agent can use, with their prices.

Choose one with `--model` (CLI and evals) or the AGENTE_BCRA_MODEL environment
variable. The default is Haiku: the task is simple (find a series, read a value,
ask for a calculation), and the evals say whether a bigger model is worth it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

ENV_VAR = "AGENTE_BCRA_MODEL"
DEFAULT = "haiku"


@dataclass(frozen=True)
class Model:
    id: str
    # USD per million tokens (Anthropic price list, November 2026).
    input: float
    output: float
    cache_write: float
    cache_read: float
    # Server-side fallback: if a safety check declines the request, the API
    # retries it on another model inside the same call. Haiku does not have it.
    fallbacks: bool


MODELS = {
    "haiku": Model("claude-haiku-5-5", 0.10, 0.50, 0.125, 0.01, fallbacks=False),
    "sonnet": Model("claude-sonnet-5-5", 2.00, 10.00, 2.50, 0.10, fallbacks=True),
    "opus": Model("claude-opus-5-5", 4.00, 20.00, 5.00, 0.20, fallbacks=True),
}


def resolve(name: str | None = None) -> Model:
    """The model for `name`, else for AGENTE_BCRA_MODEL, else the default."""
    name = name or os.environ.get(ENV_VAR) or DEFAULT
    try:
        return MODELS[name]
    except KeyError:
        raise ValueError(f"Unknown model '{name}'. Choose one of: {', '.join(MODELS)}.") from None
