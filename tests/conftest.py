import pytest

from coresignal import _core


@pytest.fixture(autouse=True)
def full_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_core.JITTER, "uniform", lambda _low, high: high)
