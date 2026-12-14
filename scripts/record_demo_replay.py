"""Record prerecorded LIVE LLM outputs for the offline demo replay.

Runs the synthetic demo messages (examples/demo_messages.jsonl) through the
real Mistral provider for every built-in profile x {always-on, adaptive}
routing and writes examples/demo_replay.json. The demo UI serves these rows
only in "offline replay" mode and labels them as prerecorded; the
deterministic column is always computed live.

Usage:
    SLOGUARD_INFERENCE_PROVIDER=mistral uv run python scripts/record_demo_replay.py
"""

from __future__ import annotations

import copy
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope  # noqa: E402
from slopguard.config import Settings  # noqa: E402
from slopguard.inference import make_provider  # noqa: E402
from slopguard.models import UserPreferences  # noqa: E402
from slopguard.pipeline import Pipeline, ProcessResult  # noqa: E402
from slopguard.profiles import BUILTIN_PROFILES  # noqa: E402
from slopguard.storage import Repository  # noqa: E402

DEMO_PATH = ROOT / "examples" / "demo_messages.jsonl"
OUT_PATH = ROOT / "examples" / "demo_replay.json"


def row(r: ProcessResult) -> dict:
    a = r.assessment
    routing = a.llm_routing or {}
    llm = r.llm
    return {
        "fraud_risk": a.fraud_risk.level,
        "relevance": a.relevance.level,
        "relevance_rules": a.relevance.matched_rules,
        "quality": a.quality.classification,
        "importance": a.importance.category,
        "proposed_action": r.decision.proposed_action.action,
        "reason_codes": r.decision.reason_codes,
        "routed_to_llm": routing.get("route_to_llm"),
        "routing_reasons": routing.get("reasons", []),
        "llm_intent": llm.assessment.intent if llm and llm.assessment else None,
        "llm_fraud": llm.assessment.fraud_risk if llm and llm.assessment else None,
        "llm_manipulation": llm.assessment.manipulation_indicators if llm and llm.assessment else [],
        "llm_abstained": llm.abstained if llm else None,
        "llm_reasons": llm.assessment.reasons if llm and llm.assessment else [],
        "input_tokens": llm.input_tokens if llm else 0,
        "output_tokens": llm.output_tokens if llm else 0,
        "latency_ms": round(llm.latency_ms if llm else 0.0, 1),
    }


def main() -> int:
    settings = Settings()
    if settings.inference_provider == "none":
        print("ERROR: set SLOGUARD_INFERENCE_PROVIDER=mistral (and MISTRAL_API_KEY) to record live outputs")
        return 1
    provider = make_provider(settings)
    rows = [json.loads(line) for line in DEMO_PATH.read_text().splitlines() if line.strip()]
    repo = Repository(Path(os.environ.get("SLOGUARD_DEMO_REPLAY_DB", "/tmp/sg-demo-replay.db")))
    envelopes = [
        normalize_text_envelope(
            raw["text"],
            sender=raw.get("sender"),
            subject=raw.get("subject"),
            settings=settings,
            known_contact=raw.get("known_contact"),
        )
        for raw in rows
    ]
    configs: dict[str, dict[str, dict[str, dict]]] = {}
    for pid, profile in BUILTIN_PROFILES.items():
        configs[pid] = {}
        for routing in ("always", "adaptive"):
            s = copy.copy(settings)
            s.inference_routing = routing
            pipe = Pipeline(
                ManualAdapter(),
                repo,
                UserPreferences(inference_provider=provider.name),
                provider=provider,
                profile=profile,
                settings=s,
                inference_max_tokens=settings.inference_max_tokens,
                inference_timeout_s=settings.inference_timeout_s,
            )
            configs[pid][routing] = {}
            for raw, env in zip(rows, envelopes, strict=True):
                r = pipe.process(env, execute=False)
                configs[pid][routing][raw["id"]] = row(r)
                routed = (r.assessment.llm_routing or {}).get("route_to_llm")
                print(f"{pid:12s} {routing:8s} {raw['id']} routed={routed} fraud={r.assessment.fraud_risk.level}")
    out = {
        "meta": {
            "recorded_at": datetime.now(UTC).isoformat(),
            "provider": provider.name,
            "model": getattr(provider, "model", "unknown"),
            "source_messages": "examples/demo_messages.jsonl",
            "messages_synthetic": True,
            "note": (
                "PRERECORDED live LLM outputs for the offline demo replay. The demo UI labels these "
                "rows as prerecorded; the deterministic column is always computed live on this machine."
            ),
        },
        "configs": configs,
    }
    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
