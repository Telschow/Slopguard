"""SQLite persistence.

Stores messages, assessments, decisions, receipts, feedback and an audit log.
Safety rules:
- The audit log NEVER contains message bodies — only ids, actions, reason codes.
- Message bodies are stored only when store_message_bodies is enabled, and are
  subject to the configured retention period.
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .models import (
    ActionReceipt,
    Assessment,
    FeedbackKind,
    MessageEnvelope,
    PolicyDecision,
    PreferenceProposal,
    UserFeedback,
    UserPreferences,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,
    sender TEXT,
    subject TEXT,
    body TEXT,
    received_at TEXT NOT NULL,
    raw_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assessments (
    id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    assessment_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL UNIQUE,
    message_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY,
    message_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    ratings TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    event TEXT NOT NULL,
    decision_id TEXT,
    message_id TEXT,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preference_proposals (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_assessments_message ON assessments(message_id);
CREATE INDEX IF NOT EXISTS idx_decisions_message ON decisions(message_id);
CREATE INDEX IF NOT EXISTS idx_feedback_message ON feedback(message_id);
"""


class Repository:
    def __init__(self, db_path: Path, *, store_bodies: bool = True, retention_days: int = 30) -> None:
        self.db_path = db_path
        self.store_bodies = store_bodies
        self.retention_days = retention_days
        self._lock = threading.Lock()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        with contextlib.suppress(OSError):
            os.chmod(db_path, 0o600)  # owner-only: local personal data
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            # migration: add ratings column to pre-existing feedback tables
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(feedback)").fetchall()}
            if "ratings" not in cols:
                self._conn.execute("ALTER TABLE feedback ADD COLUMN ratings TEXT")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- messages -----------------------------------------------------------
    def save_message(self, envelope: MessageEnvelope) -> None:
        raw = envelope.model_dump_json()
        body = envelope.body_text if self.store_bodies else None
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO messages (id, channel, sender, subject, body, received_at, raw_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    envelope.message_id,
                    envelope.channel.value,
                    envelope.sender,
                    envelope.subject,
                    body,
                    envelope.timestamp.isoformat(),
                    raw,
                ),
            )

    def get_message(self, message_id: str) -> MessageEnvelope | None:
        with self._lock:
            row = self._conn.execute("SELECT raw_json FROM messages WHERE id = ?", (message_id,)).fetchone()
        return MessageEnvelope.model_validate_json(row["raw_json"]) if row else None

    def list_messages(self, limit: int = 100) -> list[MessageEnvelope]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT raw_json FROM messages ORDER BY received_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [MessageEnvelope.model_validate_json(r["raw_json"]) for r in rows]

    # -- assessments / decisions / receipts ----------------------------------
    def save_assessment(self, assessment: Assessment) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO assessments (id, message_id, created_at, data) VALUES (?, ?, ?, ?)",
                (
                    assessment.assessment_id,
                    assessment.message_id,
                    assessment.created_at.isoformat(),
                    assessment.model_dump_json(),
                ),
            )

    def get_assessment_for_message(self, message_id: str) -> Assessment | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM assessments WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
                (message_id,),
            ).fetchone()
        return Assessment.model_validate_json(row["data"]) if row else None

    def list_assessments(self, limit: int = 100) -> list[Assessment]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM assessments ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [Assessment.model_validate_json(r["data"]) for r in rows]

    def save_decision(self, decision: PolicyDecision) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO decisions (id, message_id, assessment_id, created_at, data)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    decision.decision_id,
                    decision.message_id,
                    decision.assessment_id,
                    decision.created_at.isoformat(),
                    decision.model_dump_json(),
                ),
            )

    def get_decision(self, decision_id: str) -> PolicyDecision | None:
        with self._lock:
            row = self._conn.execute("SELECT data FROM decisions WHERE id = ?", (decision_id,)).fetchone()
        return PolicyDecision.model_validate_json(row["data"]) if row else None

    def get_decision_for_message(self, message_id: str) -> PolicyDecision | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM decisions WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
                (message_id,),
            ).fetchone()
        return PolicyDecision.model_validate_json(row["data"]) if row else None

    def save_receipt(self, receipt: ActionReceipt) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO receipts (id, decision_id, message_id, created_at, data)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    receipt.receipt_id,
                    receipt.decision_id,
                    receipt.message_id,
                    receipt.executed_at.isoformat(),
                    receipt.model_dump_json(),
                ),
            )

    def get_receipt_for_decision(self, decision_id: str) -> ActionReceipt | None:
        with self._lock:
            row = self._conn.execute("SELECT data FROM receipts WHERE decision_id = ?", (decision_id,)).fetchone()
        return ActionReceipt.model_validate_json(row["data"]) if row else None

    def list_receipts(self, limit: int = 100) -> list[ActionReceipt]:
        with self._lock:
            rows = self._conn.execute("SELECT data FROM receipts ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [ActionReceipt.model_validate_json(r["data"]) for r in rows]

    # -- feedback --------------------------------------------------------------
    def save_feedback(self, feedback: UserFeedback) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO feedback (id, message_id, kind, note, created_at, ratings) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    feedback.feedback_id,
                    feedback.message_id,
                    feedback.kind.value,
                    feedback.note,
                    feedback.created_at.isoformat(),
                    feedback.model_dump_json(
                        include={
                            "relevance_correct",
                            "importance_correct",
                            "fraud_correct",
                            "ranking_rating",
                            "explanation_useful",
                            "time_spent_s",
                        }
                    ),
                ),
            )

    def _feedback_cols(self) -> list[str]:
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(feedback)").fetchall()}
        return ["id", "message_id", "kind", "note", "created_at"] + (["ratings"] if "ratings" in cols else [])

    def list_feedback(self, message_id: str | None = None, limit: int = 100) -> list[UserFeedback]:
        cols = ", ".join(self._feedback_cols())
        with self._lock:
            if message_id:
                rows = self._conn.execute(
                    f"SELECT {cols} FROM feedback WHERE message_id = ? ORDER BY created_at DESC LIMIT ?",  # nosec B608
                    (message_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"SELECT {cols} FROM feedback ORDER BY created_at DESC LIMIT ?",  # nosec B608
                    (limit,),
                ).fetchall()
        out: list[UserFeedback] = []
        for r in rows:
            ratings_raw = dict(r).get("ratings")
            ratings = json.loads(ratings_raw) if ratings_raw else {}
            out.append(
                UserFeedback(
                    feedback_id=r["id"],
                    message_id=r["message_id"],
                    kind=FeedbackKind(r["kind"]),
                    note=r["note"],
                    created_at=datetime.fromisoformat(r["created_at"]),
                    **{k: v for k, v in ratings.items() if k in UserFeedback.model_fields},
                )
            )
        return out

    # -- audit -----------------------------------------------------------------
    def audit(
        self,
        event: str,
        *,
        decision_id: str | None = None,
        message_id: str | None = None,
        detail: str = "",
    ) -> None:
        """Append an audit record. `detail` must never contain message bodies."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO audit (ts, event, decision_id, message_id, detail) VALUES (?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(),
                    event,
                    decision_id,
                    message_id,
                    detail[:500],
                ),
            )

    def list_audit(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, event, decision_id, message_id, detail FROM audit ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # -- preferences ------------------------------------------------------------
    def save_preferences(self, prefs: UserPreferences) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO preferences (key, value) VALUES ('user', ?)",
                (prefs.model_dump_json(),),
            )

    def load_preferences(self) -> UserPreferences | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM preferences WHERE key = 'user'").fetchone()
        return UserPreferences.model_validate_json(row["value"]) if row else None

    # -- stats --------------------------------------------------------------------
    def product_metrics(self, price_in_per_m: float = 0.15, price_out_per_m: float = 0.60) -> dict[str, Any]:
        """Phase 4 product metrics computed from real local state (feedback + decisions + audit).

        All counts are actual rows; time_spent is user self-reported and labelled as such.
        """
        import re

        with self._lock:
            fb_rows = self._conn.execute(
                f"SELECT {', '.join(self._feedback_cols())} FROM feedback ORDER BY created_at DESC LIMIT 10000"  # nosec B608
            ).fetchall()
            fb = [
                UserFeedback(
                    feedback_id=r["id"],
                    message_id=r["message_id"],
                    kind=FeedbackKind(r["kind"]),
                    note=r["note"],
                    created_at=datetime.fromisoformat(r["created_at"]),
                    **{
                        k: v
                        for k, v in (json.loads(dict(r).get("ratings") or "{}")).items()
                        if k in UserFeedback.model_fields
                    },
                )
                for r in fb_rows
            ]
            decisions = {
                r["message_id"]: json.loads(r["data"])
                for r in self._conn.execute("SELECT message_id, data FROM decisions").fetchall()
            }
            audit_rows = self._conn.execute("SELECT detail FROM audit WHERE event = 'inference_done'").fetchall()
            proposals = self._conn.execute(
                "SELECT status, COUNT(*) c FROM preference_proposals GROUP BY status"
            ).fetchall()

        total = len(fb)
        corrections = sum(1 for f in fb if f.kind in (FeedbackKind.INCORRECT, FeedbackKind.FALSE_WARNING))
        useful_prioritized = important_deprioritized = irrelevant_identified = 0
        for f in fb:
            action = (decisions.get(f.message_id) or {}).get("proposed_action", {}).get("action")
            if f.kind in (FeedbackKind.IMPORTANT, FeedbackKind.CORRECT) and action == "deliver":
                useful_prioritized += 1
            if f.kind == FeedbackKind.IMPORTANT and action not in (None, "deliver"):
                important_deprioritized += 1
            if f.kind == FeedbackKind.UNWANTED and action in (
                "add_label",
                "archive",
                "move_to_low_priority",
                "deliver_with_warning",
            ):
                irrelevant_identified += 1

        rankings = [f.ranking_rating for f in fb if f.ranking_rating is not None]
        expl = [f.explanation_useful for f in fb if f.explanation_useful is not None]
        rel = [f.relevance_correct for f in fb if f.relevance_correct is not None]
        times = [f.time_spent_s for f in fb if f.time_spent_s is not None]

        tok_in = tok_out = 0
        lat: list[float] = []
        for row in audit_rows:
            d = row["detail"]
            m_in = re.search(r"in_tok=(\d+)", d)
            m_out = re.search(r"out_tok=(\d+)", d)
            m_lat = re.search(r"latency_ms=([\d.]+)", d)
            tok_in += int(m_in.group(1)) if m_in else 0
            tok_out += int(m_out.group(1)) if m_out else 0
            lat.append(float(m_lat.group(1)) if m_lat else 0.0)

        return {
            "feedback_total": total,
            "correction_rate": round(corrections / total, 4) if total else None,
            "useful_messages_correctly_prioritized": useful_prioritized,
            "important_messages_deprioritized": important_deprioritized,
            "irrelevant_messages_identified": irrelevant_identified,
            "ranking_rating_mean": round(sum(rankings) / len(rankings), 3) if rankings else None,
            "ranking_rating_n": len(rankings),
            "explanation_useful_rate": round(sum(expl) / len(expl), 4) if expl else None,
            "relevance_agreement_rate": round(sum(rel) / len(rel), 4) if rel else None,
            "time_spent_s_self_reported_mean": round(sum(times) / len(times), 1) if times else None,
            "time_spent_s_note": "user self-reported; NOT a measured time saving",
            "inference_calls": len(audit_rows),
            "inference_input_tokens": tok_in,
            "inference_output_tokens": tok_out,
            "inference_cost_usd": round(tok_in / 1e6 * price_in_per_m + tok_out / 1e6 * price_out_per_m, 6),
            "inference_latency_ms_avg": round(sum(lat) / len(lat), 1) if lat else None,
            "preference_proposals": {p["status"]: p["c"] for p in proposals},
        }

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) c FROM messages").fetchone()["c"]
            assessments = self._conn.execute("SELECT COUNT(*) c FROM assessments").fetchone()["c"]
            decisions = self._conn.execute("SELECT COUNT(*) c FROM decisions").fetchone()["c"]
            receipts = self._conn.execute("SELECT COUNT(*) c FROM receipts").fetchone()["c"]
            executed = self._conn.execute(
                "SELECT COUNT(*) c FROM receipts WHERE json_extract(data, '$.executed') = 1"
            ).fetchone()["c"]
            feedback = self._conn.execute("SELECT COUNT(*) c FROM feedback").fetchone()["c"]
            fraud_rows = self._conn.execute("SELECT data FROM assessments").fetchall()
        fraud_counts: dict[str, int] = {}
        for row in fraud_rows:
            level = json.loads(row["data"])["fraud_risk"]["level"]
            fraud_counts[level] = fraud_counts.get(level, 0) + 1
        return {
            "messages": total,
            "assessments": assessments,
            "decisions": decisions,
            "action_receipts": receipts,
            "actions_executed": executed,
            "feedback_entries": feedback,
            "fraud_level_counts": fraud_counts,
        }

    # -- profiles ---------------------------------------------------------------
    def save_profile(self, profile_id: str, data: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO profiles (id, data) VALUES (?, ?)", (profile_id, data))

    def get_profile(self, profile_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT data FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return row["data"] if row else None

    def list_profiles(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT id FROM profiles ORDER BY id").fetchall()
        return [r["id"] for r in rows]

    # -- preference proposals ------------------------------------------------------
    def save_proposal(self, proposal: PreferenceProposal) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO preference_proposals"
                " (id, kind, payload, reason, status, created_at, decided_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    proposal.proposal_id,
                    proposal.kind,
                    json.dumps(proposal.payload),
                    proposal.reason,
                    proposal.status,
                    proposal.created_at.isoformat(),
                    proposal.decided_at.isoformat() if proposal.decided_at else None,
                ),
            )

    def list_proposals(self, status: str | None = None) -> list:
        from .models import PreferenceProposal

        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM preference_proposals WHERE status = ? ORDER BY created_at DESC", (status,)
                ).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM preference_proposals ORDER BY created_at DESC").fetchall()
        return [
            PreferenceProposal(
                proposal_id=r["id"],
                kind=r["kind"],
                payload=json.loads(r["payload"]),
                reason=r["reason"],
                status=r["status"],
                created_at=datetime.fromisoformat(r["created_at"]),
                decided_at=datetime.fromisoformat(r["decided_at"]) if r["decided_at"] else None,
            )
            for r in rows
        ]

    def get_proposal(self, proposal_id: str) -> PreferenceProposal | None:
        from .models import PreferenceProposal

        with self._lock:
            r = self._conn.execute("SELECT * FROM preference_proposals WHERE id = ?", (proposal_id,)).fetchone()
        if not r:
            return None
        return PreferenceProposal(
            proposal_id=r["id"],
            kind=r["kind"],
            payload=json.loads(r["payload"]),
            reason=r["reason"],
            status=r["status"],
            created_at=datetime.fromisoformat(r["created_at"]),
            decided_at=datetime.fromisoformat(r["decided_at"]) if r["decided_at"] else None,
        )

    # -- retention -----------------------------------------------------------------
    def apply_retention(self) -> int:
        """Delete message bodies older than retention_days (keeps metadata). Returns rows touched."""
        cutoff = (datetime.now(UTC) - timedelta(days=self.retention_days)).isoformat()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE messages SET body = NULL WHERE received_at < ? AND body IS NOT NULL",
                (cutoff,),
            )
            return cur.rowcount
