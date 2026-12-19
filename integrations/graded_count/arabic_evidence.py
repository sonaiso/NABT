"""Reproduce the finite audit. Never import reports as premises at runtime."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from tools.grammar_catalog import (
    graded_arabic as owner, graded_census, graded_contacts, graded_forms,
    graded_generation, graded_morphology, graded_roles, graded_segments, graded_surface,
)

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "evidence/graded_count/arabic_closure.json"
VERSE = ROOT / "tools/grammar_catalog/data/ayat_al_dayn/source.txt"
EXAMPLES = ("يَدٌ خَدٌّ دَمٌ أَخٌ عَمٌّ أَبٌ أُمٌّ هَذَا أُولَئِكَ الَّذِي مَنْ مَا لَمْ لَنْ لَا لَوْلَا مَتَى أَيْنَ أَمْسِ أَمَامَ "
            "غَاقِ صَهْ كَتَبَ كُتِبَ يَكْتُبُ اُكْتُبْ مَكْتُوبٌ كَاتِبٌ قَالَ رَمَى دَحْرَجَ أَحْمَدُ نَجْشٌ").split()


def _verse():
    raw = VERSE.read_bytes()
    words = raw.decode().split()
    result = {"sha256": sha256(raw).hexdigest(), "source": VERSE.relative_to(ROOT).as_posix(),
              "occurrences": len(words), "distinct_spellings": len(set(words)), "held_out": False,
              "scope": "DEVELOPMENT_WORDS_AT_INDEPENDENT_ONSET", "modes": {}}
    for mode in ("wasl", "waqf"):
        primary, hypotheses, gaps = Counter(), Counter(), []
        admitted = 0
        for index, token in enumerate(words):
            p = graded_surface.project(token, mode)
            main = owner._reading(p, mode)
            primary[main["status"]] += 1
            candidates = [owner._reading(x, mode) for x in graded_surface.alternatives(p)]
            if main["status"] == "HYPOTHESIS":
                hypotheses[p["code"]] += 1
            for alt in candidates:
                if alt["status"] == "HYPOTHESIS":
                    hypotheses[alt["projection"]["code"]] += 1
            accepted = [r for r in (main, *candidates) if r["status"] in ("HYPOTHESIS", "SEGMENTED")]
            admitted += int(bool(accepted))
            if main["status"] != "SEGMENTED":
                gaps.append({"index0": index, "token": token, "owner_status": main["status"],
                             "reason": p["code"], "proposals": [
                                 {"code": r["projection"]["code"], "pending": r["projection"]["pending"],
                                  "cells": r["projection"]["cells"], "shapes": [s["shape"] for s in r["syllables"]]}
                                 for r in accepted]})
        result["modes"][mode] = {"primary": dict(primary), "with_possible_path": admitted,
                                 "conditional_profiles": dict(hypotheses), "requiring_review": gaps}
    return result


def _example(text):
    r = owner.execute({"text": text, "mode": "wasl"})
    roles, morph = r["roles"] or {}, r["morphology"] or {}
    return {"text": text, "status": r["status"], "projection": r["projection"]["code"],
            "number": (r["path"] or {}).get("number"), "shapes": [s["shape"] for s in r["syllables"]],
            "role_rows": [{"id": h["row"], "role": h["role"]} for h in roles.get("alternatives", [])],
            "root_proposals": [h["root"] for h in morph.get("root_candidates", [])],
            "licensed_root": r["root_licensed"], "blocked_by": r["stages"]["root"]["blocked_by"]}


def report():
    roles = graded_roles.inventory()
    for row in graded_segments.fibers():
        cell = roles["cells"][str(row["cell"])]
        cell["context_counts"] = {k: len(v) for k, v in row.pop("contexts").items()}
        cell["atom"] = row
    generation = graded_generation.audit()
    morphology = graded_morphology.inventory()
    if sum(d["formal_input_pairs"] for d in morphology["generator_domains"]) != generation["recovered"]:
        raise ValueError("Template count and generation audit disagree")
    return {"schema": "nabt.graded-arabic-audit.v1", "semantic_license": False,
            "scope": "PINNED_CATALOGS_AND_DEVELOPMENT_PROBES", "complete_arabic": False,
            "weights_updated": False, "selection_permitted": False, "census": graded_census.census(),
            "contact_classes": list(graded_segments.GROUPS), "cell_roles": roles,
            "short_forms": graded_forms.short_inventory(),
            "form_roles": {mode: graded_forms.inventory(mode) for mode in ("wasl", "waqf")},
            "morphology": morphology, "generation": generation, "lane": graded_contacts.audit(),
            "development_verse": _verse(), "examples_wasl": [_example(t) for t in EXAMPLES],
            "structural_facts_only": owner._ledger(owner._structural())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check committed report byte for byte")
    args = parser.parse_args()
    payload = (json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if args.check:
        if TARGET.read_bytes() != payload:
            raise SystemExit("The Arabic audit differs from the recorded evidence")
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_bytes(payload)
    print(sha256(payload).hexdigest(), TARGET.relative_to(ROOT))
