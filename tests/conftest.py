from pathlib import Path

import pytest
import requests

from roplatform import sources
from roplatform.config import METRICS

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr(requests.Session, "send", refuse)


class FakeResponse:
    def __init__(self, url, text):
        self.url, self.text = url, text

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self, overrides=None):
        self.overrides = overrides or {}

    def get(self, url, params, timeout):
        metric = next(m for m in METRICS if sources.request_for(m) == (url, params))
        text = self.overrides.get(metric.id) or (FIXTURES / f"{metric.id}.json").read_text()
        return FakeResponse(url, text)


@pytest.fixture
def platform(tmp_path, monkeypatch):
    """A throwaway lake, embedded Postgres and report folder."""
    monkeypatch.setenv("PLATFORM_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("PLATFORM_REPORT_DIR", str(tmp_path / "report"))
    monkeypatch.delenv("WAREHOUSE_DSN", raising=False)
    monkeypatch.delenv("OPS_DSN", raising=False)
    monkeypatch.setattr(sources, "http_session", FakeSession)
    return tmp_path
