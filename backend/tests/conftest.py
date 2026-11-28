import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from drishti.db import Database  # noqa: E402


@pytest.fixture
def db():
    d = Database(":memory:")
    d.user()
    yield d
    d.close()
