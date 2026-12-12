"""SlopGuard CLI.

Subcommands: analyze, scan, serve, benchmark, feedback, stats, capabilities.
Everything runs locally; observe-only mode and the kill switch are on by default.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from . import __version__
from .adapters.manual import ManualAdapter, normalize_text_envelope
from .adapters.mock import MockInboxAdapter
from .benchmark import latest_report, run_benchmark
from .config import Settings
from .models import FeedbackKind, ProtectionMode, UserFeedback, UserPreferences, utcnow
from .pipeline import Pipeline, ProcessResult
from .storage import Repository


def _load_prefs(repo: Repository, settings: Settings) -> UserPreferences:
    prefs = repo.load_preferences()
    if prefs is not None:
        return prefs
    return UserPreferences(
        protection_mode=ProtectionMode(settings.protection_mode),
        automation_kill_switch=settings.kill_switch,
        store_message_bodies=settings.store_message_bodies,
        retention_days=settings.retention_days,
        inference_provider=settings.inference_provider,
    )


def _print_result(result: ProcessResult, verbose: bool = False) -> None:
    a = result.assessment
    d = result.decision
    print(f"message:   {result.envelope.message_id}")
    print(f"fraud:     {a.fraud_risk.level}  (signals: {', '.join(a.fraud_risk.contributing_signals) or 'none'})")
    print(f"quality:   {a.quality.classification}")
    print(f"relevance: {a.relevance.level}")
    print(f"importance:{a.importance.category}")
    print(f"origin:    {a.origin.classification}")
    print(f"action:    {d.proposed_action.action} (approval_required={d.approval_required}, reversible={d.reversible})")
    print(f"reasons:   {'; '.join(d.reason_codes)}")
    if result.receipt is not None:
        print(f"receipt:   {result.receipt.status.value} - {result.receipt.reason}")
    if verbose:
        print(f"assessment_id: {a.assessment_id}  decision_id: {d.decision_id}")
        for s in a.signals:
            print(f"  signal {s.signal_id} [{s.severity}] {s.description}")
        for step in a.recommended_verification_steps:
            print(f"  verify: {step}")


def cmd_analyze(args: argparse.Namespace, settings: Settings) -> int:
    repo = Repository(
        settings.db_path,
        store_bodies=settings.store_message_bodies,
        retention_days=settings.retention_days,
    )
    prefs = _load_prefs(repo, settings)
    adapter = ManualAdapter()
    pipeline = Pipeline(adapter, repo, prefs)
    text = args.text if args.text is not None else sys.stdin.read()
    try:
        envelope = normalize_text_envelope(
            text,
            sender=args.sender,
            subject=args.subject,
            settings=settings,
            language=args.language,
            known_contact=True if args.known_contact else None,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = pipeline.process(envelope, execute=True)
    _print_result(result, verbose=args.verbose)
    repo.close()
    return 0


def cmd_scan(args: argparse.Namespace, settings: Settings) -> int:
    repo = Repository(
        settings.db_path,
        store_bodies=settings.store_message_bodies,
        retention_days=settings.retention_days,
    )
    prefs = _load_prefs(repo, settings)
    adapter = MockInboxAdapter(settings.mock_inbox_path)
    pipeline = Pipeline(adapter, repo, prefs)
    envelopes = adapter.fetch_messages(limit=args.limit)
    results = pipeline.process_batch(envelopes, execute=True)
    print(f"scanned {len(results)} synthetic mock messages (adapter: mock, mode: {prefs.protection_mode.value})")
    for r in results:
        _print_result(r)
        print("-" * 60)
    repo.close()
    return 0


def cmd_serve(args: argparse.Namespace, settings: Settings) -> int:
    import uvicorn

    from .api import create_app

    app = create_app(settings)
    uvicorn.run(
        app,
        host=args.host or settings.server_host,
        port=args.port or settings.server_port,
        log_level="warning",
    )
    return 0


def cmd_benchmark(args: argparse.Namespace, settings: Settings) -> int:
    db_path = Path(args.db) if args.db else settings.db_path.parent / "benchmark.db"
    report = run_benchmark(
        settings.benchmark_fixtures,
        settings.benchmark_manifest,
        settings.benchmark_reports_dir,
        db_path,
    )
    m = report["metrics"]
    f = m["fraud_flagging_high_critical"]
    u = m["unwanted_filtering"]
    print(f"benchmark on {m['total_cases']} synthetic fixtures (dataset sha256 {report['dataset']['sha256'][:12]}…)")
    print(f"fraud flagging:   P={f['precision']} R={f['recall']} F1={f['f1']} (tp={f['tp']} fp={f['fp']} fn={f['fn']})")
    print(f"unwanted filter:  P={u['precision']} R={u['recall']} F1={u['f1']} (tp={u['tp']} fp={u['fp']} fn={u['fn']})")
    print(f"abstention rate:  {m['abstention_rate']}")
    print(f"important suppressed: {m['important_message_suppression_count']} (must be 0)")
    print(f"report: {report['_report_files']['markdown']}")
    return 0


def cmd_feedback(args: argparse.Namespace, settings: Settings) -> int:
    repo = Repository(settings.db_path)
    fb = UserFeedback(
        feedback_id=f"fb-{uuid.uuid4().hex[:12]}",
        message_id=args.message_id,
        kind=FeedbackKind(args.kind),
        note=args.note,
        created_at=utcnow(),
    )
    repo.save_feedback(fb)
    print(f"feedback recorded: {fb.kind.value} on {fb.message_id}")
    repo.close()
    return 0


def cmd_stats(args: argparse.Namespace, settings: Settings) -> int:
    repo = Repository(settings.db_path)
    print(json.dumps(repo.stats(), indent=2))
    repo.close()
    return 0


def cmd_capabilities(args: argparse.Namespace, settings: Settings) -> int:
    adapters = [ManualAdapter(), MockInboxAdapter(settings.mock_inbox_path)]
    for a in adapters:
        caps = a.describe_capabilities()
        print(f"{caps.provider} ({caps.channel}): {', '.join(caps.capabilities)}")
    return 0


def cmd_evaluation(args: argparse.Namespace, settings: Settings) -> int:
    report = latest_report(settings.benchmark_reports_dir)
    if report is None:
        print("no benchmark report yet; run: slopguard benchmark", file=sys.stderr)
        return 1
    print(json.dumps(report["metrics"], indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slopguard",
        description="SlopGuard — local-first communication firewall (v0.1 observe-only MVP)",
    )
    p.add_argument("--version", action="version", version=f"slopguard {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="analyze manually pasted text")
    a.add_argument("--text", help="message text (or pipe via stdin)")
    a.add_argument("--sender")
    a.add_argument("--subject")
    a.add_argument("--language")
    a.add_argument("--known-contact", action="store_true")
    a.add_argument("-v", "--verbose", action="store_true")
    a.set_defaults(func=cmd_analyze)

    s = sub.add_parser("scan", help="scan the synthetic mock inbox")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=cmd_scan)

    sv = sub.add_parser("serve", help="start the local web UI + API")
    sv.add_argument("--host")
    sv.add_argument("--port", type=int)
    sv.set_defaults(func=cmd_serve)

    b = sub.add_parser("benchmark", help="run the reproducible benchmark on synthetic fixtures")
    b.add_argument("--db", help="scratch db path for the benchmark run")
    b.set_defaults(func=cmd_benchmark)

    f = sub.add_parser("feedback", help="record feedback on a message")
    f.add_argument("message_id")
    f.add_argument("kind", choices=[k.value for k in FeedbackKind])
    f.add_argument("--note")
    f.set_defaults(func=cmd_feedback)

    st = sub.add_parser("stats", help="show local database statistics")
    st.set_defaults(func=cmd_stats)

    c = sub.add_parser("capabilities", help="show adapter capability discovery")
    c.set_defaults(func=cmd_capabilities)

    e = sub.add_parser("evaluation", help="print the latest benchmark metrics")
    e.set_defaults(func=cmd_evaluation)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    return int(args.func(args, settings))


if __name__ == "__main__":
    raise SystemExit(main())
