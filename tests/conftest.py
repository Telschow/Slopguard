from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from slopguard.adapters.manual import normalize_text_envelope
from slopguard.adapters.mock import MockInboxAdapter
from slopguard.config import Settings
from slopguard.models import UserPreferences
from slopguard.storage import Repository


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    s = Settings()
    s.db_path = tmp_path / "test.db"
    s.benchmark_reports_dir = tmp_path / "reports"
    return s


@pytest.fixture()
def repo(settings: Settings) -> Repository:
    r = Repository(settings.db_path, store_bodies=True, retention_days=30)
    yield r
    r.close()


@pytest.fixture()
def prefs() -> UserPreferences:
    return UserPreferences()


@pytest.fixture()
def mock_adapter(settings: Settings) -> MockInboxAdapter:
    return MockInboxAdapter(settings.mock_inbox_path)


@pytest.fixture()
def envelope(settings: Settings):
    return normalize_text_envelope(
        "Hello Anna, are we still on for dinner on Saturday at 7pm?",
        sender="anna@example.com",
        subject="Dinner?",
        settings=settings,
        known_contact=True,
    )


@pytest.fixture(autouse=True)
def _api_token_env(monkeypatch):
    monkeypatch.setenv("SLOGUARD_API_TOKEN", "test-token")
