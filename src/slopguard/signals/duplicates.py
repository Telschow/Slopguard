"""Near-duplicate / template detection across messages in the same scan.

Uses token-shingle Jaccard similarity against previously seen messages.
Missing history is never treated as negative evidence.
"""

from __future__ import annotations

import re

from ..models import Evidence, MessageEnvelope, Signal

_TOKEN_RE = re.compile(r"[a-z0-9äöüßáéíóúñ]+")
SIMILARITY_THRESHOLD = 0.85


def _shingles(text: str, k: int = 5) -> set[tuple[str, ...]]:
    tokens = _TOKEN_RE.findall(text.lower())
    if len(tokens) < k:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def _jaccard(a: set[tuple[str, ...]], b: set[tuple[str, ...]]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class DuplicateIndex:
    """Accumulates normalized bodies seen during one scan run."""

    def __init__(self) -> None:
        self._seen: dict[str, set[tuple[str, ...]]] = {}

    def add(self, message_id: str, text: str) -> None:
        self._seen[message_id] = _shingles(text)

    def most_similar(self, text: str) -> tuple[str | None, float]:
        shingles = _shingles(text)
        best_id: str | None = None
        best_score = 0.0
        for mid, other in self._seen.items():
            score = _jaccard(shingles, other)
            if score > best_score:
                best_score = score
                best_id = mid
        return best_id, best_score


def check_duplicates(envelope: MessageEnvelope, index: DuplicateIndex | None) -> list[Signal]:
    if index is None:
        return []
    other_id, score = index.most_similar(envelope.body_text)
    if other_id and score >= SIMILARITY_THRESHOLD:
        return [
            Signal(
                signal_id="duplicate.near_duplicate",
                category="duplicate",
                description="Message is nearly identical to another message in this batch",
                evidence=[
                    Evidence(
                        source="shingle_similarity",
                        detail=f"Jaccard similarity {score:.2f} with {other_id}",
                    )
                ],
                severity="moderate",
                limitations="Detects mass-sent templates within a batch; says nothing about authorship.",
            )
        ]
    return []
