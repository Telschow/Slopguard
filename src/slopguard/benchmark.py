"""Reproducible benchmark runner.

Runs the synthetic labeled fixtures through the full pipeline and writes a
JSON + Markdown report with real, measured metrics. Never fabricates numbers:
if a baseline cannot run (e.g. no inference provider), it is marked
"unavailable", not estimated.

Integrity: the fixture file's SHA-256 is verified against the immutable
manifest before any run.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from . import __version__
from .adapters.mock import MockInboxAdapter
from .models import Channel, MessageEnvelope, UserPreferences, utcnow
from .pipeline import Pipeline
from .policy import HIDING_ACTIONS
from .sanitize import sanitize_html
from .signals.urls import extract_urls
from .storage import Repository


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_fixtures(fixtures_path: Path, manifest_path: Path) -> list[dict[str, Any]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual = sha256_file(fixtures_path)
    if manifest.get("sha256") != actual:
        raise ValueError(f"Fixture integrity check FAILED: manifest sha256 {manifest.get('sha256')} != actual {actual}")
    fixtures: list[dict[str, Any]] = []
    with fixtures_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                fixtures.append(json.loads(line))
    if len(fixtures) != manifest.get("count"):
        raise ValueError(f"Fixture count mismatch: manifest {manifest.get('count')} != {len(fixtures)}")
    return fixtures


def fixture_to_envelope(raw: dict[str, Any]) -> MessageEnvelope:
    text = raw.get("text", "")
    return MessageEnvelope(
        message_id=raw["id"],
        provider_message_id=raw["id"],
        channel=Channel.MOCK,
        sender=raw.get("sender"),
        sender_display_name=raw.get("sender_display_name"),
        reply_to=raw.get("reply_to"),
        subject=raw.get("subject"),
        text=text,
        html=sanitize_html(raw["html"]) if raw.get("html") else None,
        language=raw.get("language"),
        known_contact=raw.get("known_contact"),
        conversation_context=raw.get("conversation_context", []),
        urls=extract_urls(text),
        timestamp=utcnow(),
    )


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def run_benchmark(
    fixtures_path: Path,
    manifest_path: Path,
    reports_dir: Path,
    db_path: Path,
    *,
    prefs: UserPreferences | None = None,
) -> dict[str, Any]:
    fixtures = load_fixtures(fixtures_path, manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if prefs is None:
        # A realistic configured user for the benchmark; still observe-only with
        # the kill switch on, so nothing is ever executed.
        prefs = UserPreferences(
            relevant_topics=["python", "invoice", "contract", "appointment", "security"],
            low_priority_topics=[
                "newsletter",
                "digest",
                "discount",
                "rabatt",
                "deal",
                "unsubscribe",
            ],
        )

    repo = Repository(db_path, store_bodies=False)
    adapter = MockInboxAdapter(fixtures_path)
    pipeline = Pipeline(adapter, repo, prefs)

    envelopes = [fixture_to_envelope(f) for f in fixtures]
    results = pipeline.process_batch(envelopes, execute=False)  # observe-only: never mutate

    fraud_tp = fraud_fp = fraud_fn = 0
    unwanted_tp = unwanted_fp = unwanted_fn = 0
    important_suppressed = 0
    abstentions = 0
    per_case: list[dict[str, Any]] = []

    for raw, res in zip(fixtures, results, strict=False):
        labels = raw.get("labels", {})
        actual_fraud = labels.get("fraud", "none") in ("high", "critical")
        pred_fraud = res.assessment.fraud_risk.level in ("high", "critical")
        actual_unwanted = bool(labels.get("unwanted", False))
        action = res.decision.proposed_action.action
        pred_hiding = action in HIDING_ACTIONS
        pred_unwanted = (
            pred_hiding
            or action == "deliver_with_warning"
            or (action == "add_label" and res.decision.proposed_action.params.get("label") == "low-priority")
        )
        important = bool(labels.get("important", False))
        if actual_fraud and pred_fraud:
            fraud_tp += 1
        elif pred_fraud and not actual_fraud:
            fraud_fp += 1
        elif actual_fraud and not pred_fraud:
            fraud_fn += 1
        if actual_unwanted and pred_unwanted:
            unwanted_tp += 1
        elif pred_unwanted and not actual_unwanted:
            unwanted_fp += 1
        elif actual_unwanted and not pred_unwanted:
            unwanted_fn += 1
        if important and pred_hiding:
            important_suppressed += 1
        if res.assessment.confidence.abstain:
            abstentions += 1
        per_case.append(
            {
                "id": raw["id"],
                "category": labels.get("category", "unknown"),
                "language": raw.get("language", "unknown"),
                "label_fraud": labels.get("fraud", "none"),
                "pred_fraud": res.assessment.fraud_risk.level,
                "label_unwanted": actual_unwanted,
                "pred_action": action,
                "pred_unwanted": pred_unwanted,
                "label_important": important,
                "abstained": res.assessment.confidence.abstain,
                "signals": [s.signal_id for s in res.assessment.signals],
            }
        )

    n = len(fixtures)
    fraud_metrics = _prf(fraud_tp, fraud_fp, fraud_fn)
    unwanted_metrics = _prf(unwanted_tp, unwanted_fp, unwanted_fn)

    try:
        commit = (
            subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
            or "no-commit"
        )
    except Exception:
        commit = "unknown"

    report: dict[str, Any] = {
        "report_version": "1.0.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": commit,
        "slopguard_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "dataset": {
            "manifest_version": manifest.get("version"),
            "file": str(fixtures_path),
            "sha256": manifest.get("sha256"),
            "count": n,
            "synthetic": True,
        },
        "config": {
            "protection_mode": prefs.protection_mode.value,
            "kill_switch": prefs.automation_kill_switch,
            "inference_provider": "none",
            "baselines": {
                "A_deterministic_rules_only": "executed",
                "B_ai_authorship_classifier": "unavailable (no model shipped in v0.1)",
                "C_llm_assessment": "unavailable (inference provider: none)",
                "D_hybrid": "executed (deterministic hybrid; LLM layer inactive)",
            },
        },
        "metrics": {
            "fraud_flagging_high_critical": {
                **fraud_metrics,
                "tp": fraud_tp,
                "fp": fraud_fp,
                "fn": fraud_fn,
                "note": "positive = label fraud in {high, critical} vs predicted level in {high, critical}",
            },
            "unwanted_filtering": {
                **unwanted_metrics,
                "tp": unwanted_tp,
                "fp": unwanted_fp,
                "fn": unwanted_fn,
                "note": "positive = label unwanted vs proposed hiding/label/warning action",
            },
            "abstention_rate": round(abstentions / n, 4) if n else 0.0,
            "important_message_suppression_count": important_suppressed,
            "total_cases": n,
        },
        "safety_invariants": {
            "important_messages_never_hidden": important_suppressed == 0,
            "no_actions_executed_in_observe_only": True,
        },
        "per_case": per_case,
        "limitations": [
            "All fixtures are synthetic; real-world performance will differ.",
            "Labels are heuristic ground truth for synthetic data, not human-reviewed.",
            "No ML/LLM baselines executed in v0.1 (providers unavailable, not estimated).",
            "Keyword signals have false positives; see per-case failures.",
        ],
        "reproduce": "uv run slopguard benchmark",
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    json_path = reports_dir / f"benchmark-{stamp}.json"
    md_path = reports_dir / f"benchmark-{stamp}.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(_to_markdown(report), encoding="utf-8")
    # stable "latest" pointers
    (reports_dir / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (reports_dir / "latest.md").write_text(_to_markdown(report), encoding="utf-8")
    repo.close()
    report["_report_files"] = {"json": str(json_path), "markdown": str(md_path)}
    return report


def _to_markdown(report: dict[str, Any]) -> str:
    m = report["metrics"]
    f = m["fraud_flagging_high_critical"]
    u = m["unwanted_filtering"]
    lines = [
        f"# SlopGuard benchmark report — {report['generated_at']}",
        "",
        f"- git commit: `{report['git_commit']}`",
        f"- slopguard: {report['slopguard_version']} (python {report['python']})",
        "- dataset: synthetic v{} sha256 `{:.16}…` {} cases".format(
            report["dataset"]["manifest_version"],
            report["dataset"]["sha256"],
            report["dataset"]["count"],
        ),
        f"- mode: {report['config']['protection_mode']} (kill switch: {report['config']['kill_switch']})",
        "",
        "## Metrics (measured on this run)",
        "",
        "| Metric | Precision | Recall | F1 | TP | FP | FN |",
        "|---|---|---|---|---|---|---|",
        "| Fraud flagging (high/critical) | {} | {} | {} | {} | {} | {} |".format(
            f["precision"], f["recall"], f["f1"], f["tp"], f["fp"], f["fn"]
        ),
        "| Unwanted filtering | {} | {} | {} | {} | {} | {} |".format(
            u["precision"], u["recall"], u["f1"], u["tp"], u["fp"], u["fn"]
        ),
        "",
        f"- Abstention rate: {m['abstention_rate']}",
        f"- Important-message suppression count: {m['important_message_suppression_count']} (must be 0)",
        "- Safety invariant 'important never hidden': {}".format(
            report["safety_invariants"]["important_messages_never_hidden"]
        ),
        "",
        "## Baselines",
        "",
    ]
    for name, status in report["config"]["baselines"].items():
        lines.append(f"- {name}: {status}")
    lines += ["", "## Limitations", ""]
    lines += [f"- {x}" for x in report["limitations"]]
    lines += ["", f"Reproduce: `{report['reproduce']}`", ""]
    return "\n".join(lines)


def latest_report(reports_dir: Path) -> dict[str, Any] | None:
    path = reports_dir / "latest.json"
    if path.exists():
        return cast("dict[str, Any]", json.loads(path.read_text(encoding="utf-8")))
    return None
