"""Evidence order v1. Internal finite calculator, never a source of authority."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Sequence

from nabt.cognitive_fde.core import EvidenceRef, Rejected, ResourceLimit, text

VERSION = 'nabt.evidence-rank.v1'
FIELDS = ('independent', 'live', 'scoped', 'opposition', 'cover', 'tie', 'floor',
          'previous', 'contrast', 'reverse', 'closed', 'checked', 'no_weaker',
          'regression', 'external_auth')


def classify(f: Sequence[int]) -> str:
    """Finite projection shared with Lean. Bits are calculated, never accepted by NTP."""
    if len(f) != len(FIELDS) or any(type(x) is not int or not 0 <= x <= (3 if i == 6 else 1)
                                   for i, x in enumerate(f)):
        raise Rejected('Malformed evidence projection')
    (independent, live, scoped, opposition, cover, tie, floor, previous, contrast,
     reverse, closed, checked, no_weaker, regression, external_auth) = f
    if opposition:
        return 'CONFLICT'
    if not (independent and live and scoped) or floor < 2:
        return 'SEARCH'
    if tie or not cover or not previous:
        return 'DEFER'
    if floor == 3 and closed and checked and no_weaker and regression and external_auth:
        return 'CERTAIN'
    return 'PREFERRED' if contrast and not reverse else 'DEFER'


@dataclass(frozen=True)
class Witness:
    """Pinned reviewed unit. The owner supplies these, never an external payload."""
    ref: EvidenceRef
    origin: str
    source_hash: str
    covers: frozenset[str]
    ceil: int
    cost: int
    depth: int
    external: bool
    not_derived: bool
    scope_ok: bool
    hash_ok: bool
    model_generated: bool
    approved: bool
    live: bool
    blockers: frozenset[str] = frozenset()
    favours: frozenset[str] = frozenset()

    def __post_init__(self):
        text(self.origin)
        text(self.source_hash)
        if not isinstance(self.ref, EvidenceRef):
            raise Rejected('Exact witness revision required')
        for items in (self.covers, self.blockers, self.favours):
            if type(items) is not frozenset:
                raise Rejected('Immutable obligations required')
            for key in items:
                text(key)
        if any(type(n) is not int or n < 0 for n in (self.ceil, self.cost, self.depth)) or self.ceil > 3:
            raise Rejected('Invalid ceiling, cost or depth')
        if any(type(x) is not bool for x in (self.external, self.not_derived, self.scope_ok, self.hash_ok,
                                            self.model_generated, self.approved, self.live)):
            raise Rejected('Typed checks required')

    def valid(self, proposer, record_hash):
        return (self.external and self.not_derived and self.scope_ok and self.hash_ok
                and self.origin != proposer and self.source_hash != record_hash
                and not self.model_generated and self.approved and self.live)


def assess(required, pool, *, proposer, record_hash, rivals=frozenset(),
           direct=False, opposition=False, reverse=False, previous=False):
    """Exact cover of one conjunctive claim, including support for known atoms.

    Enumerate all cheapest plans. No model score, assumed grants, writer, or
    shortcut from an empty gap. The bounded owner has no adoption credential.
    """
    text(proposer)
    text(record_hash)
    if any(type(x) is not bool for x in (direct, opposition, reverse, previous)):
        raise Rejected('Typed comparison checks required')
    if not required or type(required) is not frozenset or type(rivals) is not frozenset:
        raise Rejected('Explicit immutable claim required')
    for key in required | rivals:
        text(key)
    pool = tuple(sorted(pool, key=lambda w: w.ref))
    if len({w.ref.id for w in pool}) != len(pool):
        raise Rejected('Duplicate witness or stale revision')
    valid = [w for w in pool if w.valid(proposer, record_hash)]
    clean = [w for w in valid if not w.blockers and w.covers & required]
    missing = required.difference(*(w.covers for w in clean))
    best, plans = None, []
    if not missing:
        if len(clean) > 16:
            raise ResourceLimit('Exact witness cover exceeds 16 candidates')
        for size in range(1, len(clean) + 1):
            for group in combinations(clean, size):
                if required.difference(*(w.covers for w in group)):
                    continue
                cost = (size, sum(w.cost for w in group), sum(w.depth for w in group))
                if best is None or cost < best:
                    best, plans = cost, []
                if cost == best:
                    plans.append(group)
            if plans:
                break
    selected = plans[0] if len(plans) == 1 else ()
    ceiling = min((w.ceil for w in selected), default=0)
    comparisons = {r: [w.ref.id for w in selected if r in w.favours] for r in sorted(rivals)}
    contrast = direct and bool(comparisons) and all(comparisons.values())
    # Refuse to manufacture verification, regression, authorization or exhaustive closure.
    features = (1, 1, 1, int(opposition), 1, 0, ceiling, int(previous), int(contrast),
                int(reverse), 0, 0, 0, 0, 0)
    action = classify(features) if selected else ('CONFLICT' if opposition else 'DEFER')
    return dict(action=action, required=sorted(required), missing=sorted(missing),
                invalid=[w.ref.id for w in pool if w not in valid],
                blocked={w.ref.id: sorted(w.blockers) for w in valid if w.blockers},
                minima=[[w.ref.id for w in p] for p in plans],
                revisions={w.ref.id: w.ref.revision for w in pool},
                cost=list(best) if best else None, tie=len(plans) > 1,
                selected=[w.ref.id for w in selected], ceiling=ceiling if selected else None,
                comparisons=comparisons, contrast=contrast, reverse=reverse, previous=previous,
                opposition=opposition, local_irredundant=bool(selected), can_adopt=False)
