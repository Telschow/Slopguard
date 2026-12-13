"""Relevance profiles — personalized attention engine (Phase 3).

A profile is an explicit, user-editable description of who the user is and what deserves
their attention. Relevance assessment against a profile is deterministic. Fraud assessment
is ALWAYS independent of the profile (a trusted relationship never lowers fraud risk).
"""

from __future__ import annotations

from .models import StrictModel


class RelevanceProfile(StrictModel):
    profile_id: str
    name: str
    role: str
    background: str
    objectives: list[str] = []
    interests: list[str] = []
    irrelevant_topics: list[str] = []
    preferred_types: list[str] = []  # e.g. "1:1 updates", "deep technical detail"
    trusted_relationships: list[str] = []  # exact sender addresses
    attention_priorities: list[str] = []

    def context_prompt(self) -> str:
        """Compact context string handed to the LLM layer (never raw message history)."""
        lines = [
            f"role: {self.role}",
            f"background: {self.background}",
            f"current objectives: {', '.join(self.objectives) or 'unspecified'}",
            f"interests: {', '.join(self.interests) or 'unspecified'}",
            f"irrelevant topics: {', '.join(self.irrelevant_topics) or 'none'}",
            f"preferred communication types: {', '.join(self.preferred_types) or 'unspecified'}",
            f"attention priorities: {', '.join(self.attention_priorities) or 'unspecified'}",
        ]
        return "\n".join(lines)


BUILTIN_PROFILES: dict[str, RelevanceProfile] = {
    "pm": RelevanceProfile(
        profile_id="pm",
        name="Technical Product Manager",
        role="Technical Product Manager",
        background="Owns a B2B SaaS platform: roadmap, API platform, billing service, team of 8 engineers.",
        objectives=["ship Q3 platform roadmap", "reduce billing-service migration risk", "improve API reliability"],
        interests=[
            "roadmap",
            "api",
            "platform",
            "billing",
            "reliability",
            "hiring",
            "board",
            # internal work communication vocabulary (category-level fix, dev-validated):
            "incident",
            "postmortem",
            "standup",
            "agenda",
            "planning",
            "customer",
            "escalation",
            "blocker",
            "decision",
            "migration",
            "vendor",
            "review",
            "pr",
            "architecture",
            "deadline",
            "action items",
        ],
        irrelevant_topics=["crypto", "precious metals", "dating", "lottery", "casino"],
        preferred_types=["concise status updates", "decision asks with context", "incident summaries"],
        trusted_relationships=["pm-lead@yourcompany.example", "anna@example.com"],
        attention_priorities=["customer-impacting incidents", "decisions needed this week", "hiring"],
    ),
    "ai_eng": RelevanceProfile(
        profile_id="ai_eng",
        name="AI Engineer",
        role="AI Engineer / applied ML",
        background="Builds LLM tool-use agents and evaluation harnesses; cares about evals, inference, local models.",
        objectives=["improve eval harness coverage", "cut inference cost", "ship on-device assistant features"],
        interests=["llm", "eval", "evaluation", "inference", "vllm", "fine-tuning", "agents", "python", "research"],
        irrelevant_topics=["php jobs", "casino", "lottery", "dating"],
        preferred_types=["technical deep dives", "paper summaries", "code review requests"],
        trusted_relationships=["anna@example.com", "mara@friendmail.example"],
        attention_priorities=["research breakthroughs", "production incidents", "interesting roles"],
    ),
    "founder": RelevanceProfile(
        profile_id="founder",
        name="Startup Founder",
        role="Founder / CEO of a seed-stage startup",
        background="Raising and building; cares about fundraising, customers, hiring, product launches.",
        objectives=["close seed round", "hit launch metrics", "hire senior engineer"],
        interests=["fundraising", "investors", "customers", "launch", "product hunt", "board", "metrics", "hiring"],
        irrelevant_topics=["dating", "casino", "lottery", "php jobs"],
        preferred_types=["short updates", "investor-ready summaries", "customer feedback"],
        trusted_relationships=["anna@example.com"],
        attention_priorities=["investor conversations", "customer escalations", "launch blockers"],
    ),
}


def get_profile(profile_id: str | None) -> RelevanceProfile | None:
    if profile_id is None:
        return None
    return BUILTIN_PROFILES.get(profile_id)
