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


def iter_short():
    """One record per marked 1c/2c address, including all rejected addresses.

    A literal Maqayis heading match is keyed on two written carriers, even
    when the second carrier is a long-vowel extension. Only the written
    hamza seat is folded. This does not supply missing vowels or radicals.
    """
    from itertools import product
    from nabt.alphabet import CARRIERS, render_word
    from . import graded_morphology

    _, blocks = graded_morphology._maqayis()
    heads = {}
    for b in blocks:
        if len(b.heading) <= 2:
            key = b.heading.translate(graded_morphology.verb_sources.SEATS)
            heads.setdefault(key, []).append({"heading": b.heading, "span": [b.start_byte, b.end_byte],
                                             "sha256": b.block_sha256})
    owners = {mode: Machine(mode) for mode in ("wasl", "waqf")}
    by_mode = {mode: _index(owner)[0] for mode, owner in owners.items()}
    for width in (1, 2):
        for cells in product(range(ALPHABET_SIZE), repeat=width):
            key = "".join(CARRIERS[c // 4] for c in cells)
            modes = {}
            for mode, owner in owners.items():
                analysis = owner.analyse(cells)
                shape = "+".join(p["shape"] for p in graded_segments.project_analysis(analysis)) if analysis.licensed else None
                modes[mode] = {"family": shape, "weight": analysis.consonant_weight,
                               "exit": analysis.final_state, "failure": analysis.failure_code,
                               "roles": by_mode[mode].get(shape, {}).get(cells, [])}
            yield {"cells": list(cells), "surface": render_word(cells), "number": str(encode_cells(cells)),
                   "carrier_key": key, "maqayis_heading_candidates": heads.get(key, []), "modes": modes,
                   "weak_carrier": bool(set(key) & set("اوي")), "doubled": width == 2 and key[0] == key[1],
                   "root_licensed": False, "role_licensed": False}


def short_inventory():
    counts = {mode: {} for mode in ("wasl", "waqf")}
    seen, headed, raw = set(), set(), 0
    for row in iter_short():
        raw += 1
        seen.add(row["carrier_key"])
        headings = row["maqayis_heading_candidates"]
        headed.update(b["heading"] for b in headings)
        for mode, result in row["modes"].items():
            band = str(len(row["cells"])) + "c"
            key = result["family"] or "BLOCKED"
            bucket = counts[mode].setdefault(band, {}).setdefault(key, Counter())
            bucket["raw"] += 1
            bucket["heading_candidate"] += int(bool(headings))
            bucket["role_candidate"] += int(bool(result["roles"]))
            bucket["both"] += int(bool(result["roles"] and headings))
    return {"marked_addresses": raw, "carrier_keys": len(seen), "matched_headings": len(headed),
            "scope": "LITERAL_CARRIERS_WITH_HAMZA_SEAT_FOLDING", "modes": counts,
            "role_license": False, "root_license": False}
