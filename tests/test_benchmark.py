"""Benchmark runner reproducibility tests."""

from __future__ import annotations

from slopguard.benchmark import latest_report, run_benchmark


def test_benchmark_reproducible_metrics(settings, tmp_path) -> None:
    r1 = run_benchmark(settings.benchmark_fixtures, settings.benchmark_manifest, tmp_path / "r", tmp_path / "b1.db")
    r2 = run_benchmark(settings.benchmark_fixtures, settings.benchmark_manifest, tmp_path / "r", tmp_path / "b2.db")
    assert r1["metrics"] == r2["metrics"]  # deterministic on fixed fixtures
    assert r1["dataset"]["count"] == 30
    assert "fraud_flagging_high_critical" in r1["metrics"]
    assert r1["config"]["baselines"]["C_llm_assessment"].startswith("unavailable")
    assert r1["metrics"]["important_message_suppression_count"] == 0
    # report files written
    latest = latest_report(tmp_path / "r")
    assert latest is not None
    md = (tmp_path / "r" / "latest.md").read_text()
    assert "benchmark report" in md
    assert "sha256" in md
