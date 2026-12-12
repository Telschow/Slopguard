"""FastAPI application: minimal JSON API + server-rendered web UI.

v0.1 is deliberately server-rendered (no frontend build step). All views are
read-mostly; mutations go through the policy executor, which refuses everything
while observe-only / kill switch are active.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import __version__
from .adapters.base import Adapter
from .adapters.manual import ManualAdapter, normalize_text_envelope
from .adapters.mock import MockInboxAdapter
from .benchmark import latest_report
from .config import Settings
from .models import (
    FeedbackKind,
    ProtectionMode,
    UserFeedback,
    UserPreferences,
    utcnow,
)
from .pipeline import Pipeline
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
        return Pipeline(adapter, repo, load_prefs())

    from collections.abc import AsyncIterator
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        repo.apply_retention()  # enforce retention on startup
        yield
        repo.close()

    app = FastAPI(title="SlopGuard", version=__version__, lifespan=lifespan)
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
        )
        repo.save_feedback(fb)
        repo.audit("feedback", message_id=message_id, detail=f"kind={req.kind.value}")
        return {"recorded": fb.model_dump(mode="json")}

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

    # ------------------------------------------------------------------ UI
    def _page(request: Request, template: str, **ctx: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, template, {"version": __version__, **ctx})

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
    ) -> HTMLResponse:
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
        request: Request, message_id: str, kind: str = Form(...), note: str = Form("")
    ) -> HTMLResponse:
        fb = UserFeedback(
            feedback_id=f"fb-{uuid.uuid4().hex[:12]}",
            message_id=message_id,
            kind=FeedbackKind(kind),
            note=note or None,
            created_at=utcnow(),
        )
        repo.save_feedback(fb)
        repo.audit("feedback", message_id=message_id, detail=f"kind={kind}")
        env = repo.get_message(message_id)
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

    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request) -> HTMLResponse:
        return _page(request, "settings.html", prefs=load_prefs(), saved=False)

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
    ) -> HTMLResponse:
        prefs = load_prefs()
        prefs.protection_mode = protection_mode  # type: ignore[assignment]
        prefs.automation_kill_switch = kill_switch == "on"
        prefs.trusted_senders = [s.strip() for s in trusted_senders.splitlines() if s.strip()]
        prefs.relevant_topics = [s.strip() for s in relevant_topics.splitlines() if s.strip()]
        prefs.low_priority_topics = [s.strip() for s in low_priority_topics.splitlines() if s.strip()]
        prefs.retention_days = retention_days
        prefs.response_tone = response_tone  # type: ignore[assignment]
        prefs.updated_at = utcnow()
        repo.save_preferences(prefs)
        repo.audit("preferences_updated", detail=f"mode={prefs.protection_mode.value}")
        return _page(request, "settings.html", prefs=prefs, saved=True)

    @app.get("/evaluation", response_class=HTMLResponse)
    def evaluation_page(request: Request) -> HTMLResponse:
        report = latest_report(settings.benchmark_reports_dir)
        return _page(request, "evaluation.html", report=report)

    return app
