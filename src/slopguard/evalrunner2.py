"""Phase 3 evaluation runner — large dataset, 5 configs, full metric set.

Dataset: benchmarks/big/{dev,test}.jsonl (synthetic, seeded, manifests hash-pinned).
LLM configs run on the frozen TEST split only; deterministic configs on both.
Configs:
  1 det_baseline          signals only
  2 llm_only              LLM only (signals off)
  3 hybrid_always         signals + LLM always
  4 personalized_hybrid   signals + LLM always + pm profile
  5 adaptive_personalized signals + adaptive routing + LLM + pm profile
Metrics: fraud P/R/F1/FPR at high/critical AND at moderate+; unwanted P/R/F1;
ranking quality (Spearman vs label-derived ideal); consequential classification
errors; personalization agreement (profile-specific cases); abstention; latency;
tokens + cost (official Mistral prices); LLM stability on a 30-case subset x3 repeats.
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
from .adapters.manual import ManualAdapter, normalize_text_envelope
from .inference import InferenceProvider, NullProvider, make_provider
from .models import MessageEnvelope, UserPreferences
from .pipeline import Pipeline
from .policy import HIDING_ACTIONS
from .profiles import BUILTIN_PROFILES, RelevanceProfile
from .relevance import assess_relevance_profile
from .storage import Repository

# Official Mistral pricing, mistral.ai/pricing/api retrieved 2026-12-12 (Small family)
PRICE_IN_PER_M = 0.15
PRICE_OUT_PER_M = 0.60

FRAUD_ORDER = ["no_identified_risk_indicators", "low", "moderate", "high", "critical", "insufficient_information"]
IMP_ORDER = ["ordinary", "unknown", "potentially_important", "consequential"]
REL_ORDER = ["low", "unknown", "medium", "high"]
# Dataset labels use "none" where the assessment enum uses "no_identified_risk_indicators".
LABEL_FRANK = {"none": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4, "insufficient_information": 4}
FRAUD_HC = {"high", "critical"}
FRAUD_MOD_PLUS = {"moderate", "high", "critical"}


def load_split(big_dir: Path, split: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manifest = json.loads((big_dir / f"{split}.manifest.json").read_text())
    f = big_dir / manifest["file"]
    if hashlib.sha256(f.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError(f"{split} split integrity FAILED")
    rows = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    assert len(rows) == manifest["count"]
    return rows, manifest


def _idx(order: list[str], val: str) -> int:
    """Rank lookup; unknown values rank highest so they are never silently dropped."""
    try:
        return order.index(val)
    except ValueError:
        return len(order)


def _envelope(raw: dict[str, Any], settings: Any) -> MessageEnvelope:
    return normalize_text_envelope(
        raw["text"],
        sender=raw.get("sender"),
        subject=raw.get("subject"),
        settings=settings,
        language=raw.get("language"),
        known_contact=raw.get("known_contact"),
        message_id=raw["id"],
    )


def _spearman(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0

    def ranks(v: list[float]) -> list[float]:
        idx = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[idx[k]] = avg
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 0.0


def _metrics(rows: list[dict], results: list[Any]) -> dict[str, Any]:
    def fraud_counts(threshold: set[str]) -> dict[str, float]:
        tp = fp = fn = tn = 0
        for raw, res in zip(rows, results, strict=True):
            lf = raw["labels"].get("fraud", "none") in threshold
            pf = res.assessment.fraud_risk.level in threshold
            tp += lf and pf
            fp += pf and not lf
            fn += lf and not pf
            tn += (not lf) and (not pf)
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        return {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "fpr": round(fp / (fp + tn), 4) if fp + tn else 0.0,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
        }

    utp = ufp = ufn = 0
    suppressed = 0
    abstained = 0
    missed_consequential = 0
    false_consequential = 0
    pred_scores: list[float] = []
    ideal_scores: list[float] = []
    for raw, res in zip(rows, results, strict=True):
        labels = raw["labels"]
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
        imp = res.assessment.importance.category
        if labels.get("important") and imp not in ("consequential", "potentially_important"):
            missed_consequential += 1
        if not labels.get("important") and imp == "consequential":
            false_consequential += 1
        a = res.assessment
        pred_scores.append(
            _idx(FRAUD_ORDER, a.fraud_risk.level)
            + 2 * _idx(IMP_ORDER, a.importance.category)
            + _idx(REL_ORDER, a.relevance.level)
        )
        ideal_scores.append(
            LABEL_FRANK.get(labels.get("fraud", "none"), 0)
            + 2 * (2 if labels.get("important") else 0)
            + (0 if labels.get("unwanted") else 1)
        )
    p = utp / (utp + ufp) if utp + ufp else 0.0
    r = utp / (utp + ufn) if utp + ufn else 0.0
    uf1 = 2 * p * r / (p + r) if p + r else 0.0
    return {
        "fraud_high_critical": fraud_counts(FRAUD_HC),
        "fraud_moderate_plus": fraud_counts(FRAUD_MOD_PLUS),
        "unwanted": {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(uf1, 4),
            "tp": utp,
            "fp": ufp,
            "fn": ufn,
        },
        "important_message_suppression_count": suppressed,
        "consequential_missed": missed_consequential,
        "consequential_false_alarms": false_consequential,
        "abstention_rate": round(abstained / len(rows), 4),
        "ranking_spearman_vs_ideal": round(_spearman(pred_scores, ideal_scores), 4),
    }


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def _metrics2(rows: list[dict], cfg_res: dict, det_res: dict | None) -> dict:
    """Extended metrics: per-category breakdown, Wilson CIs, paired diff vs det baseline.

    Independent of _metrics(): recomputed from per_case rows so the two can be
    cross-checked (scripts/verify_metrics.py does exactly that).
    """
    per_case = cfg_res["per_case"]
    hc = {"high", "critical"}
    mod_plus = {"moderate", "high", "critical"}

    def counts(threshold: set[str]) -> dict:
        tp = fp = fn = tn = 0
        for pc in per_case:
            lab = pc["label_fraud"] in threshold
            pred = pc["pred_fraud"] in threshold
            tp += lab and pred
            fp += pred and not lab
            fn += lab and not pred
            tn += (not lab) and (not pred)
        return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}

    fhc = counts(hc)
    fmp = counts(mod_plus)
    prec = fhc["tp"] / (fhc["tp"] + fhc["fp"]) if fhc["tp"] + fhc["fp"] else 0.0
    rec = fhc["tp"] / (fhc["tp"] + fhc["fn"]) if fhc["tp"] + fhc["fn"] else 0.0

    # per-category fraud_hc
    cats: dict[str, dict] = {}
    for raw, pc in zip(rows, per_case, strict=True):
        cat = raw["labels"].get("category", "unknown")
        c = cats.setdefault(cat, {"n": 0, "pos": 0, "tp": 0, "fp": 0, "fn": 0})
        c["n"] += 1
        lab = pc["label_fraud"] in hc
        pred = pc["pred_fraud"] in hc
        c["pos"] += lab
        c["tp"] += lab and pred
        c["fp"] += pred and not lab
        c["fn"] += lab and not pred
    per_category = {
        cat: {
            "n": c["n"],
            "positives": c["pos"],
            "recall": round(c["tp"] / (c["tp"] + c["fn"]), 4) if c["tp"] + c["fn"] else None,
            "precision": round(c["tp"] / (c["tp"] + c["fp"]), 4) if c["tp"] + c["fp"] else None,
        }
        for cat, c in sorted(cats.items())
    }

    # paired diff vs det baseline (McNemar table on high/critical fraud)
    paired = None
    if det_res and det_res.get("status") == "executed":
        det_pc = {pc["id"]: pc for pc in det_res["per_case"]}
        b = det_pc  # baseline
        both = only_cfg = only_det = neither = 0
        for pc in per_case:
            pred = pc["pred_fraud"] in hc
            lab = pc["label_fraud"] in hc
            base_pred = b[pc["id"]]["pred_fraud"] in hc
            if pred and lab and base_pred:
                both += 1
            elif pred and lab and not base_pred:
                only_cfg += 1
            elif base_pred and lab and not pred:
                only_det += 1
            elif not lab:
                neither += 1
        paired = {
            "both_detect": both,
            "only_this_config_detects": only_cfg,
            "only_det_detects": only_det,
            "neither_detects_nonfraud": neither,
            "note": "paired per-case comparison on high/critical fraud labels vs 1_det_baseline",
        }

    return {
        "fraud_hc_counts": fhc,
        "fraud_hc_precision_ci95": _wilson(fhc["tp"], fhc["tp"] + fhc["fp"]),
        "fraud_hc_recall_ci95": _wilson(fhc["tp"], fhc["tp"] + fhc["fn"]),
        "fraud_hc_precision": round(prec, 4),
        "fraud_hc_recall": round(rec, 4),
        "fraud_mod_plus_counts": fmp,
        "per_category": per_category,
        "paired_vs_det": paired,
    }


def run_eval2(
    big_dir: Path,
    reports_dir: Path,
    db_path: Path,
    settings: Any,
    *,
    use_llm: bool,
    stability_cases: int = 30,
    stability_repeats: int = 3,
) -> dict[str, Any]:
    if (big_dir / "challenge.manifest.json").exists():
        # challenge set: single frozen split, no dev sanity split
        test_rows, test_manifest = load_split(big_dir, "challenge")
        dev_rows, dev_manifest = test_rows, test_manifest
    else:
        dev_rows, dev_manifest = load_split(big_dir, "dev")
        test_rows, test_manifest = load_split(big_dir, "test")
    ext_path = big_dir / "dev_ext.manifest.json"
    dev_ext_rows: list[dict[str, Any]] = []
    if ext_path.exists() and (big_dir / "challenge.manifest.json").exists() is False:
        dev_ext_rows, _dev_ext_manifest = load_split(big_dir, "dev_ext")
    dev_rows = dev_rows + dev_ext_rows
    reports_dir.mkdir(parents=True, exist_ok=True)
    repo = Repository(db_path, store_bodies=False)
    envelopes_test = [_envelope(r, settings) for r in test_rows]
    envelopes_dev = [_envelope(r, settings) for r in dev_rows]

    llm_provider = make_provider(settings) if use_llm else NullProvider()
    llm_available = use_llm and llm_provider.name != "none"

    configs: list[dict[str, Any]] = [
        {"key": "1_det_baseline", "signals": True, "llm": False, "routing": "never", "profile": None},
        {"key": "2_llm_only", "signals": False, "llm": True, "routing": "always", "profile": None},
        {"key": "3_hybrid_always", "signals": True, "llm": True, "routing": "always", "profile": None},
        {"key": "4_personalized_hybrid", "signals": True, "llm": True, "routing": "always", "profile": "pm"},
        {"key": "5_adaptive_personalized", "signals": True, "llm": True, "routing": "adaptive", "profile": "pm"},
    ]

    results_by_config: dict[str, Any] = {}
    for cfg in configs:
        if cfg["llm"] and not llm_available:
            results_by_config[cfg["key"]] = {"status": "unavailable", "reason": "no LLM provider/key"}
            continue
        profile = BUILTIN_PROFILES.get(cfg["profile"]) if cfg["profile"] else None
        provider = llm_provider if cfg["llm"] else NullProvider()
        prefs = UserPreferences(inference_provider=provider.name if cfg["llm"] else "none")

        def make_pipeline(
            _cfg: dict = cfg,
            _prefs: UserPreferences = prefs,
            _provider: InferenceProvider | None = provider,
            _profile: RelevanceProfile | None = profile,
        ) -> Pipeline:
            s = settings
            s.inference_routing = _cfg["routing"]
            return Pipeline(
                ManualAdapter(),
                repo,
                _prefs,
                provider=_provider,
                profile=_profile,
                use_signals=_cfg["signals"],
                settings=s,
                inference_max_tokens=settings.inference_max_tokens,
                inference_timeout_s=settings.inference_timeout_s,
            )

        t0 = time.perf_counter()
        results = [make_pipeline().process(e, execute=False) for e in envelopes_test]
        wall = time.perf_counter() - t0
        lat = sorted(r.assessment.processing_duration_ms for r in results)
        in_tok = sum(r.llm.input_tokens for r in results if r.llm)
        out_tok = sum(r.llm.output_tokens for r in results if r.llm)
        llm_lat = [r.llm.latency_ms for r in results if r.llm and not r.llm.abstained]
        routed = sum(1 for r in results if r.assessment.llm_routing and r.assessment.llm_routing.get("route_to_llm"))
        results_by_config[cfg["key"]] = {
            "status": "executed",
            "metrics": _metrics(test_rows, results),
            "llm_calls": sum(1 for r in results if r.llm and not r.llm.abstained),
            "llm_abstained": sum(1 for r in results if r.llm and r.llm.abstained),
            "llm_routed": routed,
            "latency_ms": {
                "avg": round(sum(lat) / len(lat), 2),
                "p95": round(lat[int(0.95 * len(lat)) - 1], 2),
                "wall_s": round(wall, 1),
            },
            "tokens": {
                "input": in_tok,
                "output": out_tok,
                "cost_usd": round(in_tok / 1e6 * PRICE_IN_PER_M + out_tok / 1e6 * PRICE_OUT_PER_M, 6),
            },
            "llm_latency_ms_avg": round(sum(llm_lat) / len(llm_lat), 1) if llm_lat else 0,
            "per_case": [
                {
                    "id": r["id"],
                    "label_fraud": r["labels"].get("fraud"),
                    "pred_fraud": res.assessment.fraud_risk.level,
                    "label_unwanted": r["labels"].get("unwanted"),
                    "pred_action": res.decision.proposed_action.action,
                    "label_important": r["labels"].get("important"),
                    "importance": res.assessment.importance.category,
                    "relevance": res.assessment.relevance.level,
                    "routed": bool(res.assessment.llm_routing and res.assessment.llm_routing.get("route_to_llm")),
                }
                for r, res in zip(test_rows, results, strict=True)
            ],
        }

    # extended metrics: per-category, confidence intervals, paired diffs vs det baseline
    det_results = results_by_config.get("1_det_baseline")
    for _key, cfg_res in results_by_config.items():
        if cfg_res.get("status") != "executed":
            continue
        cfg_res["metrics2"] = _metrics2(test_rows, cfg_res, det_results)

    # deterministic sanity on dev split
    prefs = UserPreferences()
    s = settings
    s.inference_routing = "never"
    det = Pipeline(ManualAdapter(), repo, prefs, provider=NullProvider(), use_signals=True, settings=s)
    dev_results = [det.process(e, execute=False) for e in envelopes_dev]
    dev_metrics = _metrics(dev_rows, dev_results)

    # personalization agreement (restricted to profile-specific labels) — deterministic, all profiles
    from .signals import run_signals as _run_signals

    personalization = {}
    for pid, profile in BUILTIN_PROFILES.items():
        correct = total = 0
        for raw, env in zip(test_rows, envelopes_test, strict=True):
            rt = raw["labels"].get("relevant_to") or []
            if not rt or len(rt) == 3:
                continue
            total += 1
            from .relevance import is_generic_outreach as _igo

            sigs = _run_signals(env)
            outreach = _igo(sigs)
            level = assess_relevance_profile(env, profile, outreach=outreach).level
            if (level == "high") == (pid in rt):
                correct += 1
        personalization[pid] = {"cases": total, "agreement": round(correct / total, 4) if total else None}

    # stability: repeat llm_only on a subset
    stability = None
    if llm_available:
        subset = test_rows[:stability_cases]
        envs = envelopes_test[:stability_cases]
        runs: list[list[str]] = []
        tok_ins: list[int] = []
        abstained_calls = 0
        for _ in range(stability_repeats):
            prefs = UserPreferences(inference_provider=llm_provider.name)
            s.inference_routing = "always"
            p = Pipeline(
                ManualAdapter(),
                repo,
                prefs,
                provider=llm_provider,
                use_signals=False,
                settings=s,
                inference_max_tokens=settings.inference_max_tokens,
                inference_timeout_s=settings.inference_timeout_s,
            )
            res = [p.process(e, execute=False) for e in envs]
            runs.append([r.assessment.fraud_risk.level for r in res])
            tok_ins.append(sum(r.llm.input_tokens for r in res if r.llm))
            abstained_calls += sum(1 for r in res if r.llm and r.llm.abstained)
        n = len(subset)
        agree = sum(1 for i in range(n) if runs[0][i] == runs[1][i] == runs[2][i]) / n
        mean_tok = sum(tok_ins) / len(tok_ins)
        var_tok = (sum((t - mean_tok) ** 2 for t in tok_ins) / len(tok_ins)) ** 0.5
        # identify unstable decisions: cases whose level differs across runs
        unstable = [
            {"id": subset[i]["id"], "levels": [r[i] for r in runs]} for i in range(n) if len({r[i] for r in runs}) > 1
        ]
        stability = {
            "subset_cases": n,
            "repeats": stability_repeats,
            "fraud_level_agreement_across_repeats": round(agree, 4),
            "unstable_cases": unstable,
            "input_tokens_mean": round(mean_tok, 1),
            "input_tokens_std": round(var_tok, 1),
            "abstained_calls": abstained_calls,
            "note": "agreement covers final fraud levels incl. abstention fallbacks",
        }

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()
    except Exception:
        commit = "unknown"

    report = {
        "report": "slopguard phase-3 evaluation (large synthetic dataset)",
        "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": commit,
        "slopguard_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "dataset": {
            "dev": {"count": len(dev_rows), "sha256": dev_manifest["sha256"][:16]},
            "test": {"count": len(test_rows), "sha256": test_manifest["sha256"][:16], "frozen": True},
            "synthetic_annotations": True,
            "human_validated": False,
            "seed": dev_manifest.get("seed"),
        },
        "pricing": {
            "source": "https://mistral.ai/pricing/api (retrieved 2026-12-12)",
            "input_per_M": PRICE_IN_PER_M,
            "output_per_M": PRICE_OUT_PER_M,
        },
        "llm_available": llm_available,
        "configs": results_by_config,
        "dev_split_sanity_det": dev_metrics,
        "personalization": personalization,
        "stability": stability,
        "sample_size_note": f"test split n={len(test_rows)}, fraud positives (high/critical)="
        f"{sum(1 for r in test_rows if r['labels'].get('fraud') in ('high', 'critical'))}; "
        "one case swings F1 by several points — treat differences < ~0.05 as noise.",
        "reproduce": "SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2",
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (reports_dir / f"eval2-{stamp}.json").write_text(json.dumps(report, indent=2))
    (reports_dir / "latest.json").write_text(json.dumps(report, indent=2))
    (reports_dir / "latest.md").write_text(_to_md(report))
    repo.close()
    return report


def _to_md(report: dict[str, Any]) -> str:
    lines = [
        f"# Phase-3 evaluation — {report['generated_at']}",
        "",
        f"- git `{report['git_commit'][:12]}` · slopguard {report['slopguard_version']}",
        f"- dataset: {report['dataset']['dev']['count']} dev + "
        f"**{report['dataset']['test']['count']} frozen test** cases "
        f"(synthetic annotations, seed {report['dataset']['seed']}, no human validation claimed)",
        f"- pricing: ${report['pricing']['input_per_M']}/M in, ${report['pricing']['output_per_M']}/M out (mistral.ai)",
        "",
        "| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, cfg in report["configs"].items():
        if cfg["status"] != "executed":
            lines.append(f"| {key} | unavailable | | | | | | | | | | | | | |")
            continue
        f = cfg["metrics"]["fraud_high_critical"]
        fm = cfg["metrics"]["fraud_moderate_plus"]
        u = cfg["metrics"]["unwanted"]
        lines.append(
            f"| {key} | {f['precision']} | {f['recall']} | {f['f1']} | {f['fpr']} | {fm['recall']} | "
            f"{u['f1']} | {cfg['metrics']['important_message_suppression_count']} | "
            f"{cfg['metrics']['consequential_missed']} | {cfg['metrics']['abstention_rate']} | "
            f"{cfg['metrics']['ranking_spearman_vs_ideal']} | {cfg['llm_calls']} | "
            f"{cfg['tokens']['input']}/{cfg['tokens']['output']} | "
            f"${cfg['tokens']['cost_usd']} | {cfg['latency_ms']['avg']} |"
        )
    lines += ["", "## Personalization agreement (profile-specific cases, deterministic):"]
    for pid, p in report["personalization"].items():
        lines.append(f"- {pid}: {p['agreement']} on {p['cases']} cases")
    if report.get("stability"):
        s = report["stability"]
        lines += [
            "",
            "## LLM stability (subset x repeats):",
            f"- fraud-level agreement across {s['repeats']} runs: "
            f"{s['fraud_level_agreement_across_repeats']} on {s['subset_cases']} cases",
            f"- input tokens mean/std: {s['input_tokens_mean']} / {s['input_tokens_std']}",
        ]
    lines += ["", report["sample_size_note"], "", f"Reproduce: `{report['reproduce']}`", ""]
    return "\n".join(lines)
