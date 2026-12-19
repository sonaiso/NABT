"""Internal NTP observation on the immutable NABT word machine.

Only cardinality factors through the quotient. All labelled transitions,
ranks, identities and source-relative grades retain the actual state.
"""
from collections import Counter
from functools import lru_cache

from nabt.alphabet import render_word
from nabt.codec import encode_cells, pack_cells
from nabt.errors import NabtError, natural, resource_limit
from nabt.machine import MAX_WEIGHT, STATE_COUNT, Machine, compose_effects
from tools.lexical_training import graded_observer
from tools.lexical_training.ntp_recursive import source

# First representative of each Lean class, in Lean order. No second law table.
REPRESENTATIVES = (0, 1, 2, 4, 35, 6, 8, 38, 40, 67, 69, 83, 5)


def _derive(waqf, wasl):
    states = range(STATE_COUNT)
    edges = tuple(tuple(waqf.transition(q, a) for a in range(116)) for q in states)
    flags = tuple((waqf.final(q), wasl.final(q)) for q in states)

    def row(q, keys):
        counts = Counter((cost, keys[t]) for t, cost in edges[q])
        return tuple((c, t, n) for (c, t), n in sorted(counts.items()))

    # Refine by the multiset of costs and terminal observations. Then verify
    # stability against *class* destinations, for every state in each fiber.
    signatures = tuple((flags[q], row(q, flags)) for q in states)
    names = {signatures[q]: i for i, q in enumerate(REPRESENTATIVES)}
    if len(names) != 13 or any(s not in names for s in signatures):
        raise NabtError("CLASS_PARTITION", "Law does not induce the checked partition", status="DEFER")
    classes = tuple(names[s] for s in signatures)
    rows = tuple(row(q, classes) for q in REPRESENTATIVES)
    if any(row(q, classes) != rows[classes[q]] for q in states):
        raise NabtError("CLASS_UNSTABLE", "A state has different successor counts", status="DEFER")
    return classes, rows, tuple(flags[q] for q in REPRESENTATIVES)


@lru_cache(maxsize=1)
def projection():
    return _derive(Machine("waqf"), Machine("wasl"))


@lru_cache(maxsize=2 * (3 * MAX_WEIGHT + 3) * (MAX_WEIGHT + 1) * len(REPRESENTATIVES), typed=True)
def _count(wasl, fuel, weight, i):
    _, rows, flags = projection()
    total = int(weight == 0 and flags[i][int(wasl)])
    if fuel:
        for cost, target, multiplicity in rows[i]:
            if cost <= weight:
                total += multiplicity * _count(wasl, fuel - 1, weight - cost, target)
    return total


def cardinality(machine, weight, state=0):
    natural(weight, "consonant_weight")
    if weight > MAX_WEIGHT:
        raise resource_limit("Count exceeds the installed grade budget", maximum_weight=MAX_WEIGHT)
    fuel = 3 * weight + machine.pot(state)  # pot validates the exact state
    return _count(machine.mode == "wasl", fuel, weight, projection()[0][state])


def validate(inputs):
    if type(inputs) is not dict or set(inputs) not in (
            {"text", "mode", "split"}, {"packed_hex", "mode", "split"}):
        raise ValueError("Expected one canonical source, mode and cell split")
    machine = Machine(inputs["mode"])
    text, cells, kind = source({k: v for k, v in inputs.items() if k in ("text", "packed_hex")})
    # Empty left/right is the identity effect, not an attested empty word.
    split = natural(inputs["split"], "split", maximum=len(cells))
    return machine, text, cells, kind, split


def disposition(accepted, weight):
    """Only called on a checked analysis. Scores and lexical labels are out of scope."""
    if not accepted:
        return "UNLICENSED_SHAPE"
    return "DEFER" if weight > MAX_WEIGHT else "COUNTED"


def execute(inputs):
    machine, text, cells, kind, split = validate(inputs)
    prefix = machine.effect(cells[:split])
    suffix = machine.effect(cells[split:])
    whole = compose_effects(prefix, suffix)  # verifies every state and the retained payload
    exact = machine.analyse(cells)
    q = prefix.destinations[0]
    w = whole.weights[0]
    remaining = suffix.weights[q]
    if (whole.cells != cells or whole.destinations[0] != exact.final_state
            or w != prefix.weights[0] + remaining or w != sum(t.weight_delta for t in exact.trace)):
        raise NabtError("EFFECT_MISMATCH", "Composition disagrees with the owner", status="DEFER")
    cut = len(render_word(cells[:split]).encode("utf-8"))
    result = {"schema": "nabt.graded-count.v1", "scope": "WORD_SHAPE",
              "authority": "NO_SEMANTIC_PROMOTION", "neural_selection_permitted": False,
              "world_truth_established": False, "grammar_certified": False,
              "pending": ["LEXICAL_EVIDENCE", "LICENSED_TREE", "REALIZATION_CONTRACTS"],
              "source_kind": kind, "text": text, "packed_hex": pack_cells(cells).hex(),
              "numeric_code": str(encode_cells(cells)), "table_sha256": machine.table_sha256,
              "analysis": exact.as_dict(), "split": split,
              "text_utf8_spans": [[0, cut], [cut, len(text.encode("utf-8"))]],
              "prefix_state": q, "prefix_weight": prefix.weights[0],
              "suffix_weight": remaining, "count": None, "suffix_count": None, "rank": None,
              "observation": graded_observer.predict(cells)}
    status = disposition(exact.licensed, w)
    if status == "UNLICENSED_SHAPE":
        return dict(result, status=status, reason=exact.failure_code)
    if status == "DEFER":
        return dict(result, status=status, reason="RESOURCE_LIMIT", maximum_weight=MAX_WEIGHT)
    count = cardinality(machine, w)
    tail = cardinality(machine, remaining, q)
    rank = machine.rank(cells)
    if (w != exact.consonant_weight or count != machine.count(w)
            or tail != machine.count(remaining, q) or not tail or rank >= count
            or machine.unrank(w, rank) != cells):
        raise NabtError("GRADE_MISMATCH", "Exact replay failed", status="DEFER")
    return dict(result, status=status, count=str(count), suffix_count=str(tail),
                rank=str(rank), prefix_class=projection()[0][q],
                suffix_fuel=3 * remaining + machine.pot(q))
