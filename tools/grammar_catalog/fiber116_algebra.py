"""Finite evidence-guarded Horn closure and the minimum future-observable quotient.

Atoms and gates are owner-compiled. A negative guard tests only an explicit external
blocker in the current snapshot. Absence of an atom is never a negative premise.
"""
from functools import lru_cache
from hashlib import sha256
import json


def _signature(plan):
    vocabulary = tuple(sorted(plan['vocabulary']))
    if len(vocabulary) != len(set(vocabulary)) or len(vocabulary) > 12:
        raise ValueError('Evidence budget or duplicate witness')
    facts = tuple(sorted(map(tuple, plan['facts'])))
    active = {key for _, key in facts} | set(plan['present'])
    if not active.issubset(vocabulary):
        raise ValueError('Unbound witness')
    rules = tuple((r['head'], tuple(r['requires']), tuple(r['needs']), tuple(r['blockers']))
                  for r in plan['rules'])
    if len(rules) > 32 or any((set(a) | set(b)) - set(vocabulary) for _, _, a, b in rules):
        raise ValueError('Unbound guard or oversized finite rule program')
    return vocabulary, facts, tuple(sorted(active)), rules, plan['goal']


def _close(program, live):
    _, facts, _, rules, goal = program
    reached = {atom for atom, key in facts if key in live}
    layers = [sorted(reached)]
    # Every productive round adds at least one previously absent rule head.
    for _ in range(len(rules) + 1):
        new = {out for out, req, need, forbid in rules
               if reached.issuperset(req) and live.issuperset(need) and live.isdisjoint(forbid)}
        if new.issubset(reached):
            positive, negative = goal in reached, '!' + goal in reached
            status = (('DEFER', 'BLOCKED'), ('LICENSED', 'CONFLICT'))[positive][negative]
            return status, layers
        layers.append(sorted(new - reached))
        reached.update(new)
    raise RuntimeError('Unreachable closure bound')


def _partition(keys):
    ids = {}
    return tuple(ids.setdefault(key, len(ids)) for key in keys)


@lru_cache(maxsize=32)
def _quotient(program):
    # Commands remove or restore only witnesses of the initial snapshot.
    _, _, active, _, _ = program
    bits = tuple(1 << i for i in range(len(active)))
    universe = range(1 << len(active))
    statuses = tuple(_close(program, {w for w, bit in zip(active, bits) if m & bit})[0]
                     for m in universe)
    partition = _partition(statuses)
    trace = [1 + max(partition)]
    while True:
        nxt = _partition((partition[m], tuple((partition[m & ~b], partition[m | b])
                                               for b in bits)) for m in universe)
        if nxt == partition:
            break
        if max(nxt) <= max(partition):
            raise RuntimeError('Unstable refinement')
        partition = nxt
        trace.append(1 + max(nxt))
    certificate = json.dumps([active, statuses, partition], separators=(',', ':')).encode()
    return statuses, partition, tuple(trace), sha256(certificate).hexdigest()


def compute(plan, withdraw):
    program = _signature(plan)
    vocabulary, _, active, _, _ = program
    if set(withdraw) - set(active) or len(withdraw) != len(set(withdraw)):
        raise ValueError('Unknown, absent or repeated withdrawal')
    live = set(active) - set(withdraw)
    mask = sum(1 << i for i, key in enumerate(active) if key in live)
    states, classes, steps, digest = _quotient(program)
    status, layers = _close(program, live)
    if states[mask] != status:
        raise RuntimeError('Quotient disagrees with closure')
    # A shortest proof for this decision is different from a minimum machine
    # preserving all future answers. Never report the empty DEFER as evidence.
    candidates = [m for m, decision in enumerate(states)
                  if status != 'DEFER' and (m & mask) == m and decision == status]
    minimum = min(map(int.bit_count, candidates), default=None)
    best = [m for m in candidates if m.bit_count() == minimum]
    def decode(m):
        return [w for i, w in enumerate(active) if m & (1 << i)]
    return dict(status=status, stages=layers, live=sorted(live), absent=sorted(set(vocabulary)-live),
                withdrawn=sorted(withdraw),
                minimum_for_current_verdict=dict(size=minimum, count=len(best),
                    example=decode(best[0]) if best else None),
                future=dict(observation='verdict', commands='remove/restore initially present IDs',
                    snapshots=len(states), states=steps[-1], refinement=list(steps),
                    current=classes[mask], certificate_sha256=digest))

