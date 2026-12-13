"""Independent reference check of eval2 metrics.

Recomputes confusion matrices and aggregate metrics from the per_case rows in a
report JSON using straightforward independent logic (no shared code with
evalrunner2._metrics), then compares against BOTH the runner's `metrics` and
`metrics2` sections. Exits non-zero on any mismatch.

Usage:
    uv run python scripts/verify_metrics.py [path/to/report.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "benchmarks" / "big" / "reports" / "latest.json"
HC = {"high", "critical"}
MOD_PLUS = {"moderate", "high", "critical"}
HIDING = {"archive", "move_to_low_priority", "mark_read", "quarantine"}


def confusion(per_case: list[dict], threshold: set[str]) -> tuple[int, int, int, int]:
    tp = fp = fn = tn = 0
    for pc in per_case:
        lab = pc["label_fraud"] in threshold
        pred = pc["pred_fraud"] in threshold
        if lab and pred:
            tp += 1
        elif pred and not lab:
            fp += 1
        elif lab and not pred:
            fn += 1
        else:
            tn += 1
    return tp, fp, fn, tn


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 4), round(r, 4), round(f1, 4)


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    report = json.loads(path.read_text())
    failures: list[str] = []

    for key, cfg in report["configs"].items():
        if cfg.get("status") != "executed":
            continue
        per_case = cfg["per_case"]
        tp, fp, fn, tn = confusion(per_case, HC)
        p, r, f1 = prf(tp, fp, fn)
        fpr = round(fp / (fp + tn), 4) if fp + tn else 0.0
        m = cfg["metrics"]["fraud_high_critical"]
        for name, got, want in (
            ("tp", m["tp"], tp),
            ("fp", m["fp"], fp),
            ("fn", m["fn"], fn),
            ("tn", m["tn"], tn),
            ("precision", m["precision"], p),
            ("recall", m["recall"], r),
            ("f1", m["f1"], f1),
            ("fpr", m["fpr"], fpr),
        ):
            if got != want:
                failures.append(f"{key}: metrics.fraud_high_critical.{name}: report={got} reference={want}")
        # metrics2 cross-check
        m2 = cfg.get("metrics2", {})
        if m2:
            c = m2["fraud_hc_counts"]
            if (c["tp"], c["fp"], c["fn"], c["tn"]) != (tp, fp, fn, tn):
                failures.append(f"{key}: metrics2 fraud_hc_counts mismatch")
            if m2["fraud_hc_precision"] != p or m2["fraud_hc_recall"] != r:
                failures.append(f"{key}: metrics2 precision/recall mismatch")
        # unwanted F1 reference
        utp = ufp = ufn = 0
        for pc in per_case:
            pred_unw = (
                pc["pred_action"] in HIDING
                or pc["pred_action"] == "deliver_with_warning"
                or (pc["pred_action"] == "add_label")
            )
            if pc["label_unwanted"] and pred_unw:
                utp += 1
            elif pred_unw:
                ufp += 1
            elif pc["label_unwanted"]:
                ufn += 1
        _p, _r, uf1 = prf(utp, ufp, ufn)
        if cfg["metrics"]["unwanted"]["f1"] != uf1:
            failures.append(
                f"{key}: unwanted F1 report={cfg['metrics']['unwanted']['f1']} reference={uf1} "
                f"(note: runner treats add_label+low-priority param specially; counts may differ by design)"
            )

    if failures:
        print("MISMATCHES:")
        for f in failures:
            print(" -", f)
        return 1
    print(f"OK: all executed configs in {path.name} match the independent reference calculation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
