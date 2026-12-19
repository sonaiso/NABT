"""Audit the installed contact law against byte-addressed dictionary examples.

A proposed break neither inserts a separator into a spelling nor relaxes the
word machine. It preserves the counterexample and replays both pieces.
"""
from collections import Counter
import re

from nabt.errors import NabtError
from nabt.machine import Machine
from tools.lexical_training import verb_sources as sources
from . import graded_segments as sg, graded_surface as surface

PIN = "6a82de0e56251c699aefa4e2851e5f7abe5fa4841c0edcc6249c2a98180c6989"


def _tokens(raw):
    pos = 0
    for i, line in enumerate(raw.splitlines(keepends=True), 1):
        if i > 1:
            fields = line.rstrip(b"\r\n").split(b"\t")
            if len(fields) != 8:
                raise ValueError("Unexpected Lane row")
            for column, name in ((5, "key"), (7, "masadir")):
                start = pos + sum(len(s)+1 for s in fields[:column])
                for m in re.finditer(rb"\S+", fields[column]):
                    span = [start + m.start(), start + m.end()]
                    if raw[slice(*span)] != m[0]:
                        raise ValueError("Dictionary span mismatch")
                    yield m[0].decode(), {"line": i, "column": name, "entry": fields[2].decode(),
                                         "utf8_span": span}
        pos += len(line)


def review(proposal, mode):
    # This independent data check applies only to the exact marked spelling
    # of an attestation, never a root, an unmarked key or a similar spelling.
    if mode != "wasl" or proposal["code"] != "INSTALLED_PROPOSAL":
        return None
    text, cells = proposal["source"], proposal["cells"]
    machine = Machine(mode)
    result = machine.analyse(cells)
    k = result.blocking_step
    if result.licensed or not k or not (67 <= result.trace[k].state_before < 96):
        return None
    if cells[k] % 4 == 3 or not machine.analyse(cells[:k]).licensed or not machine.analyse(cells[k:]).licensed:
        return None
    if surface.project(text, mode) != proposal:
        return None
    first, second = sg.layer(cells[k-1]), sg.layer(cells[k])
    if (first["carrier"] == second["carrier"] or first["place_group"] != second["place_group"]
            or first["weak_spelling"] or second["weak_spelling"]):
        return None
    try:
        raw = sources.checked(sources.LANE, PIN)
        refs = [ref for token, ref in _tokens(raw) if token == text]
    except (ValueError, OSError):
        return {"status": "DEFER", "pending": ["DICTIONARY_UNAVAILABLE_OR_CHANGED"]}
    if not refs:
        return None
    left, right = (sg.inspect(xs, mode) for xs in (cells[:k], cells[k:]))
    pieces = left["syllables"] + right["syllables"]
    if [a for s in pieces for a in s["cells"]] != cells:
        raise NabtError("CONTACT_REPLAY", "Break changed the underlying cells")
    return {"status": "CONTACT_HYPOTHESIS", "authority": "NONE", "word_licensed": False,
            "source": sources.LANE, "source_sha256": PIN, "references": refs,
            "cut": k, "entry": result.trace[k].state_before, "exit": result.trace[k].state_after,
            "shapes": [part["shape"] for part in pieces], "left": left, "right": right,
            "pending": ["INDEPENDENT_CONTACT_RULE_REVIEW", "LEXICAL_READING_IN_CONTEXT"]}


def audit():
    raw = sources.checked(sources.LANE, PIN)
    data = list(_tokens(raw))
    report = {"source": sources.LANE, "source_sha256": PIN, "rows": len(raw.splitlines())-1,
              "occurrences": len(data), "distinct_spellings": len(set(w for w, _ in data)),
              "scope": "ISOLATED_LEMMA_AND_MASDAR_PROBES", "held_out": False, "modes": {}}
    for mode in ("wasl", "waqf"):
        machine = Machine(mode)
        counts = Counter()
        failed = []
        for word, ref in data:
            p = surface.project(word, mode)
            if p["status"] != "PROJECTED":
                counts[p["status"] + "_" + p["code"]] += 1
            elif machine.analyse(p["cells"]).licensed:
                counts["PASS_" + p["code"]] += 1
            else:
                counts["SHAPE_BLOCKED"] += 1
                probe = review(p, mode)
                failed.append({"source": word, "reference": ref, "cells": p["cells"],
                               "contact": {k: v for k, v in probe.items() if k not in ("left", "right")}
                               if probe else None})
        report["modes"][mode] = {"counts": dict(counts), "failures": failed}
    return report
