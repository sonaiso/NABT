"""Exact, role-neutral census for the installed A116 single-word machine.

A band is a number of encoded carrier/mark pairs. A long-vowel extension
consumes a pair but no new consonant. All counts start at state zero.
Only the two existing final-state predicates decide terminal acceptance.
"""
from collections import Counter
from itertools import product

from nabt.alphabet import ALPHABET_ID, ALPHABET_SIZE, CARRIERS, HARAKAT, LAW_ID, cell_parts
from nabt.codec import encode_cells
from nabt.errors import NabtError
from nabt.machine import DEAD_STATE, Machine

_CELLS = range(ALPHABET_SIZE)
_STILL = tuple(a for a in _CELLS if cell_parts(a)[1] == HARAKAT.index("ْ"))
_MOVING = tuple(a for a in _CELLS if a not in _STILL)
_WEAK = "اوي"


def _require(condition):
    if not condition:
        raise NabtError("CENSUS_MISMATCH", "Installed shape partitions disagree", status="DEFER")


def _final(frontier, owner):
    return sum(n for q, n in frontier.items() if owner.final(q))


def _advance(frontier, alphabet, owner):
    # Equal exit states share continuations. Keep the dead state in the
    # frontier so the cardinality before admission is checked independently.
    following = Counter()
    for q, n in frontier.items():
        for a in alphabet:
            following[owner.transition(q, a)[0]] += n
    return following


def _bands(wasl, waqf):
    result = {}
    raw = moving = Counter({0: 1})
    for length in (1, 2, 3):
        raw = _advance(raw, _CELLS, waqf)
        moving = _advance(moving, _MOVING, waqf)
        _require(sum(raw.values()) == len(_CELLS) ** length)
        _require(sum(moving.values()) == len(_MOVING) ** length)
        result[f"{length}c"] = {
            "raw": sum(raw.values()), "moving_only": sum(moving.values()),
            "wasl": _final(raw, wasl), "waqf": _final(raw, waqf),
            "moving_wasl": _final(moving, wasl), "moving_waqf": _final(moving, waqf)}
    return result


def _pairs(wasl, waqf, band):
    # Weak spelling and repeated carriers are overlapping surface properties.
    # Neither diagnoses a weak or geminate etymological root.
    classes = {}
    for a, b in product(_CELLS, repeat=2):
        left, right = cell_parts(a)[0], cell_parts(b)[0]
        weak = left in _WEAK or right in _WEAK
        name = ("weak_doubled" if weak else "doubled_only") if left == right else (
            "weak_only" if weak else "neither")
        row = classes.setdefault(name, Counter(raw=0, wasl=0, waqf=0))
        q = waqf.transition(waqf.transition(0, a)[0], b)[0]
        row["raw"] += 1
        row["wasl"] += int(wasl.final(q))
        row["waqf"] += int(waqf.final(q))
    for field in ("raw", "wasl", "waqf"):
        _require(sum(r[field] for r in classes.values()) == band[field])
    for row in classes.values():
        row["carrier_pairs"], remainder = divmod(row["raw"], len(HARAKAT) ** 2)
        _require(not remainder)
    return {"weak_spelling": _WEAK, "disjoint": {k: dict(v) for k, v in classes.items()}}


def _families(wasl, waqf):
    # Disjoint first extensions. The same silent carrier can be a coda or
    # a long vowel, depending on the preceding short mark and owner state.
    rows = {}
    starts = {"": Counter({0: 1})}
    examples = {"": {0: ()}}
    for shape, parent in (("CV", ""), ("CVV", "CV"), ("CVC", "CV"),
                          ("CVVC", "CVV"), ("CVCC", "CVC"), ("CVVCC", "CVVC")):
        following = Counter()
        witnesses = {}
        dead = rerouted = candidates = 0
        for q, mass in starts[parent].items():
            alphabet = _MOVING if not parent else _STILL
            if shape == "CVV":
                alphabet = [a for a in alphabet if waqf.transition(q, a)[1] == 0]
                _require(len(alphabet) == 1)
            for a in alphabet:
                target, cost = waqf.transition(q, a)
                candidates += mass
                if target == DEAD_STATE:
                    dead += mass
                elif shape == "CVC" and not cost:
                    rerouted += mass
                else:
                    _require(cost == int(shape != "CVV"))
                    following[target] += mass
                    witnesses.setdefault(target, examples[parent][q] + (a,))
        starts[shape] = following
        examples[shape] = witnesses
        total = sum(following.values())
        _require(total > 0 and total + dead + rerouted == candidates)
        word = min(witnesses.values())
        grade = shape.count("C")
        rank = waqf.rank(word)
        _require(waqf.unrank(grade, rank) == word)
        rows[shape] = {
            "parent": parent or None, "candidates": candidates, "dead": dead,
            "rerouted_to_CVV": rerouted, "wasl": _final(following, wasl),
            "waqf": _final(following, waqf),
            "example": {"cells": list(word), "number": str(encode_cells(word)),
                        "weight": grade, "rank_waqf": str(rank)}}
        _require(rows[shape]["waqf"] == total)
    _require(rows["CVC"]["rerouted_to_CVV"] == rows["CVV"]["waqf"])
    return rows


def census():
    """Fresh data only. Neither lexical evidence nor a caller-controlled gate."""
    waqf, wasl = Machine("waqf"), Machine("wasl")
    families = _families(wasl, waqf)
    bands = _bands(wasl, waqf)
    initial = families["CV"]["waqf"]
    _require(initial == bands["1c"]["waqf"] == bands["1c"]["wasl"])
    quota = {}
    for mode in ("waqf", "wasl"):
        both = bands["2c"]["moving_" + mode]
        _require(bands["2c"][mode] == both + families["CVV"][mode] + families["CVC"][mode])
        quota[mode] = {"CCVV": 0, "CVCV": both, "CVVC": families["CVVC"][mode],
                       "VCCV": 0, "VCVC": 0, "VVCC": 0}
    return {
        "schema": "nabt.graded-census.v1", "alphabet_id": ALPHABET_ID, "law_id": LAW_ID,
        "table_sha256": waqf.table_sha256, "scope": "ISOLATED_WORD_SHAPES",
        "authority": "NONE", "complete_arabic": False, "entry_state": 0,
        "cells": {"carriers": len(CARRIERS), "marks": len(HARAKAT), "raw": len(_CELLS),
                  "moving": len(_MOVING), "still": len(_STILL), "initial": initial},
        "still_extension": {"raw": len(_CELLS) * len(_STILL),
                            "invalid_onset": (len(_CELLS) - initial) * len(_STILL),
                            "dead_after_onset": families["CVC"]["dead"],
                            "CVV": families["CVV"]["waqf"], "CVC": families["CVC"]["waqf"]},
        "band_unit": "ENCODED_CARRIER_AND_MARK", "bands": bands, "families": families,
        "carrier_pairs": _pairs(wasl, waqf, bands["2c"]), "quota_2c2v": quota,
    }
