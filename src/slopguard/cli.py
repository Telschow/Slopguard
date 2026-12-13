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


def cmd_demo(args: argparse.Namespace, settings: Settings) -> int:
    """Deterministic demo: same synthetic messages scored under one profile."""
    import json as _json

    from .profiles import BUILTIN_PROFILES

    profile = BUILTIN_PROFILES.get(args.profile)
    if profile is None:
        print(f"unknown profile {args.profile!r}; choose from: {', '.join(BUILTIN_PROFILES)}", file=sys.stderr)
        return 2
    repo = Repository(settings.db_path)
    from .adapters.manual import ManualAdapter, normalize_text_envelope
    from .inference import NullProvider

    pipeline = Pipeline(ManualAdapter(), repo, UserPreferences(), provider=NullProvider(), profile=profile)
    demo_path = Path(__file__).resolve().parents[2] / "examples" / "demo_messages.jsonl"
    rows = [_json.loads(line) for line in demo_path.read_text().splitlines() if line.strip()]
    print(
        f"SYNTHETIC DEMO — {len(rows)} synthetic messages scored as: {profile.name} (deterministic, no LLM, no network)"
    )
    print(f"{'id':9s} {'relevance':9s} {'fraud':28s} {'importance':22s} {'action':20s} subject")
    for raw in rows:
        env = normalize_text_envelope(
            raw["text"],
            sender=raw.get("sender"),
            subject=raw.get("subject"),
            settings=settings,
            known_contact=raw.get("known_contact"),
        )
        r = pipeline.process(env, execute=False)
        print(
            f"{raw['id']:9s} {r.assessment.relevance.level:9s} {r.assessment.fraud_risk.level:28s} "
            f"{r.assessment.importance.category:22s} {r.decision.proposed_action.action:20s} {raw.get('subject', '')}"
        )
    repo.close()
    return 0


def cmd_gmail_auth(args: argparse.Namespace, settings: Settings) -> int:
    """Run the OAuth loopback flow ONCE. Requires --credentials and --authorize."""
    if not args.authorize:
        print(
            "Refusing to start OAuth: pass --authorize to explicitly authorize the "
            "read-only (gmail.readonly) consent flow.",
            file=sys.stderr,
        )
        return 2
    from pathlib import Path as _P

    from .adapters.gmail import KeyringTokenStore, run_oauth_flow

    cred = _P(args.credentials)
    if not cred.exists():
        print(f"credentials file not found: {cred}", file=sys.stderr)
        return 2
    print("Opening browser for Google consent (scope: gmail.readonly only)...")
    refresh = run_oauth_flow(cred, port=args.port)
    KeyringTokenStore().save(refresh)
    repo = Repository(settings.db_path)
    with repo._lock, repo._conn:
        repo._conn.execute("INSERT OR REPLACE INTO preferences (key, value) VALUES ('gmail_cred_stored', '1')")
    repo.audit("gmail_auth_completed", detail="scope=gmail.readonly token=keychain")
    repo.close()
    print("Refresh token stored in the OS keychain (never on disk). Done.")
    return 0


def cmd_gmail_sync(args: argparse.Namespace, settings: Settings) -> int:
    """Read-only incremental sync from Gmail. Requires prior gmail-auth and --credentials.

    Observe-only is mandatory: the gmail adapter declares no mutation capabilities.
    """
    from pathlib import Path as _P

    from .adapters.gmail import GmailAdapter

    if not args.authorize:
        print(
            "Refusing to access a live Gmail account: pass --authorize to explicitly authorize read-only access.",
            file=sys.stderr,
        )
        return 2
    cred = _P(args.credentials)
    if not cred.exists():
        print(f"credentials file not found: {cred}", file=sys.stderr)
        return 2
    repo = Repository(
        settings.db_path, store_bodies=settings.store_message_bodies, retention_days=settings.retention_days
    )
    prefs = _load_prefs(repo, settings)
    adapter = GmailAdapter(cred)
    pipeline = Pipeline(adapter, repo, prefs)

    # incremental sync via persisted historyId
    history_id = None
    row = None

    with repo._lock:
        row = repo._conn.execute("SELECT value FROM preferences WHERE key = 'gmail_history_id'").fetchone()
    history_id = row["value"] if row else None

    if history_id and not args.full:
        ids, new_history = adapter.list_history(history_id, max_results=args.max)
        print(f"incremental sync since historyId={history_id}: {len(ids)} changed messages")
    else:
        ids, new_history = adapter.list_message_ids(max_results=args.max)
        print(f"full list: {len(ids)} messages in inbox")

    seen, skipped = 0, 0
    for mid in ids:
        if repo.get_message(f"gmail-{mid}") is not None:
            skipped += 1  # dedup
            continue
        env = adapter.fetch_one(mid)
        pipeline.process(env, execute=True)  # executor: observe-only/kill-switch -> refused
        seen += 1
    if new_history:
        with repo._lock, repo._conn:
            repo._conn.execute(
                "INSERT OR REPLACE INTO preferences (key, value) VALUES ('gmail_history_id', ?)",
                (str(new_history),),
            )
    repo.audit("gmail_sync", detail=f"seen={seen} skipped_dup={skipped} history={new_history}")
    print(f"processed={seen} duplicates_skipped={skipped}")
    repo.close()
    return 0


def cmd_eval(args: argparse.Namespace, settings: Settings) -> int:
    """Phase-6 evaluation on the FROZEN held-out set (benchmarks/eval/)."""
    from .evalrunner import run_eval

    eval_dir = Path(__file__).resolve().parents[2] / "benchmarks" / "eval"
    reports_dir = eval_dir / "reports"
    db_path = Path(args.db) if args.db else settings.db_path.parent / "eval.db"
    use_llm = settings.inference_provider != "none"
    report = run_eval(eval_dir, reports_dir, db_path, settings, use_llm=use_llm)
    print(
        f"frozen eval: {report['frozen_dataset']['count']} cases "
        f"(sha256 {report['frozen_dataset']['sha256'][:12]}...), llm_available={report['llm_available']}"
    )
    for key, cfg in report["configs"].items():
        if cfg["status"] != "executed":
            print(f"{key:32s} UNAVAILABLE: {cfg.get('reason')}")
            continue
        f = cfg["metrics"]["fraud_flagging"]
        u = cfg["metrics"]["unwanted"]
        inf = cfg["inference"]
        print(
            f"{key:32s} fraud P={f['precision']} R={f['recall']} F1={f['f1']} FPR={f['fpr']} "
            f"| unwanted F1={u['f1']} | suppressed={cfg['metrics']['important_message_suppression_count']} "
            f"| abstain={cfg['metrics']['abstention_rate']} | avg={cfg['latency_ms']['avg']}ms "
            f"| tok in/out={inf['input_tokens']}/{inf['output_tokens']}"
        )
    for pid, p in report["personalization"].items():
        print(
            f"personalization {pid:8s} agreement={p['relevance_agreement']} on {p['cases_with_profile_labels']} cases"
        )
    print(f"fraud independent of profile: {report['fraud_independent_of_profile']}")
    print(f"report: {reports_dir / 'latest.md'}")
    return 0


def cmd_eval2(args: argparse.Namespace, settings: Settings) -> int:
    """Large evaluation: 5 configs on the frozen test split of benchmarks/big/
    (or the untouched challenge set with --challenge)."""
    from .evalrunner2 import run_eval2

    base = Path(__file__).resolve().parents[2] / "benchmarks"
    big_dir = base / "challenge" if getattr(args, "challenge", False) else base / "big"
    reports_dir = big_dir / "reports"
    db_path = Path(args.db) if args.db else settings.db_path.parent / "eval2.db"
    use_llm = settings.inference_provider != "none"
    report = run_eval2(big_dir, reports_dir, db_path, settings, use_llm=use_llm)
    print(f"test split: {report['dataset']['test']['count']} cases, llm_available={report['llm_available']}")
    for key, cfg in report["configs"].items():
        if cfg["status"] != "executed":
            print(f"{key:26s} UNAVAILABLE: {cfg.get('reason')}")
            continue
        f = cfg["metrics"]["fraud_high_critical"]
        fm = cfg["metrics"]["fraud_moderate_plus"]
        u = cfg["metrics"]["unwanted"]
        m = cfg["metrics"]
        print(
            f"{key:26s} fraud P={f['precision']} R={f['recall']} F1={f['f1']} FPR={f['fpr']} "
            f"| mod+ R={fm['recall']} | unw F1={u['f1']} | suppr={m['important_message_suppression_count']} "
            f"conseq_miss={m['consequential_missed']} | rank={m['ranking_spearman_vs_ideal']} "
            f"| llm_calls={cfg['llm_calls']} routed={cfg['llm_routed']} | cost=${cfg['tokens']['cost_usd']}"
        )
    for pid, p in report["personalization"].items():
        print(f"personalization {pid:8s} agreement={p['agreement']} on {p['cases']} cases")
    if report.get("stability"):
        s = report["stability"]
        print(
            f"stability: fraud agreement across {s['repeats']} runs = {s['fraud_level_agreement_across_repeats']} "
            f"(tok mean {s['input_tokens_mean']} std {s['input_tokens_std']})"
        )
    print(f"report: {reports_dir / 'latest.md'}")
    return 0


def cmd_api_token(args: argparse.Namespace, settings: Settings) -> int:
    from .security import get_or_create_api_token

    print(get_or_create_api_token(settings))
    return 0


def cmd_disconnect(args: argparse.Namespace, settings: Settings) -> int:
    """Disconnect an account: remove stored credentials and delete its local messages."""
    if args.service == "gmail":
        from .adapters.gmail import KEYRING_ACCOUNT, KEYRING_SERVICE, KeyringTokenStore

        try:
            import keyring

            keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
        except Exception:
            pass
        KeyringTokenStore().delete()
    repo = Repository(settings.db_path)
    with repo._lock, repo._conn:
        cur = repo._conn.execute("DELETE FROM messages WHERE id LIKE ?", (f"{args.service}-%",))
        removed = cur.rowcount
        repo._conn.execute("DELETE FROM preferences WHERE key = ?", (f"{args.service}_history_id",))
        repo._conn.execute("DELETE FROM preferences WHERE key = ?", (f"{args.service}_cred_stored",))
    repo.audit("account_disconnected", detail=f"service={args.service} messages_removed={removed}")
    repo.close()
    print(f"disconnected {args.service}: credentials removed from keychain, {removed} local messages deleted")
    return 0


def cmd_wipe(args: argparse.Namespace, settings: Settings) -> int:
    """Delete ALL local data (database + API token + keychain). Requires --yes."""
    if not args.yes:
        print("Refusing: pass --yes to permanently delete the local database and API token.", file=sys.stderr)
        return 2
    removed = []
    for p in (settings.db_path, settings.db_path.parent / "api_token"):
        if p.exists():
            p.unlink()
            removed.append(str(p))
    for p in settings.db_path.parent.glob("*-wal"):
        p.unlink()
    from .adapters.gmail import KeyringTokenStore

    KeyringTokenStore().delete()
    print(f"wiped local data: {removed} (+ gmail keychain entry)")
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

    d = sub.add_parser("demo", help="run the synthetic demo under a relevance profile")
    d.add_argument("--profile", default="pm", choices=["pm", "ai_eng", "founder"])
    d.set_defaults(func=cmd_demo)

    ga = sub.add_parser("gmail-auth", help="one-time OAuth consent (gmail.readonly scope only)")
    ga.add_argument("--credentials", required=True, help="path to Google OAuth client secret JSON")
    ga.add_argument("--authorize", action="store_true", help="explicit authorization flag")
    ga.add_argument("--port", type=int, default=8788)
    ga.set_defaults(func=cmd_gmail_auth)

    gs = sub.add_parser("gmail-sync", help="read-only incremental sync from Gmail (observe-only)")
    gs.add_argument("--credentials", required=True)
    gs.add_argument("--authorize", action="store_true", help="explicit authorization to read the live account")
    gs.add_argument("--max", type=int, default=50)
    gs.add_argument("--full", action="store_true", help="ignore stored historyId, list inbox")
    gs.set_defaults(func=cmd_gmail_sync)

    ev = sub.add_parser("eval", help="run the frozen held-out evaluation (4 configs)")
    ev.add_argument("--db", help="scratch db path for the eval run")
    ev.set_defaults(func=cmd_eval)

    ev2 = sub.add_parser("eval2", help="large eval: 5 configs on frozen splits (200+ dataset or --challenge)")
    ev2.add_argument("--challenge", action="store_true", help="run on the untouched benchmarks/challenge set")
    ev2.add_argument("--db", help="scratch db path")
    ev2.set_defaults(func=cmd_eval2)

    at = sub.add_parser("api-token", help="print the local API token (for the web UI sign-in or Bearer auth)")
    at.set_defaults(func=cmd_api_token)

    dc = sub.add_parser("disconnect", help="remove stored credentials and local data for a service")
    dc.add_argument("service", choices=["gmail"])
    dc.set_defaults(func=cmd_disconnect)

    wp = sub.add_parser("wipe", help="delete ALL local data (db + api token + keychain)")
    wp.add_argument("--yes", action="store_true")
    wp.set_defaults(func=cmd_wipe)

    e = sub.add_parser("evaluation", help="print the latest benchmark metrics")
    e.set_defaults(func=cmd_evaluation)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    return int(args.func(args, settings))


if __name__ == "__main__":
    raise SystemExit(main())
