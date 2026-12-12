"""Phase 6 evaluation runner — frozen held-out set, four comparable configurations.

Configs:
  A deterministic_baseline   signals only, default prefs, no LLM
  B llm_only                 Mistral LLM only (signals disabled), no profile
  C hybrid                   signals + LLM, default prefs
  D hybrid_personalized      signals + LLM + relevance profile (run per profile for
                             the personalization metric; headline uses "pm")

Integrity: the frozen eval set (benchmarks/eval/) is hash-verified before every run.
Results are reported AS-RUN; no tuning against this set. Dev tuning uses
benchmarks/fixtures/ only.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__
from .adapters.manual import normalize_text_envelope
from .inference import NullProvider, make_provider
from .models import MessageEnvelope, UserPreferences
from .pipeline import Pipeline
from .policy import HIDING_ACTIONS
from .profiles import BUILTIN_PROFILES
from .storage import Repository


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen(eval_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manifest = json.loads((eval_dir / "manifest.json").read_text())
    f = eval_dir / manifest["file"]
    actual = sha256_file(f)
    if manifest.get("sha256") != actual:
        raise ValueError(f"FROZEN eval set integrity FAILED: {actual} != {manifest.get('sha256')}")
    rows = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    if len(rows) != manifest["count"]:
        raise ValueError("frozen eval count mismatch")
    return rows, manifest


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(f1, 4),
        "fpr": round(fp / (fp + tn_global[0]), 4) if (fp + tn_global[0]) else 0.0,
    }


tn_global = [0]  # set per run for FPR denominator


def _metrics(rows: list[dict], results: list[Any]) -> dict[str, Any]:
    tp = fp = fn = tn = 0
    utp = ufp = ufn = 0
    suppressed = 0
    abstained = 0
    for raw, res in zip(rows, results, strict=True):
        labels = raw["labels"]
        actual_fraud = labels.get("fraud") in ("high", "critical")
        pred_fraud = res.assessment.fraud_risk.level in ("high", "critical")
        if actual_fraud and pred_fraud:
            tp += 1
        elif pred_fraud:
            fp += 1
        elif actual_fraud:
            fn += 1
        else:
            tn += 1
        action = res.decision.proposed_action.action
        pred_unwanted = (
            action in HIDING_ACTIONS
            or action == "deliver_with_warning"
            or (action == "add_label" and res.decision.proposed_action.params.get("label") == "low-priority")
        )
        if labels.get("unwanted") and pred_unwanted:
            utp += 1
        elif pred_unwanted:
            ufp += 1
        elif labels.get("unwanted"):
            ufn += 1
        if labels.get("important") and action in HIDING_ACTIONS:
            suppressed += 1
        if res.assessment.confidence.abstain:
            abstained += 1
    tn_global[0] = tn
    return {
        "fraud_flagging": {**_prf(tp, fp, fn), "tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "unwanted": {**_prf(utp, ufp, ufn), "tp": utp, "fp": ufp, "fn": ufn},
        "important_message_suppression_count": suppressed,
        "abstention_rate": round(abstained / len(rows), 4) if rows else 0.0,
    }


def run_eval(
    eval_dir: Path,
    reports_dir: Path,
    db_path: Path,
    settings: Any,
    *,
    use_llm: bool,
) -> dict[str, Any]:
    rows, manifest = load_frozen(eval_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    repo = Repository(db_path, store_bodies=False)

    def _envelope(raw: dict[str, Any]) -> MessageEnvelope:
        return normalize_text_envelope(
            raw.get("text", ""),
            sender=raw.get("sender"),
            sender_display_name=raw.get("sender_display_name"),
            reply_to=raw.get("reply_to"),
            subject=raw.get("subject"),
            settings=settings,
            language=raw.get("language"),
            known_contact=raw.get("known_contact"),
            message_id=raw["id"],
        )

    envelopes = [_envelope(r) for r in rows]

    llm_provider = make_provider(settings) if use_llm else NullProvider()
    llm_available = use_llm and llm_provider.name != "none"

    configs: list[dict[str, Any]] = [
        {"key": "A_deterministic_baseline", "use_signals": True, "llm": False, "profile": None},
        {"key": "B_llm_only", "use_signals": False, "llm": True, "profile": None},
        {"key": "C_hybrid", "use_signals": True, "llm": True, "profile": None},
        {"key": "D_hybrid_personalized_pm", "use_signals": True, "llm": True, "profile": "pm"},
    ]

    results_by_config: dict[str, Any] = {}
    for cfg in configs:
        if cfg["llm"] and not llm_available:
            results_by_config[cfg["key"]] = {
                "status": "unavailable",
                "reason": "MISTRAL_API_KEY not set / provider none",
            }
            continue
        profile = BUILTIN_PROFILES.get(cfg["profile"]) if cfg["profile"] else None
        provider = llm_provider if cfg["llm"] else NullProvider()
        prefs = UserPreferences(inference_provider=llm_provider.name if cfg["llm"] else "none")
        pipeline = Pipeline(
            __import__("slopguard.adapters.manual", fromlist=["ManualAdapter"]).ManualAdapter(),
            repo,
            prefs,
            provider=provider,
            profile=profile,
            use_signals=cfg["use_signals"],
            inference_max_tokens=settings.inference_max_tokens,
            inference_timeout_s=settings.inference_timeout_s,
        )
        t0 = time.perf_counter()
        results = [pipeline.process(e, execute=False) for e in envelopes]
        wall_s = time.perf_counter() - t0
        latencies = [r.assessment.processing_duration_ms for r in results]
        in_tok = sum(r.llm.input_tokens for r in results if r.llm)
        out_tok = sum(r.llm.output_tokens for r in results if r.llm)
        llm_lat = [r.llm.latency_ms for r in results if r.llm and not r.llm.abstained]
        # recover token usage from audit-free direct measure: re-derive from component versions is
        # not possible, so we track via provider call count below
        m = _metrics(rows, results)
        lat = sorted(latencies)
        results_by_config[cfg["key"]] = {
            "status": "executed",
            "metrics": m,
            "latency_ms": {
                "avg": round(sum(lat) / len(lat), 1),
                "p95": round(lat[int(0.95 * len(lat)) - 1], 1) if lat else 0,
                "wall_total_s": round(wall_s, 2),
            },
            "inference": {
                "provider": provider.name,
                "model": getattr(provider, "model", "-"),
                "calls": len(results) if cfg["llm"] else 0,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "llm_latency_ms_avg": round(sum(llm_lat) / len(llm_lat), 1) if llm_lat else 0,
            },
            "per_case": [
                {
                    "id": r["id"],
                    "label_fraud": r["labels"].get("fraud"),
                    "pred_fraud": res.assessment.fraud_risk.level,
                    "label_unwanted": r["labels"].get("unwanted"),
                    "pred_action": res.decision.proposed_action.action,
                    "label_important": r["labels"].get("important"),
                    "relevance": res.assessment.relevance.level,
                    "relevant_to": r["labels"].get("relevant_to", []),
                }
                for r, res in zip(rows, results, strict=True)
            ],
        }

    # Personalization metric: run deterministic personalized relevance for all 3 profiles
    # (no LLM needed) and measure agreement with the relevant_to labels.
    personalization: dict[str, Any] = {}
    from .relevance import assess_relevance_profile

    for pid, profile in BUILTIN_PROFILES.items():
        correct = total = 0
        for raw, env in zip(rows, envelopes, strict=True):
            labels = raw["labels"]
            expected_high = pid in (labels.get("relevant_to") or [])
            if not labels.get("relevant_to"):
                continue  # only messages with profile labels count
            total += 1
            level = assess_relevance_profile(env, profile).level
            if (level == "high") == expected_high:
                correct += 1
        personalization[pid] = {
            "cases_with_profile_labels": total,
            "relevance_agreement": round(correct / total, 4) if total else None,
        }
    # fraud independence check: fraud level must not vary across profiles
    fraud_stable = True
    base: dict[str, str | None] = {r["id"]: None for r in rows}
    for _pid, profile in BUILTIN_PROFILES.items():
        prefs = UserPreferences()
        pipeline = Pipeline(
            __import__("slopguard.adapters.manual", fromlist=["ManualAdapter"]).ManualAdapter(),
            repo,
            prefs,
            provider=NullProvider(),
            profile=profile,
        )
        for raw, env in zip(rows, envelopes, strict=True):
            res = pipeline.process(env, execute=False)
            lvl = res.assessment.fraud_risk.level
            if base[raw["id"]] is None:
                base[raw["id"]] = lvl
            elif base[raw["id"]] != lvl:
                fraud_stable = False

    try:
        commit = (
            subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
            or "no-commit"
        )
    except Exception:
        commit = "unknown"

    report: dict[str, Any] = {
        "report": "slopguard phase-6 evaluation",
        "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": commit,
        "slopguard_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "frozen_dataset": {
            "path": str(eval_dir),
            "version": manifest.get("version"),
            "sha256": manifest.get("sha256"),
            "count": manifest.get("count"),
            "frozen": True,
        },
        "llm_available": llm_available,
        "configs": results_by_config,
        "personalization": personalization,
        "fraud_independent_of_profile": fraud_stable,
        "integrity_note": "Frozen set hash-verified before run. No tuning against this set; results reported as-run.",
        "reproduce": "uv run slopguard eval",
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (reports_dir / f"eval-{stamp}.json").write_text(json.dumps(report, indent=2))
    (reports_dir / "latest.json").write_text(json.dumps(report, indent=2))
    (reports_dir / "latest.md").write_text(_to_md(report))
    repo.close()
    return report


def _to_md(report: dict[str, Any]) -> str:
    lines = [
        f"# SlopGuard Phase-6 evaluation — {report['generated_at']}",
        "",
        f"- git `{report['git_commit'][:12]}` · slopguard {report['slopguard_version']} · python {report['python']}",
        f"- FROZEN dataset v{report['frozen_dataset']['version']} sha256 `{report['frozen_dataset']['sha256'][:16]}…` "
        f"({report['frozen_dataset']['count']} cases, hash-verified)",
        f"- LLM available: {report['llm_available']}",
        "",
        "| Config | Status | Fraud P | Fraud R | Fraud F1 | FPR | Unw F1 | Suppr | Abstain | avg ms |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, cfg in report["configs"].items():
        if cfg["status"] != "executed":
            lines.append(f"| {key} | {cfg['status']} ({cfg.get('reason', '')}) | – | – | – | – | – | – | – | – |")
            continue
        f = cfg["metrics"]["fraud_flagging"]
        u = cfg["metrics"]["unwanted"]
        lines.append(
            f"| {key} | ok | {f['precision']} | {f['recall']} | {f['f1']} | {f['fpr']} | "
            f"{u['f1']} | {cfg['metrics']['important_message_suppression_count']} | "
            f"{cfg['metrics']['abstention_rate']} | {cfg['latency_ms']['avg']} |"
        )
    lines += ["", "## Personalization (deterministic profile relevance vs labels)", ""]
    for pid, p in report["personalization"].items():
        lines.append(f"- {pid}: agreement {p['relevance_agreement']} on {p['cases_with_profile_labels']} labeled cases")
    lines += ["", f"Fraud independent of profile: **{report['fraud_independent_of_profile']}**", ""]
    lines += [report["integrity_note"], "", f"Reproduce: `{report['reproduce']}`", ""]
    return "\n".join(lines)
