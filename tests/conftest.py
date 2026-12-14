from pathlib import Path

import pytest

from agente_bcra.bcra import BcraClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture
def bcra() -> BcraClient:
    return BcraClient(FIXTURES)
