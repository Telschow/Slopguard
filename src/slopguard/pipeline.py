"""Pipeline orchestration: normalize → signals → aggregate → policy → execute.

This is the vertical slice that ties all layers together. In observe-only mode
(default) the executor records proposals without touching any provider.
"""

from __future__ import annotations

from dataclasses import dataclass

from .adapters.base import Adapter
from .aggregate import aggregate
from .executor import ActionExecutor
from .models import (
    ActionReceipt,
    Assessment,
    MessageEnvelope,
    PolicyDecision,
    UserPreferences,
)
from .policy import PolicyEngine
from .signals import DuplicateIndex, run_signals
from .storage import Repository


@dataclass
class ProcessResult:
    envelope: MessageEnvelope
    assessment: Assessment
    decision: PolicyDecision
    receipt: ActionReceipt | None


class Pipeline:
    def __init__(
        self,
        adapter: Adapter,
        repo: Repository,
        prefs: UserPreferences,
    ) -> None:
        self.adapter = adapter
        self.repo = repo
        self.prefs = prefs
        self.engine = PolicyEngine(prefs)
        self.executor = ActionExecutor(adapter, prefs, repo)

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
        signals = run_signals(envelope, duplicate_index=duplicate_index)
        assessment = aggregate(envelope, signals, self.prefs)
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
        return ProcessResult(envelope, assessment, decision, receipt)

    def process_batch(self, envelopes: list[MessageEnvelope], *, execute: bool = True) -> list[ProcessResult]:
        index = DuplicateIndex()
        return [self.process(e, duplicate_index=index, execute=execute) for e in envelopes]
