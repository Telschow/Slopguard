#!/usr/bin/env python3
"""Export the static website demo data from the REAL SlopGuard pipeline.

Runs the deterministic pipeline (NullProvider, no network) over examples/demo_messages.jsonl
for each builtin profile and writes site/demo-data.json. The website demo is a static,
clearly-labelled offline replay of these genuine app outputs — no invented model output.

usage: uv run python scripts/export_demo_data.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from slopguard import __version__  # noqa: E402
from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope  # noqa: E402
from slopguard.config import Settings  # noqa: E402
from slopguard.inference import NullProvider  # noqa: E402
from slopguard.models import UserPreferences  # noqa: E402
from slopguard.pipeline import Pipeline  # noqa: E402
from slopguard.profiles import BUILTIN_PROFILES  # noqa: E402
from slopguard.storage import Repository  # noqa: E402


def main() -> int:
    settings = Settings()
    rows = [
        json.loads(line)
        for line in (ROOT / "examples" / "demo_messages.jsonl").read_text().splitlines()
        if line.strip()
    ]
    out: dict = {
        "meta": {
            "app": "SlopGuard",
            "version": __version__,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "synthetic": True,
            "mode": "deterministic offline export (NullProvider, no network, no LLM)",
            "source": "examples/demo_messages.jsonl via slopguard Pipeline",
        },
        "profiles": {},
        "messages": [],
    }
    seen = set()
    for raw in rows:
        if raw["id"] not in seen:
            seen.add(raw["id"])
            out["messages"].append({"id": raw["id"], "subject": raw.get("subject"), "sender": raw.get("sender")})
    for pid, prof in BUILTIN_PROFILES.items():
        repo = Repository(ROOT / ".demo-export-tmp.db", store_bodies=False)
        try:
            pipe = Pipeline(ManualAdapter(), repo, UserPreferences(), provider=NullProvider(), profile=prof)
            results = []
            for raw in rows:
                env = normalize_text_envelope(
                    raw["text"],
                    sender=raw.get("sender"),
                    subject=raw.get("subject"),
                    settings=settings,
                    known_contact=raw.get("known_contact"),
                )
                r = pipe.process(env, execute=False)
                a = r.assessment
                results.append(
                    {
                        "id": raw["id"],
                        "relevance": a.relevance.level,
                        "relevance_rules": a.relevance.matched_rules,
                        "fraud_risk": a.fraud_risk.level,
                        "importance": a.importance.category,
                        "proposed_action": r.decision.proposed_action.action,
                        "reason_codes": r.decision.reason_codes,
                        "reasons": a.human_readable_reasons,
                    }
                )
            out["profiles"][pid] = {"name": prof.name, "role": prof.role, "results": {r["id"]: r for r in results}}
        finally:
            repo.close()
            (ROOT / ".demo-export-tmp.db").unlink(missing_ok=True)

    dest = ROOT / "site" / "demo-data.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    (ROOT / "site" / "demo-data.sha256").write_text(f"{digest}  demo-data.json\n")
    print(
        f"wrote {dest} ({dest.stat().st_size} bytes) sha256={digest[:16]}… profiles={list(out['profiles'])} msgs={len(out['messages'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
