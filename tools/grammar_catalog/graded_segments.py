"""State-sensitive A116 syllable projection. Word boundary is never an atom."""
from collections import Counter
from functools import lru_cache

from nabt.alphabet import CARRIERS, STATE_NAMES, cell_parts
from nabt.codec import append_numbers, decode_number, encode_cells, pack_cells, unpack_cells
from nabt.errors import NabtError, natural
from nabt.machine import DEAD_STATE, Machine, STATE_COUNT
from .graded_count import projection

# Law.group after mapping the canonical carrier into the installed SLGE order.
# These 15 contact classes are versioned model primitives, not measurements.
GROUPS = ("ءها", "عح", "غخ", "ق", "ك", "جشي", "ض", "ل", "ن", "ر", "طدت", "زسص", "ظذث", "ف", "بمو")
PLACE = {letter: i for i, group in enumerate(GROUPS) for letter in group}
FAMILIES = ("CV", "CVV", "CVC", "CVVC", "CVCC", "CVVCC")
MODES = ("ibtida", "wasl", "fasl", "waqf")


def _require(condition):
    if not condition:
        raise NabtError("INCONSISTENT_SYLLABLE", "Cannot restore the typed transition", status="DEFER")


def separator(exit_state):
    """Nabt.Law.rawStep q 116 is a boundary action outside the word codec."""
    q = natural(exit_state, "boundary_state", maximum=STATE_COUNT - 1)
    if 1 <= q <= 4 or 67 <= q < DEAD_STATE:
        return 37
    if 6 <= q < 35:
        return q + 32
    return DEAD_STATE


def atom_role(atom, cost):
    if atom % 4 != 3:
        return "CV"
    return "V" if cost == 0 else "C"


def layer(atom):
    carrier, index = cell_parts(atom)
    return {"cell": atom, "bits7": format(atom, "07b"), "carrier": carrier,
            "carrier_id": atom // 4, "mark": STATE_NAMES[index], "mark_id": index,
            "place_group": PLACE[carrier], "weak_spelling": carrier in "اوي"}


def fibers():
    """Partition each cell's 97 incoming contexts, keeping state identifiers."""
    _require(set(PLACE) == set(CARRIERS) and sum(map(len, GROUPS)) == len(CARRIERS))
    m = Machine()
    data = []
    for a in range(116):
        contexts = {k: [] for k in ("CV", "V", "C", "BLOCKED")}
        for q in range(STATE_COUNT):
            target, cost = m.transition(q, a)
            contexts["BLOCKED" if target == DEAD_STATE else atom_role(a, cost)].append(q)
        data.append(dict(layer(a), contexts=contexts, initial=m.transition(0, a)[0] != DEAD_STATE))
    return data


@lru_cache(maxsize=STATE_COUNT)
def _continuations(q):
    m = Machine()
    counts = Counter()
    for a in range(116):
        target, cost = m.transition(q, a)
        counts["BLOCKED" if target == DEAD_STATE else atom_role(a, cost)] += 1
    return tuple(sorted(counts.items()))


def project_analysis(analysis):
    """Cut before the next onset only after the exact whole path succeeds."""
    if analysis.start_state != 0 or not analysis.licensed:
        raise NabtError("NO_WORD_LICENSE", "A separate suffix cannot license a word")
    parts, active = [], []
    for step in analysis.trace:
        slot = atom_role(step.cell, step.weight_delta)
        if slot == "CV" and active:
            parts.append(active)
            active = []
        active.append((step, slot))
    if active:
        parts.append(active)
    result = []
    restored_number = 0
    weight = 0
    for group in parts:
        first, last = group[0][0], group[-1][0]
        shape = "".join(piece for _, piece in group)
        _require(shape in FAMILIES and (shape not in ("CVCC", "CVVCC") or
                 (analysis.mode == "waqf" and last.position + 1 == len(analysis.cells))))
        cells = analysis.cells[first.position:last.position + 1]
        number = encode_cells(cells)
        restored_number = append_numbers(restored_number, number)
        weight += shape.count("C")
        result.append({"shape": shape, "cell_span": [first.position, last.position + 1],
                       "entry": first.state_before, "exit": last.state_after,
                       "weight": shape.count("C"), "number": str(number), "cells": list(cells),
                       "slot_contributions": [piece for _, piece in group]})
    _require(decode_number(restored_number) == analysis.cells and weight == analysis.consonant_weight)
    return result


def inspect(cells, mode):
    """An isolated word with an explicit endpoint. No following word is inferred."""
    if type(mode) is not str or mode not in MODES:
        raise ValueError("Unknown boundary")
    # At onset report the live standalone path, with both endings independently.
    m = Machine("wasl" if mode in ("wasl", "fasl") else "waqf")
    a = m.analyse(cells)
    framed = pack_cells(a.cells)
    _require(unpack_cells(framed) == a.cells)
    follow = separator(a.final_state)
    boundary = {"requested": mode, "entry": 0, "exit": a.final_state,
                "ibtida": bool(a.trace and a.trace[0].state_after != DEAD_STATE),
                "wasl": Machine("wasl").final(a.final_state),
                "waqf": Machine("waqf").final(a.final_state),
                "fasl": follow != DEAD_STATE, "separator_exit": follow,
                "following_word_checked": False}
    allowed = a.licensed and boundary[mode]
    trace = []
    classes = projection()[0]
    for step in a.trace:
        q = step.state_after
        trace.append(dict(layer(step.cell), index=step.position, entry=step.state_before,
                          exit=q, counting_class=classes[q], cost=step.weight_delta,
                          slot="BLOCKED" if q == DEAD_STATE else atom_role(step.cell, step.weight_delta),
                          next_cell_counts=dict(_continuations(q))))
        if q == DEAD_STATE:
            break
    return {"scope": "PROJECTED_WORD_SHAPE", "table_sha256": m.table_sha256,
            "boundary": boundary, "analysis": a.as_dict(), "bits_frame": framed.hex(),
            "number": str(encode_cells(a.cells)), "steps": trace,
            "admitted": allowed, "syllables": project_analysis(a) if allowed else []}
