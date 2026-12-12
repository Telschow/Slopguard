"""Configuration loading: configs/defaults.yaml plus environment overrides.

Secrets are never hardcoded; only non-secret runtime settings may come from
environment variables (see .env.example).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULTS_PATH = REPO_ROOT / "configs" / "defaults.yaml"


def _expand(path: str) -> str:
    return os.path.expandvars(os.path.expanduser(path))


def load_defaults(path: Path | None = None) -> dict[str, Any]:
    with (path or DEFAULTS_PATH).open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid defaults file: {path or DEFAULTS_PATH}")
    return data


class Settings:
    """Resolved runtime settings (defaults + env overrides)."""

    def __init__(self, defaults: dict[str, Any] | None = None) -> None:
        self.defaults = defaults if defaults is not None else load_defaults()
        env = os.environ
        self.protection_mode = env.get("SLOGUARD_PROTECTION_MODE", self.defaults["protection_mode"])
        self.kill_switch = env.get("SLOGUARD_KILL_SWITCH", "").lower() in ("1", "true", "yes") or (
            "SLOGUARD_KILL_SWITCH" not in env and bool(self.defaults["automation_kill_switch"])
        )
        self.max_message_bytes = int(self.defaults["max_message_bytes"])
        self.store_message_bodies = bool(self.defaults["store_message_bodies"])
        self.retention_days = int(self.defaults["retention_days"])
        self.inference_provider = env.get("SLOGUARD_INFERENCE_PROVIDER", self.defaults["inference"]["provider"])
        self.inference_model = env.get("SLOGUARD_INFERENCE_MODEL", self.defaults["inference"]["model"])
        self.inference_max_tokens = int(self.defaults["inference"]["max_tokens"])
        self.inference_timeout_s = float(self.defaults["inference"]["timeout_s"])
        self.inference_api_key_env = self.defaults["inference"]["api_key_env"]
        self.inference_routing = env.get("SLOGUARD_INFERENCE_ROUTING", self.defaults["inference"]["routing"])
        self.allow_cloud_real_content = env.get(
            "SLOGUARD_ALLOW_CLOUD_REAL_CONTENT",
            str(self.defaults["inference"]["allow_cloud_inference_with_real_content"]),
        ).lower() in ("1", "true", "yes")
        self.llm_redaction = self.defaults["inference"]["llm_redaction"]
        db_default = _expand(self.defaults["database"]["default_path"])
        self.db_path = Path(_expand(env.get("SLOGUARD_DB_PATH", db_default)))
        self.server_host = self.defaults["server"]["host"]
        self.server_port = int(self.defaults["server"]["port"])
        self.benchmark_fixtures = REPO_ROOT / self.defaults["benchmark"]["fixtures"]
        self.benchmark_manifest = REPO_ROOT / self.defaults["benchmark"]["manifest"]
        self.benchmark_reports_dir = REPO_ROOT / self.defaults["benchmark"]["reports_dir"]
        self.mock_inbox_path = REPO_ROOT / "examples" / "mock_inbox.jsonl"
