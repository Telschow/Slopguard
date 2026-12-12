"""Feedback → proposed preference changes.

Feedback never silently retrains or auto-applies anything. It produces a
PreferenceProposal that the user must explicitly accept or reject. Fraud-related
feedback never touches relevance preferences — fraud stays independent.
"""

from __future__ import annotations

import uuid

from .models import Assessment, PreferenceProposal, UserFeedback, utcnow
from .storage import Repository


def propose_from_feedback(
    repo: Repository,
    feedback: UserFeedback,
    assessment: Assessment | None,
) -> PreferenceProposal | None:
    kind = feedback.kind.value
    if kind in ("important", "correct"):
        # If relevance matched an interest/topic rule, propose learning that topic.
        if assessment:
            for rule in assessment.relevance.matched_rules:
                if rule.startswith(("interest:", "topic:")):
                    topic = rule.split(":", 1)[1]
                    return _save(
                        repo, "add_interest", {"topic": topic}, f"You marked a message matching '{topic}' as important."
                    )
        return None
    if kind == "unwanted":
        if assessment:
            for rule in assessment.relevance.matched_rules:
                if rule.startswith(("low_priority_topic:", "irrelevant_topic:")):
                    topic = rule.split(":", 1)[1]
                    return _save(
                        repo,
                        "add_irrelevant_topic",
                        {"topic": topic},
                        f"You marked a message about '{topic}' as unwanted.",
                    )
        return None
    if kind in ("trusted_sender", "never_filter_this_sender"):
        return None  # handled by caller with the envelope (see propose_trusted)
    # fraud-related feedback (suspicious_sender, false_warning, incorrect) intentionally
    # produces NO relevance proposal: fraud is independent of personal relevance.
    return None


def propose_trusted_relationship(
    repo: Repository, feedback: UserFeedback, sender: str | None
) -> PreferenceProposal | None:
    if feedback.kind.value not in ("trusted_sender", "never_filter_this_sender"):
        return None
    if not sender:
        return None
    return _save(
        repo,
        "add_trusted_relationship",
        {"sender": sender},
        f"You marked {sender} as trusted / never-filter.",
    )


def _save(repo: Repository, kind: str, payload: dict, reason: str) -> PreferenceProposal:
    proposal = PreferenceProposal(
        proposal_id=f"prop-{uuid.uuid4().hex[:12]}",
        kind=kind,  # type: ignore[arg-type]
        payload=payload,
        reason=reason,
        created_at=utcnow(),
    )
    repo.save_proposal(proposal)
    repo.audit("preference_proposed", detail=f"kind={kind} payload={payload}")
    return proposal
