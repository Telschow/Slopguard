"""FastAPI application: minimal JSON API + server-rendered web UI.

v0.1 is deliberately server-rendered (no frontend build step). All views are
read-mostly; mutations go through the policy executor, which refuses everything
while observe-only / kill switch are active.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import __version__
from .adapters.base import Adapter
from .adapters.manual import ManualAdapter, normalize_text_envelope
from .adapters.mock import MockInboxAdapter
from .benchmark import latest_report
from .config import Settings
from .feedback import propose_from_feedback, propose_trusted_relationship
from .inference import InferenceProvider, NullProvider, make_provider
from .models import (
    FeedbackKind,
    ProtectionMode,
    UserFeedback,
    UserPreferences,
    utcnow,
)
from .pipeline import Pipeline, ProcessResult
from .profiles import BUILTIN_PROFILES, RelevanceProfile
from .security import get_or_create_api_token, issue_csrf_cookie, verify_bearer, verify_csrf
from .storage import Repository

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


class AnalyzeRequest(BaseModel):
    text: str
    sender: str | None = None
    subject: str | None = None
    language: str | None = None


class FeedbackRequest(BaseModel):
    kind: FeedbackKind
    note: str | None = None
    relevance_correct: bool | None = None
    importance_correct: bool | None = None
    fraud_correct: bool | None = None
    ranking_rating: int | None = None
    explanation_useful: bool | None = None
    time_spent_s: float | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    repo = Repository(
        settings.db_path,
        store_bodies=settings.store_message_bodies,
        retention_days=settings.retention_days,
    )
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    def load_prefs() -> UserPreferences:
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

    def pipeline_for(adapter: Adapter) -> Pipeline:
        prefs = load_prefs()
        return Pipeline(
            adapter,
            repo,
            prefs,
            provider=make_provider(settings),
            profile=resolve_profile(prefs),
            inference_max_tokens=settings.inference_max_tokens,
            inference_timeout_s=settings.inference_timeout_s,
        )

    def resolve_profile(prefs: UserPreferences) -> RelevanceProfile | None:
        if not prefs.active_profile:
            return None
        raw = repo.get_profile(prefs.active_profile)
        if raw:
            return RelevanceProfile.model_validate_json(raw)
        return BUILTIN_PROFILES.get(prefs.active_profile)

    from collections.abc import AsyncIterator
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        repo.apply_retention()  # enforce retention on startup
        yield
        repo.close()

    api_token = get_or_create_api_token(settings)

    PUBLIC_PATHS = {"/api/health", "/login"}

    def require_token(request: Request) -> None:
        """Local app is authenticated BY DEFAULT (env token or persisted random token).

        API clients send `Authorization: Bearer <token>`; the browser UI carries
        the same token in an httponly, samesite=lax cookie set by /login.
        """
        if request.url.path in PUBLIC_PATHS:
            return  # liveness probe / login form: no data
        auth = request.headers.get("authorization", "")
        bearer = auth.removeprefix("Bearer ").strip()
        token = bearer or request.cookies.get("sg_auth", "")
        if not verify_bearer(token, api_token):
            if request.url.path.startswith("/api/"):
                raise HTTPException(status_code=401, detail="missing or invalid bearer token")
            raise HTTPException(status_code=303, headers={"Location": "/login"})

    app = FastAPI(title="SlopGuard", version=__version__, lifespan=lifespan, dependencies=[Depends(require_token)])
    app.state.api_token = api_token
    app.state.repo = repo
    app.state.settings = settings

    # ------------------------------------------------------------------ API
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "mode": load_prefs().protection_mode.value,
            "kill_switch": load_prefs().automation_kill_switch,
            "inference_provider": load_prefs().inference_provider,
        }

    @app.get("/api/capabilities")
    def capabilities() -> dict[str, Any]:
        return {
            "adapters": [
                ManualAdapter().describe_capabilities().model_dump(),
                MockInboxAdapter(settings.mock_inbox_path).describe_capabilities().model_dump(),
            ]
        }

    @app.post("/api/analyze")
    def analyze(req: AnalyzeRequest) -> JSONResponse:
        adapter = ManualAdapter()
        pipeline = pipeline_for(adapter)
        try:
            envelope = normalize_text_envelope(
                req.text,
                sender=req.sender,
                subject=req.subject,
                settings=settings,
                language=req.language,
                known_contact=True,
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=413)
        result = pipeline.process(envelope, execute=True)
        return JSONResponse(
            {
                "message_id": result.envelope.message_id,
                "assessment": result.assessment.model_dump(mode="json"),
                "decision": result.decision.model_dump(mode="json"),
                "receipt": result.receipt.model_dump(mode="json") if result.receipt else None,
                "external_transmission": result.assessment.cloud_transmission,
            }
        )

    @app.post("/api/scan")
    def scan(limit: int = 50) -> dict[str, Any]:
        adapter = MockInboxAdapter(settings.mock_inbox_path)
        pipeline = pipeline_for(adapter)
        envelopes = adapter.fetch_messages(limit=limit)
        results = pipeline.process_batch(envelopes, execute=True)
        return {
            "scanned": len(results),
            "adapter": "mock (synthetic data only)",
            "messages": [
                {
                    "message_id": r.envelope.message_id,
                    "sender": r.envelope.sender,
                    "subject": r.envelope.subject,
                    "fraud_risk": r.assessment.fraud_risk.level,
                    "quality": r.assessment.quality.classification,
                    "relevance": r.assessment.relevance.level,
                    "importance": r.assessment.importance.category,
                    "origin": r.assessment.origin.classification,
                    "proposed_action": r.decision.proposed_action.action,
                    "reason_codes": r.decision.reason_codes,
                    "receipt_status": r.receipt.status.value if r.receipt else None,
                }
                for r in results
            ],
        }

    @app.get("/api/messages")
    def list_messages(limit: int = 100) -> dict[str, Any]:
        out = []
        for env in repo.list_messages(limit):
            a = repo.get_assessment_for_message(env.message_id)
            d = repo.get_decision_for_message(env.message_id)
            out.append(
                {
                    "message_id": env.message_id,
                    "channel": env.channel.value,
                    "sender": env.sender,
                    "subject": env.subject,
                    "received_at": env.timestamp.isoformat(),
                    "fraud_risk": a.fraud_risk.level if a else None,
                    "quality": a.quality.classification if a else None,
                    "relevance": a.relevance.level if a else None,
                    "importance": a.importance.category if a else None,
                    "origin": a.origin.classification if a else None,
                    "proposed_action": d.proposed_action.action if d else None,
                    "reason_codes": d.reason_codes if d else [],
                    "cloud_transmission": (a.cloud_transmission or {}).get("status") if a else None,
                }
            )
        return {"messages": out}

    @app.get("/api/messages/{message_id}")
    def message_detail(message_id: str) -> JSONResponse:
        env = repo.get_message(message_id)
        if env is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        a = repo.get_assessment_for_message(message_id)
        d = repo.get_decision_for_message(message_id)
        return JSONResponse(
            {
                "message": env.model_dump(mode="json"),
                "assessment": a.model_dump(mode="json") if a else None,
                "decision": d.model_dump(mode="json") if d else None,
                "feedback": [f.model_dump(mode="json") for f in repo.list_feedback(message_id)],
            }
        )

    @app.post("/api/messages/{message_id}/feedback")
    def add_feedback(message_id: str, req: FeedbackRequest) -> dict[str, Any]:
        fb = UserFeedback(
            feedback_id=f"fb-{uuid.uuid4().hex[:12]}",
            message_id=message_id,
            kind=req.kind,
            note=req.note,
            created_at=utcnow(),
            relevance_correct=req.relevance_correct,
            importance_correct=req.importance_correct,
            fraud_correct=req.fraud_correct,
            ranking_rating=req.ranking_rating,
            explanation_useful=req.explanation_useful,
            time_spent_s=req.time_spent_s,
        )
        repo.save_feedback(fb)
        repo.audit("feedback", message_id=message_id, detail=f"kind={req.kind.value}")
        assessment = repo.get_assessment_for_message(message_id)
        proposal = propose_from_feedback(repo, fb, assessment)
        env = repo.get_message(message_id)
        if proposal is None and env is not None:
            proposal = propose_trusted_relationship(repo, fb, env.sender)
        return {
            "recorded": fb.model_dump(mode="json"),
            "proposal": proposal.model_dump(mode="json") if proposal else None,
        }

    @app.post("/api/decisions/{decision_id}/execute")
    def execute_decision(decision_id: str, approved: bool = False) -> JSONResponse:
        decision = repo.get_decision(decision_id)
        if decision is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        env = repo.get_message(decision.message_id)
        if env is None:
            return JSONResponse({"error": "message not found"}, status_code=404)
        adapter = MockInboxAdapter(settings.mock_inbox_path) if env.channel.value == "mock" else ManualAdapter()
        executor_pipeline = pipeline_for(adapter)
        receipt = executor_pipeline.executor.execute(decision, env, approved=approved)
        return JSONResponse({"receipt": receipt.model_dump(mode="json")})

    @app.get("/api/preferences")
    def get_prefs() -> dict[str, Any]:
        return {"preferences": load_prefs().model_dump(mode="json")}

    @app.put("/api/preferences")
    def put_prefs(prefs: UserPreferences) -> dict[str, Any]:
        repo.save_preferences(prefs)
        repo.audit("preferences_updated", detail=f"mode={prefs.protection_mode.value}")
        return {"saved": prefs.model_dump(mode="json")}

    @app.get("/api/metrics/product")
    def product_metrics() -> dict[str, Any]:
        """Phase 4 product metrics from real local state. Time figures are self-reported."""
        return repo.product_metrics()

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        return repo.stats()

    @app.get("/api/audit")
    def audit(limit: int = 100) -> dict[str, Any]:
        return {"audit": repo.list_audit(limit)}

    @app.get("/api/evaluation")
    def evaluation() -> JSONResponse:
        report = latest_report(settings.benchmark_reports_dir)
        if report is None:
            return JSONResponse({"error": "no report yet; run `slopguard benchmark`"}, status_code=404)
        return JSONResponse(
            {
                "generated_at": report["generated_at"],
                "git_commit": report["git_commit"],
                "dataset": report["dataset"],
                "metrics": report["metrics"],
                "safety_invariants": report["safety_invariants"],
                "limitations": report["limitations"],
            }
        )

    # ------------------------------------------------- profiles & proposals
    @app.get("/api/profiles")
    def list_profiles() -> dict[str, Any]:
        prefs = load_prefs()
        return {
            "builtin": {pid: p.model_dump(mode="json") for pid, p in BUILTIN_PROFILES.items()},
            "custom": repo.list_profiles(),
            "active": prefs.active_profile,
        }

    @app.get("/api/proposals")
    def list_proposals(status: str | None = None) -> dict[str, Any]:
        return {"proposals": [p.model_dump(mode="json") for p in repo.list_proposals(status)]}

    @app.post("/api/proposals/{proposal_id}/{action}")
    def decide_proposal(proposal_id: str, action: str) -> JSONResponse:
        if action not in ("accept", "reject"):
            return JSONResponse({"error": "action must be accept|reject"}, status_code=400)
        proposal = repo.get_proposal(proposal_id)
        if proposal is None or proposal.status != "pending":
            return JSONResponse({"error": "not found or already decided"}, status_code=404)
        if action == "accept":
            prefs = load_prefs()
            profile = resolve_profile(prefs)
            if profile is not None:
                if proposal.kind == "add_interest" and proposal.payload["topic"] not in profile.interests:
                    profile.interests.append(proposal.payload["topic"])
                if (
                    proposal.kind == "add_irrelevant_topic"
                    and proposal.payload["topic"] not in profile.irrelevant_topics
                ):
                    profile.irrelevant_topics.append(proposal.payload["topic"])
                if (
                    proposal.kind == "add_trusted_relationship"
                    and proposal.payload["sender"] not in profile.trusted_relationships
                ):
                    profile.trusted_relationships.append(proposal.payload["sender"])
                repo.save_profile(profile.profile_id, profile.model_dump_json())
            else:
                if proposal.kind == "add_interest" and proposal.payload["topic"] not in prefs.relevant_topics:
                    prefs.relevant_topics.append(proposal.payload["topic"])
                if (
                    proposal.kind == "add_irrelevant_topic"
                    and proposal.payload["topic"] not in prefs.low_priority_topics
                ):
                    prefs.low_priority_topics.append(proposal.payload["topic"])
                if (
                    proposal.kind == "add_trusted_relationship"
                    and proposal.payload["sender"] not in prefs.trusted_senders
                ):
                    prefs.trusted_senders.append(proposal.payload["sender"])
                prefs.updated_at = utcnow()
                repo.save_preferences(prefs)
        proposal.status = "accepted" if action == "accept" else "rejected"
        proposal.decided_at = utcnow()
        repo.save_proposal(proposal)
        repo.audit("proposal_decided", detail=f"id={proposal_id} action={action} kind={proposal.kind}")
        return JSONResponse({"proposal": proposal.model_dump(mode="json")})

    @app.post("/api/demo/run")
    def demo_run(profile: str = "pm") -> JSONResponse:
        """Deterministic demo: synthetic messages scored under one profile. No LLM, no network."""
        profile_obj = BUILTIN_PROFILES.get(profile)
        if profile_obj is None:
            return JSONResponse({"error": "unknown profile"}, status_code=404)
        import json as _json

        demo_path = Path(__file__).resolve().parents[2] / "examples" / "demo_messages.jsonl"
        rows = [_json.loads(line) for line in demo_path.read_text().splitlines() if line.strip()]
        adapter = ManualAdapter()
        pipeline = Pipeline(adapter, repo, UserPreferences(), provider=NullProvider(), profile=profile_obj)
        from .adapters.manual import normalize_text_envelope as _n

        out = []
        for raw in rows:
            env = _n(
                raw["text"],
                sender=raw.get("sender"),
                subject=raw.get("subject"),
                settings=settings,
                known_contact=raw.get("known_contact"),
            )
            r = pipeline.process(env, execute=False)
            out.append(
                {
                    "id": raw["id"],
                    "subject": raw.get("subject"),
                    "sender": raw.get("sender"),
                    "relevance": r.assessment.relevance.level,
                    "relevance_rules": r.assessment.relevance.matched_rules,
                    "fraud_risk": r.assessment.fraud_risk.level,
                    "quality": r.assessment.quality.classification,
                    "importance": r.assessment.importance.category,
                    "proposed_action": r.decision.proposed_action.action,
                    "reason_codes": r.decision.reason_codes,
                }
            )
        return JSONResponse({"profile": profile, "synthetic": True, "llm": False, "results": out})

    # ---------------------------------------------------------- demo compare
    demo_dir = Path(__file__).resolve().parents[2] / "examples"

    def _demo_rows() -> list[dict]:
        import json as _json

        return [
            _json.loads(line) for line in (demo_dir / "demo_messages.jsonl").read_text().splitlines() if line.strip()
        ]

    def _demo_row(r: ProcessResult) -> dict:
        """Compact per-message result row shared by live runs and replay rows."""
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

    @app.post("/api/demo/compare")
    def demo_compare(profile: str = "pm", mode: str = "offline") -> JSONResponse:
        """Same synthetic inbox under three processing modes: deterministic-only,
        always-on LLM, adaptive routing. mode=offline serves PRERECORDED LLM rows
        (examples/demo_replay.json) and computes only the deterministic column
        live; mode=live performs real inference (requires a configured provider)."""
        import copy as _copy
        import json as _json

        profile_obj = BUILTIN_PROFILES.get(profile)
        if profile_obj is None:
            return JSONResponse({"error": "unknown profile"}, status_code=404)
        if mode not in ("offline", "live"):
            return JSONResponse({"error": "mode must be offline or live"}, status_code=400)
        rows = _demo_rows()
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

        def _pipe(routing: str, provider: InferenceProvider | None) -> Pipeline:
            s = _copy.copy(settings)
            s.inference_routing = routing
            prefs = UserPreferences(
                inference_provider=(provider.name if provider is not None and provider.name != "none" else "none")
            )
            return Pipeline(
                ManualAdapter(),
                repo,
                prefs,
                provider=provider,
                profile=profile_obj,
                settings=s,
                inference_max_tokens=settings.inference_max_tokens,
                inference_timeout_s=settings.inference_timeout_s,
            )

        # Deterministic column: always computed live on this machine.
        det_pipe = _pipe("never", NullProvider())
        det = {
            raw["id"]: _demo_row(det_pipe.process(env, execute=False)) for raw, env in zip(rows, envelopes, strict=True)
        }

        live_inference = False
        if mode == "live":
            if settings.inference_provider == "none":
                return JSONResponse(
                    {"error": "live mode needs an inference provider (SLOGUARD_INFERENCE_PROVIDER + API key)"},
                    status_code=503,
                )
            provider = make_provider(settings)
            always = {
                raw["id"]: _demo_row(_pipe("always", provider).process(env, execute=False))
                for raw, env in zip(rows, envelopes, strict=True)
            }
            adaptive = {
                raw["id"]: _demo_row(_pipe("adaptive", provider).process(env, execute=False))
                for raw, env in zip(rows, envelopes, strict=True)
            }
            live_inference = True
            replay_meta: dict[str, Any] | None = None
        else:
            replay_path = demo_dir / "demo_replay.json"
            if not replay_path.exists():
                return JSONResponse(
                    {"error": "offline replay file missing: examples/demo_replay.json"}, status_code=503
                )
            replay = _json.loads(replay_path.read_text())
            replay_meta = replay.get("meta", {})
            cfg = replay.get("configs", {}).get(profile)
            if cfg is None:
                return JSONResponse({"error": f"no prerecorded rows for profile {profile}"}, status_code=404)
            always = cfg.get("always", {})
            adaptive = cfg.get("adaptive", {})

        messages = [
            {
                "id": raw["id"],
                "subject": raw.get("subject"),
                "sender": raw.get("sender"),
                "det": det[raw["id"]],
                "always": always.get(raw["id"]),
                "adaptive": adaptive.get(raw["id"]),
            }
            for raw in rows
        ]
        adaptive_routed = sum(1 for m in messages if (m["adaptive"] or {}).get("routed_to_llm"))
        summary = {
            "messages": len(messages),
            "adaptive_routed_to_llm": adaptive_routed,
            "always_llm_calls": sum(1 for m in messages if (m["always"] or {}).get("llm_intent") is not None),
            "adaptive_llm_calls": sum(1 for m in messages if (m["adaptive"] or {}).get("llm_intent") is not None),
            "always_tokens_in": sum((m["always"] or {}).get("input_tokens", 0) for m in messages),
            "adaptive_tokens_in": sum((m["adaptive"] or {}).get("input_tokens", 0) for m in messages),
        }
        return JSONResponse(
            {
                "profile": profile,
                "mode": mode,
                "live_inference": live_inference,
                "synthetic": True,
                "replay_meta": replay_meta,
                "messages": messages,
                "summary": summary,
            }
        )

    # ------------------------------------------------------------- auth UI
    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, error: str = "") -> HTMLResponse:
        return templates.TemplateResponse(request, "login.html", {"version": __version__, "error": error})

    @app.post("/login")
    def login_submit(request: Request, token: str = Form(...)) -> Response:
        token = token.strip()
        if verify_bearer(token, api_token):
            resp = RedirectResponse("/", status_code=303)
            resp.set_cookie("sg_auth", token, httponly=True, samesite="lax")
            return resp
        return templates.TemplateResponse(
            request, "login.html", {"version": __version__, "error": "Invalid token."}, status_code=401
        )

    @app.get("/logout")
    def logout() -> RedirectResponse:
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie("sg_auth")
        return resp

    # ------------------------------------------------------------------ UI
    def _page(request: Request, template: str, **ctx: Any) -> HTMLResponse:
        cookie = request.cookies.get("sg_csrf")
        if cookie and verify_csrf(cookie, cookie.split(".")[0], api_token):
            nonce = cookie.split(".")[0]
        else:
            nonce = issue_csrf_cookie(api_token).split(".")[0]
        resp = templates.TemplateResponse(request, template, {"version": __version__, "csrf": nonce, **ctx})
        resp.set_cookie("sg_csrf", issue_csrf_cookie(api_token), httponly=True, samesite="lax")
        return resp

    def check_csrf(request: Request, form_value: str) -> None:
        if not verify_csrf(request.cookies.get("sg_csrf"), form_value, api_token):
            raise HTTPException(status_code=403, detail="CSRF token mismatch")

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        return _page(request, "dashboard.html", stats=repo.stats(), prefs=load_prefs())

    @app.get("/inbox", response_class=HTMLResponse)
    def inbox(request: Request, limit: int = 100) -> HTMLResponse:
        rows = []
        for env in repo.list_messages(limit):
            a = repo.get_assessment_for_message(env.message_id)
            d = repo.get_decision_for_message(env.message_id)
            rows.append({"env": env, "assessment": a, "decision": d})
        return _page(request, "inbox.html", rows=rows, prefs=load_prefs())

    @app.get("/analyze", response_class=HTMLResponse)
    def analyze_page(request: Request) -> HTMLResponse:
        return _page(request, "analyze.html")

    @app.post("/analyze", response_class=HTMLResponse)
    def analyze_submit(
        request: Request,
        text: str = Form(...),
        sender: str = Form(""),
        subject: str = Form(""),
        csrf: str = Form(""),
    ) -> HTMLResponse:
        check_csrf(request, csrf)
        adapter = ManualAdapter()
        pipeline = pipeline_for(adapter)
        try:
            envelope = normalize_text_envelope(
                text,
                sender=sender or None,
                subject=subject or None,
                settings=settings,
                known_contact=True,
            )
        except ValueError as exc:
            return _page(request, "analyze.html", error=str(exc))
        result = pipeline.process(envelope, execute=True)
        return _page(request, "analyze_result.html", result=result)

    @app.get("/messages/{message_id}", response_class=HTMLResponse)
    def message_page(request: Request, message_id: str) -> HTMLResponse:
        env = repo.get_message(message_id)
        if env is None:
            return _page(request, "error.html", error="Message not found")
        a = repo.get_assessment_for_message(message_id)
        d = repo.get_decision_for_message(message_id)
        feedback = repo.list_feedback(message_id)
        return _page(request, "message.html", env=env, assessment=a, decision=d, feedback=feedback)

    @app.post("/messages/{message_id}/feedback", response_class=HTMLResponse)
    def message_feedback(
        request: Request,
        message_id: str,
        kind: str = Form(...),
        note: str = Form(""),
        csrf: str = Form(""),
        relevance_correct: str = Form(""),
        importance_correct: str = Form(""),
        fraud_correct: str = Form(""),
        ranking_rating: str = Form(""),
        explanation_useful: str = Form(""),
        time_spent_s: str = Form(""),
    ) -> HTMLResponse:
        check_csrf(request, csrf)

        def _bool(v: str) -> bool | None:
            return True if v == "true" else False if v == "false" else None

        fb = UserFeedback(
            feedback_id=f"fb-{uuid.uuid4().hex[:12]}",
            message_id=message_id,
            kind=FeedbackKind(kind),
            note=note or None,
            created_at=utcnow(),
            relevance_correct=_bool(relevance_correct),
            importance_correct=_bool(importance_correct),
            fraud_correct=_bool(fraud_correct),
            ranking_rating=int(ranking_rating) if ranking_rating else None,
            explanation_useful=_bool(explanation_useful),
            time_spent_s=float(time_spent_s) if time_spent_s else None,
        )
        repo.save_feedback(fb)
        repo.audit("feedback", message_id=message_id, detail=f"kind={kind}")
        _a = repo.get_assessment_for_message(message_id)
        _p = propose_from_feedback(repo, fb, _a)
        env = repo.get_message(message_id)
        if _p is None and env is not None:
            propose_trusted_relationship(repo, fb, env.sender)
        a = repo.get_assessment_for_message(message_id)
        d = repo.get_decision_for_message(message_id)
        return _page(
            request,
            "message.html",
            env=env,
            assessment=a,
            decision=d,
            feedback=repo.list_feedback(message_id),
            notice="Feedback recorded.",
        )

    @app.get("/queue", response_class=HTMLResponse)
    def queue_page(request: Request) -> HTMLResponse:
        groups: dict[str, list[dict[str, Any]]] = {
            "security": [],
            "attention": [],
            "low_priority": [],
            "uncertain": [],
        }
        for env in repo.list_messages(200):
            a = repo.get_assessment_for_message(env.message_id)
            d = repo.get_decision_for_message(env.message_id)
            if a is None:
                continue
            routing = a.llm_routing or {}
            item = {
                "env": env,
                "a": a,
                "d": d,
                "llm_used": bool(routing.get("route_to_llm"))
                or (
                    a.inference_provider not in ("none",) and a.llm_routing is not None and routing.get("route_to_llm")
                ),
                "llm_routing_reasons": routing.get("reasons", []),
                "transmission": (a.cloud_transmission or {}).get("status"),
            }
            if a.fraud_risk.level in ("high", "critical"):
                groups["security"].append(item)
            elif a.relevance.level == "high" or a.importance.category in ("consequential", "potentially_important"):
                groups["attention"].append(item)
            elif a.confidence.abstain or (a.origin.classification == "unknown" and a.relevance.level == "unknown"):
                groups["uncertain"].append(item)
            else:
                groups["low_priority"].append(item)
        imp_rank = {"consequential": 0, "potentially_important": 1, "unknown": 2, "ordinary": 3}
        groups["attention"].sort(
            key=lambda it: (imp_rank.get(it["a"].importance.category, 3), it["a"].relevance.level != "high")
        )
        groups["security"].sort(key=lambda it: 0 if it["a"].fraud_risk.level == "critical" else 1)
        return _page(request, "queue.html", groups=groups, prefs=load_prefs())

    @app.get("/demo", response_class=HTMLResponse)
    def demo_page(request: Request, profile: str = "pm") -> HTMLResponse:
        return _page(request, "demo.html", profiles=BUILTIN_PROFILES, profile=profile)

    def _gmail_status() -> dict[str, Any]:
        """Connection status from local markers — never touches the keychain or exposes the token."""
        with repo._lock:
            cred = repo._conn.execute("SELECT value FROM preferences WHERE key = 'gmail_cred_stored'").fetchone()
            hist = repo._conn.execute("SELECT value FROM preferences WHERE key = 'gmail_history_id'").fetchone()
        return {
            "connected": cred is not None,
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
            "synced_up_to_history_id": hist["value"] if hist else None,
            "token_stored_in": "OS keychain (keyring)" if cred else None,
        }

    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request) -> HTMLResponse:
        return _page(
            request,
            "settings.html",
            prefs=load_prefs(),
            saved=False,
            proposals=repo.list_proposals("pending"),
            profiles=BUILTIN_PROFILES,
            gmail=_gmail_status(),
        )

    @app.post("/settings", response_class=HTMLResponse)
    def settings_submit(
        request: Request,
        protection_mode: str = Form(...),
        kill_switch: str = Form("off"),
        trusted_senders: str = Form(""),
        relevant_topics: str = Form(""),
        low_priority_topics: str = Form(""),
        retention_days: int = Form(30),
        response_tone: str = Form("professional"),
        active_profile: str = Form(""),
        csrf: str = Form(""),
    ) -> HTMLResponse:
        check_csrf(request, csrf)
        prefs = load_prefs()
        prefs.protection_mode = protection_mode  # type: ignore[assignment]
        prefs.automation_kill_switch = kill_switch == "on"
        prefs.trusted_senders = [s.strip() for s in trusted_senders.splitlines() if s.strip()]
        prefs.relevant_topics = [s.strip() for s in relevant_topics.splitlines() if s.strip()]
        prefs.low_priority_topics = [s.strip() for s in low_priority_topics.splitlines() if s.strip()]
        prefs.retention_days = retention_days
        prefs.response_tone = response_tone  # type: ignore[assignment]
        prefs.active_profile = active_profile or None
        prefs.updated_at = utcnow()
        repo.save_preferences(prefs)
        repo.audit("preferences_updated", detail=f"mode={prefs.protection_mode.value}")
        return _page(request, "settings.html", prefs=prefs, saved=True, gmail=_gmail_status())

    @app.get("/evaluation", response_class=HTMLResponse)
    def evaluation_page(request: Request) -> HTMLResponse:
        report = latest_report(settings.benchmark_reports_dir)
        return _page(request, "evaluation.html", report=report)

    return app
