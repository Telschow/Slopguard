"""Pipeline orchestration: normalize → signals → aggregate → policy → execute.

This is the vertical slice that ties all layers together. In observe-only mode
(default) the executor records proposals without touching any provider.
"""

from __future__ import annotations

from dataclasses import dataclass

from .adapters.base import Adapter
from .aggregate import aggregate
from .executor import ActionExecutor
from .inference.base import InferenceProvider, InferenceResult, NullProvider
from .models import (
    ActionReceipt,
    Assessment,
    MessageEnvelope,
    PolicyDecision,
    UserPreferences,
)
from .policy import PolicyEngine
from .profiles import RelevanceProfile
from .relevance import assess_relevance, assess_relevance_profile
from .signals import DuplicateIndex, run_signals
from .storage import Repository


@dataclass
class ProcessResult:
    envelope: MessageEnvelope
    assessment: Assessment
    decision: PolicyDecision
    receipt: ActionReceipt | None
    llm: InferenceResult | None = None


class Pipeline:
    def __init__(
        self,
        adapter: Adapter,
        repo: Repository,
        prefs: UserPreferences,
        *,
        provider: InferenceProvider | None = None,
        profile: RelevanceProfile | None = None,
        inference_max_tokens: int = 512,
        inference_timeout_s: float = 20.0,
        use_signals: bool = True,
        settings: object | None = None,
    ) -> None:
        self.adapter = adapter
        self.repo = repo
        self.prefs = prefs
        self.engine = PolicyEngine(prefs)
        self.executor = ActionExecutor(adapter, prefs, repo)
        self.provider = provider or NullProvider()
        self.profile = profile
        self.profile_context = profile.context_prompt() if profile else None
        self.inference_max_tokens = inference_max_tokens
        self.inference_timeout_s = inference_timeout_s
        self.use_signals = use_signals
        self._settings = settings
        self.allow_cloud_real_content = (
            getattr(settings, "allow_cloud_real_content", False) if settings is not None else False
        )

    def process(
        self,
        envelope: MessageEnvelope,
        *,
        duplicate_index: DuplicateIndex | None = None,
        execute: bool = True,
        approved: bool = False,
    ) -> ProcessResult:
        self.repo.save_message(envelope)
        self.repo.audit(
            "message_ingested",
            message_id=envelope.message_id,
            detail=f"channel={envelope.channel.value}",
        )
        signals = run_signals(envelope, duplicate_index=duplicate_index) if self.use_signals else []
        llm_result: InferenceResult | None = None
        settings_routing = getattr(self, "_settings", None)
        routing_mode = getattr(settings_routing, "inference_routing", "adaptive") if settings_routing else "adaptive"
        llm_allowed = self.prefs.inference_provider != "none" and self.provider.name != "none"
        # Phase 4 gate: real account content never goes to a cloud model unless explicitly enabled
        if llm_allowed and envelope.channel.value == "email" and not self.allow_cloud_real_content:
            llm_allowed = False
            llm_skip_reason = "cloud inference with real account content is disabled (opt-in required)"
        else:
            llm_skip_reason = ""
        routing: dict | None = None
        focus_dimensions: list[str] = []
        if llm_allowed and routing_mode == "never":
            llm_allowed = False
            llm_skip_reason = "routing mode is 'never'"
        if llm_allowed and routing_mode == "adaptive":
            from .router import route as _route

            outreach = any(sig.signal_id in ("quality.template_markers", "quality.low_information") for sig in signals)
            det_prelim = aggregate(
                envelope,
                signals,
                self.prefs,
                relevance=(
                    assess_relevance_profile(envelope, self.profile, outreach=outreach)
                    if self.profile is not None
                    else assess_relevance(envelope, self.prefs)
                ),
            )
            routing_decision = _route(envelope, signals, det_prelim)
            routing = routing_decision.model_dump(mode="json")
            focus_dimensions = routing_decision.dimensions
            if not routing_decision.route_to_llm:
                llm_allowed = False
                llm_skip_reason = "router: " + "; ".join(routing_decision.reasons)
        if llm_allowed:
            auth = envelope.auth_results
            auth_summary = f"spf={auth.spf} dkim={auth.dkim} dmarc={auth.dmarc}" if auth else None
            redaction = getattr(settings_routing, "llm_redaction", "none") if settings_routing else "none"
            from .security import redact_text, redact_urls

            try:
                llm_result = self.provider.assess(
                    sender=envelope.sender,
                    subject=envelope.subject,
                    text=redact_text(envelope.body_text, redaction),
                    urls=redact_urls(envelope.urls, redaction),
                    attachment_names=[a.filename for a in envelope.attachments],
                    auth_summary=auth_summary,
                    known_contact=envelope.known_contact,
                    profile_context=self.profile_context,
                    focus_dimensions=focus_dimensions,
                    max_tokens=self.inference_max_tokens,
                    timeout_s=self.inference_timeout_s,
                )
            except Exception as exc:  # provider must not break the pipeline
                llm_result = InferenceResult(
                    provider=self.provider.name,
                    model="unknown",
                    abstained=True,
                    reason=f"provider error: {type(exc).__name__}",
                )
            self.repo.audit(
                "inference_done",
                message_id=envelope.message_id,
                detail=f"provider={llm_result.provider} abstained={llm_result.abstained} "
                f"latency_ms={llm_result.latency_ms:.0f} in_tok={llm_result.input_tokens} "
                f"out_tok={llm_result.output_tokens}",
            )
        from .relevance import is_generic_outreach as _igo

        outreach_final = _igo(signals)
        relevance = (
            assess_relevance_profile(envelope, self.profile, outreach=outreach_final)
            if self.profile is not None
            else assess_relevance(envelope, self.prefs)
        )
        assessment = aggregate(envelope, signals, self.prefs, relevance=relevance, llm=llm_result)
        # explicit transmission record: did message content leave this machine?
        if llm_result is not None and not llm_result.abstained:
            assessment.cloud_transmission = {
                "status": "sent",
                "provider": llm_result.provider,
                "model": llm_result.model,
                "redaction": getattr(settings_routing, "llm_redaction", "none") if settings_routing else "none",
                "channel": envelope.channel.value,
            }
        elif envelope.channel.value == "email" and not self.allow_cloud_real_content:
            assessment.cloud_transmission = {
                "status": "blocked_by_policy",
                "channel": envelope.channel.value,
                "reason": "real account content is never sent to a cloud model unless explicitly enabled",
            }
        else:
            assessment.cloud_transmission = {
                "status": "not_sent",
                "channel": envelope.channel.value,
                "reason": llm_skip_reason or "no inference performed",
            }
        if routing is not None:
            assessment.llm_routing = routing
        elif llm_skip_reason:
            assessment.llm_routing = {"route_to_llm": False, "reasons": [llm_skip_reason], "evidence_summary": {}}
        self.repo.save_assessment(assessment)
        decision = self.engine.decide(envelope, assessment, capabilities=self.adapter.describe_capabilities())
        self.repo.save_decision(decision)
        self.repo.audit(
            "decision_made",
            decision_id=decision.decision_id,
            message_id=envelope.message_id,
            detail=f"action={decision.proposed_action.action} reasons={','.join(decision.reason_codes)}",
        )
        receipt: ActionReceipt | None = None
        if execute:
            receipt = self.executor.execute(decision, envelope, approved=approved)
        return ProcessResult(envelope, assessment, decision, receipt, llm_result)

    def process_batch(self, envelopes: list[MessageEnvelope], *, execute: bool = True) -> list[ProcessResult]:
        index = DuplicateIndex()
        return [self.process(e, duplicate_index=index, execute=execute) for e in envelopes]
