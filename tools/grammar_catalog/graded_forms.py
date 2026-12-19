"""Lazy A116 shape inventory and sparse links to installed proposal rows.

Family indices are zero-based in cell order, independent of Machine.rank.
Only complete template projections can address a cell tuple. No partial
spelling, internal substring or candidate role licenses the whole word.
"""
from collections import Counter
from functools import lru_cache

from nabt.alphabet import ALPHABET_ID, ALPHABET_SIZE, LAW_ID, parse_word
from nabt.codec import encode_cells
from nabt.errors import NabtError
from nabt.machine import DEAD_STATE, Machine
from . import graded_roles, graded_segments, graded_surface
from .graded_census import census

FAMILIES = (*graded_segments.FAMILIES, "CV+CV", "CV+CV+CV")
SCHEMA = "nabt.graded-forms.v1"


def _runs(machine, family):
    """Each fixed slot sequence defines an acyclic traversal of the word law."""
    slots = tuple(s for unit in family.split("+") for s in ("CV", *unit[2:]))

    @lru_cache(maxsize=None)
    def edges(q, slot):
        result = []
        for cell in range(ALPHABET_SIZE):
            target, cost = machine.transition(q, cell)
            if target != DEAD_STATE and graded_segments.atom_role(cell, cost) == slot:
                result.append((cell, target))
        return tuple(result)

    def visit(q, prefix):
        if len(prefix) == len(slots):
            if machine.final(q):
                yield prefix
            return
        for a, target in edges(q, slots[len(prefix)]):
            yield from visit(target, prefix + (a,))

    yield from visit(0, ())


def _template(text, mode):
    """The strict encoding takes priority. A projection never overwrites it."""
    try:
        return parse_word(text), "STRICT_A116", ()
    except NabtError as error:
        if error.status != "DEFER":
            return (), error.code, ()
    bridge = graded_surface.project(text, mode)
    return tuple(bridge["cells"] or ()), bridge["code"], tuple(bridge["pending"])


def _index(machine):
    """Replay the source once and parse each distinct spelling once per call."""
    rows = graded_roles.inventory(include_rows=True)["rows"]
    templates = {}
    classifications = {}
    index = {family: {} for family in FAMILIES}
    skipped = Counter()
    for row in rows:
        text = row["template"]
        if text not in templates:
            templates[text] = _template(text, machine.mode)
        cells, coding, pending = templates[text]
        if not cells:
            skipped[coding] += 1
            continue
        if cells not in classifications:
            analysis = machine.analyse(cells)
            classifications[cells] = "+".join(
                s["shape"] for s in graded_segments.project_analysis(analysis)
            ) if analysis.licensed else None
        family = classifications[cells]
        if family not in index:
            skipped["OUTSIDE_FAMILIES" if family else "SHAPE_BLOCKED"] += 1
            continue
        guide = row.get("a116_guide")
        if guide and parse_word(guide) != cells:
            raise NabtError("GUIDE_MISMATCH", "Guide disagrees with template projection", status="DEFER")
        kind = row["witness"]["kind"]
        candidate = {
            "row": row["row"], "template": text, "role": row["role"],
            "coding": coding, "projection_pending": list(pending), "a116_guide": guide,
            "source_kind": kind, "authored_guide": kind in ("passage", "governor_guide", "affix_guide"),
            "requirements": list(row["requirements"]), "witness": row["witness"]}
        index[family].setdefault(cells, []).append(candidate)
    return index, len(rows), dict(sorted(skipped.items()))


def iter_forms(family, mode="waqf"):
    """Internal replay stream. A displayed witness may require a host or context."""
    if type(family) is not str or family not in FAMILIES:
        raise ValueError("Unknown fixed A116 family")
    owner = Machine(mode)
    matches = _index(owner)[0][family]
    for position, cells in enumerate(_runs(owner, family)):
        yield {"family": family, "family_index": position, "mode": mode,
               "alphabet_id": ALPHABET_ID, "law_id": LAW_ID, "cells": list(cells),
               "number": str(encode_cells(cells)), "weight": family.count("C"),
               "candidates": matches.get(cells, []), "authority": "NONE", "role_licensed": False}


def inventory(mode="waqf"):
    """Count distinct forms by role and report proposal-row multiplicities separately."""
    owner = Machine(mode)
    index, total, skipped = _index(owner)
    counts = census()
    report = {}
    for family, matches in index.items():
        if family in counts["families"]:
            size = counts["families"][family][mode]
        else:
            size = counts["bands"][f"{family.count('C')}c"]["moving_" + mode]
        roles = Counter()
        by_role = Counter()
        by_coding = Counter()
        by_kind = Counter()
        for candidates in matches.values():
            roles.update({c["role"] for c in candidates})
            by_role.update(c["role"] for c in candidates)
            by_coding.update(c["coding"] for c in candidates)
            by_kind.update(c["source_kind"] for c in candidates)
        report[family] = {
            "forms": size, "witnessed_forms": len(matches), "unwitnessed_forms": size - len(matches),
            "witness_rows": sum(by_role.values()), "role_counts": dict(sorted(roles.items())),
            "rows_by_role": dict(sorted(by_role.items())), "rows_by_coding": dict(sorted(by_coding.items())),
            "rows_by_source_kind": dict(sorted(by_kind.items()))}
    if (sum(r["witness_rows"] for r in report.values()) + sum(skipped.values()) != total
            or any(r["unwitnessed_forms"] < 0 for r in report.values())):
        raise NabtError("COVERAGE_MISMATCH", "Role accounting incomplete", status="DEFER")
    return {"schema": SCHEMA, "alphabet_id": ALPHABET_ID, "law_id": LAW_ID,
            "scope": "ISOLATED_WORD_SHAPES", "table_sha256": owner.table_sha256,
            "mode": mode, "authority": "NONE", "role_licensed": False, "complete_arabic": False,
            "role_inventory_rows": total, "excluded_rows": skipped, "families": report}
