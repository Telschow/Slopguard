"""Action executor — the only component that may perform provider mutations.

Defense in depth, checked in order on every execution:
1. Decision↔message binding (anti substitution/replay of a decision onto a
   different message).
2. Idempotency: one receipt per decision; replays never re-execute.
3. Global automation kill switch.
4. Observe-only mode: no external mutation, ever.
5. Explicit per-action permission in user preferences.
6. Adapter capability support.
7. Explicit approval for approval-gated actions (never granted implicitly).

Every attempt — including refusals — is written to the audit log without
message bodies.
"""

from __future__ import annotations

import uuid

from .adapters.base import Adapter, UnsupportedActionError
from .models import (
    ActionReceipt,
    MessageEnvelope,
    PolicyDecision,
    ReceiptStatus,
    UserPreferences,
    utcnow,
)
from .policy import ACTION_CATALOG
from .storage import Repository


class ActionExecutor:
    def __init__(self, adapter: Adapter, prefs: UserPreferences, repo: Repository) -> None:
        self.adapter = adapter
        self.prefs = prefs
        self.repo = repo

    def execute(
        self,
        decision: PolicyDecision,
        envelope: MessageEnvelope,
        *,
        approved: bool = False,
    ) -> ActionReceipt:
        action = decision.proposed_action.action
        spec = ACTION_CATALOG[action]

        def _receipt(
            status: ReceiptStatus,
            executed: bool,
            reason: str,
            provider_result: dict | None = None,
            error: str | None = None,
        ) -> ActionReceipt:
            receipt = ActionReceipt(
                receipt_id=f"rcpt-{uuid.uuid4().hex[:12]}",
                decision_id=decision.decision_id,
                message_id=decision.message_id,
                action=action,
                executed=executed,
                status=status,
                reason=reason,
                provider_result=provider_result,
                undo_eligible=executed and spec["reversible"],
                error=error,
                executed_at=utcnow(),
            )
            self.repo.save_receipt(receipt)
            self.repo.audit(
                "action_attempt",
                decision_id=decision.decision_id,
                message_id=decision.message_id,
                detail=f"action={action} status={status.value} reason={reason}",
            )
            return receipt

        # 1. Binding check: the decision must target exactly this message.
        if decision.message_id != envelope.message_id or (
            decision.proposed_action.target_message_id != envelope.message_id
        ):
            return _receipt(
                ReceiptStatus.REFUSED,
                False,
                "decision_message_mismatch: decision is bound to a different message",
            )

        # 2. Idempotency / replay: an EXECUTED decision never runs twice. Refused
        # or unsupported attempts have no side effects, so they may be retried
        # (e.g. after the user grants approval).
        existing = self.repo.get_receipt_for_decision(decision.decision_id)
        if existing is not None and existing.executed:
            self.repo.audit(
                "action_replay_blocked",
                decision_id=decision.decision_id,
                message_id=decision.message_id,
                detail=f"action={action} prior_status={existing.status.value}",
            )
            return existing

        # 3. Kill switch.
        if self.prefs.automation_kill_switch:
            return _receipt(
                ReceiptStatus.REFUSED,
                False,
                "automation kill switch is ON; no action may be executed",
            )

        # 4. Observe-only mode: record the proposal, mutate nothing.
        if self.prefs.protection_mode.value == "observe_only":
            return _receipt(
                ReceiptStatus.OBSERVE_ONLY,
                False,
                "observe-only mode: proposed action recorded, no external modification performed",
            )

        # 5. Explicit per-action permission.
        if not self.prefs.action_permissions.get(action, False):
            return _receipt(
                ReceiptStatus.REFUSED,
                False,
                f"action '{action}' is not explicitly permitted in user preferences",
            )

        # 6. Adapter capability.
        required_cap = spec["capability"]
        if required_cap and not self.adapter.supports(required_cap):
            return _receipt(
                ReceiptStatus.UNSUPPORTED,
                False,
                f"adapter '{self.adapter.name}' does not support capability '{required_cap}'",
            )

        # 7. Approval gate.
        if spec["requires_approval"] and not approved:
            return _receipt(
                ReceiptStatus.REFUSED,
                False,
                f"action '{action}' requires explicit approval, which was not granted",
            )

        # All checks passed: perform the provider-side mutation.
        try:
            result = self.adapter.execute_action(
                envelope.provider_message_id or envelope.message_id,
                action,
                decision.proposed_action.params,
            )
        except UnsupportedActionError as exc:
            return _receipt(ReceiptStatus.UNSUPPORTED, False, str(exc))
        except Exception as exc:  # fail closed: never mutate on unexpected errors
            return _receipt(ReceiptStatus.ERROR, False, "provider error; no mutation performed", error=str(exc))
        return _receipt(ReceiptStatus.EXECUTED, True, "executed", provider_result=result)
