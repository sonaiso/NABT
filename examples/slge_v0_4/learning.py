"""Tiny transparent learned proposer for SLGE transition fixtures.

It predicts a coarse proposal label from fixture/invariant text only. It cannot
license a claim; the contract gate below requires independent typed evidence.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

ALLOWED_STATUSES = {"LICENSED", "SELECTED", "SUCCEEDED"}
BLOCKED_STATUSES = {"REJECTED", "DEFERRED", "BLOCKED"}


def tokenize(text: str) -> list[str]:
    # Keep ASCII identifiers from this versioned governance CSV. Arabic input
    # needs a separately evaluated tokenizer and is intentionally not claimed.
    return re.findall(r"[a-zA-Z0-9]+", text.lower().replace("_", " "))


def gate_label(status: str) -> str:
    if status in ALLOWED_STATUSES:
        return "ALLOW_PROPOSAL"
    if status in BLOCKED_STATUSES:
        return "BLOCK_PROPOSAL"
    return "UNKNOWN_STATUS"


@dataclass(frozen=True)
class Proposal:
    label: str
    confidence: float
    model: str = "multinomial_nb_v0.1"
    status: str = "PROPOSED"


class MultinomialNaiveBayes:
    """Standard-library multinomial NB; probabilities are proposals only."""

    def __init__(self, alpha: float = 1.0):
        if alpha <= 0:
            raise ValueError("alpha must be positive")
        self.alpha = alpha
        self.class_docs: Counter[str] = Counter()
        self.word_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.vocab: set[str] = set()
        self.total_words: Counter[str] = Counter()
        self.classes: list[str] = []

    def fit(self, rows: Iterable[dict[str, str]]) -> "MultinomialNaiveBayes":
        for row in rows:
            label = gate_label(row["expected_status"])
            if label == "UNKNOWN_STATUS":
                continue
            self.class_docs[label] += 1
            # Exclude transition id, stage, polarity and expected status to
            # avoid direct label leakage; use only fixture/invariant evidence.
            tokens = tokenize(row.get("input_fixture", "") + " " + row.get("expected_invariant", ""))
            self.word_counts[label].update(tokens)
            self.total_words[label] += len(tokens)
            self.vocab.update(tokens)
        self.classes = sorted(self.class_docs)
        return self

    def predict(self, row: dict[str, str], abstain_below: float = 0.55) -> Proposal:
        if not self.classes:
            return Proposal("ABSTAIN", 0.0)
        tokens = tokenize(row.get("input_fixture", "") + " " + row.get("expected_invariant", ""))
        n_docs = sum(self.class_docs.values())
        logps: dict[str, float] = {}
        v = max(len(self.vocab), 1)
        for label in self.classes:
            prior = math.log(self.class_docs[label] / n_docs)
            denom = self.total_words[label] + self.alpha * v
            likelihood = sum(math.log((self.word_counts[label][t] + self.alpha) / denom)
                             for t in tokens if t in self.vocab)
            logps[label] = prior + likelihood
        maxlog = max(logps.values())
        exps = {k: math.exp(vv - maxlog) for k, vv in logps.items()}
        z = sum(exps.values())
        label = max(self.classes, key=lambda k: (exps[k], k))
        confidence = exps[label] / z
        if confidence < abstain_below:
            return Proposal("ABSTAIN", confidence)
        return Proposal(label, confidence)


@dataclass(frozen=True)
class LicenseVector:
    parsed: bool
    typed: bool
    scoped: bool
    evidence: str  # SUPPORTED, UNKNOWN, REFUTED, CONFLICT
    rule_valid: bool
    causal_identified: bool = False
    authority: bool = False
    guards_passed: bool = False
    witnesses_live: bool = True


def authorize(kind: str, license: LicenseVector) -> tuple[bool, str]:
    """Deterministic gates; a model Proposal is deliberately not an input."""
    if not license.parsed:
        return False, "missing_or_unlicensed_parse"
    if not license.typed:
        return False, "type_gate_failed"
    if not license.scoped:
        return False, "scope_gate_failed"
    if not license.witnesses_live:
        return False, "witness_revoked"
    if license.evidence != "SUPPORTED":
        return False, f"evidence_{license.evidence.lower()}"
    if not license.rule_valid:
        return False, "rule_gate_failed"
    if kind == "causal" and not license.causal_identified:
        return False, "causal_not_identified"
    if kind == "execute":
        if not license.authority:
            return False, "authority_missing"
        if not license.guards_passed:
            return False, "guard_failed"
    if kind not in {"fact", "causal", "execute"}:
        return False, "unknown_claim_kind"
    return True, "licensed_for_declared_kind_and_scope"
