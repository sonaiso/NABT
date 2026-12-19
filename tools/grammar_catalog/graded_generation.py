"""Offline exhaustion of installed derivation templates before endings.

The comparison uses exact code points. It confers no dictionary, occurrence,
semantic or root license. No rule chooses between shared spellings.
"""
from collections import Counter, defaultdict
from itertools import product

from nabt import derivation
from nabt.errors import NabtError

SCHEMA = "nabt.graded-generation.v1"


def _checked_pairs(pattern, radicals):
    """Exercise the owner's domain, forward map and inverse on every input."""
    for letters in product(radicals, repeat=pattern["arity"]):
        root = "".join(letters)
        if not derivation._root_ok(root, pattern):
            continue
        stem = derivation._fill(pattern, root)
        if derivation._recover(pattern, stem) != root:
            raise NabtError("DERIVATION_ROUND_TRIP_FAILED", "A generated stem lost its radicals",
                            status="DEFER", details={"pattern": pattern["id"], "root": root,
                                                     "stem": stem})
        yield stem, root


def _exhaust(patterns, radicals):
    # Erase every possible radical, including *literal* radical letters.
    # Equal output strings must have the same remaining marks and positions.
    # A successful left inverse ensures injectivity within a single template,
    # so only buckets with multiple templates need a table of spellings.
    buckets = defaultdict(list)
    for pattern in patterns:
        key = tuple(None if type(t) is int or t in radicals else t for t in pattern["tokens"])
        buckets[key].append(pattern)

    by_pattern = {p["id"]: {"pairs": 0, "ambiguous_stems": 0} for p in patterns}
    histogram, collisions = Counter(), Counter()
    examples = {}
    cross_root = with_endings = 0
    for group in buckets.values():
        readings = defaultdict(list)
        for pattern in group:
            name = pattern["id"]
            count = 0
            for stem, root in _checked_pairs(pattern, radicals):
                count += 1
                if len(group) > 1:
                    readings[stem].append((name, root))
            by_pattern[name]["pairs"] = count
            with_endings += count * (1 + len(set(pattern["endings"])))
            if len(group) == 1:
                histogram[1] += count
        for stem, choices in readings.items():
            histogram[len(choices)] += 1
            if len(choices) == 1:
                continue
            for name, _ in choices:
                by_pattern[name]["ambiguous_stems"] += 1
            different = len({root for _, root in choices}) > 1
            cross_root += int(different)
            key = tuple(name for name, _ in choices), different
            collisions[key] += 1
            if key not in examples and len(examples) < 16:
                examples[key] = {"stem": stem, "readings": [
                    {"pattern": name, "root": root} for name, root in choices]}
    pairs = sum(row["pairs"] for row in by_pattern.values())
    recovered = sum(n * count for n, count in histogram.items())
    if recovered != pairs:
        raise NabtError("DERIVATION_CENSUS_FAILED", "Stem counts lost a reading", status="DEFER")
    distinct = sum(histogram.values())
    return {"patterns": len(patterns), "pairs": pairs, "recovered": recovered,
            "distinct_stems": distinct, "ambiguous_stems": distinct - histogram[1],
            "cross_root_stems": cross_root, "excess_readings": pairs - distinct,
            "max_multiplicity": max(histogram, default=0),
            "multiplicity_histogram": {str(n): count for n, count in sorted(histogram.items())},
            "by_pattern": by_pattern,
            "collision_classes": [{"patterns": list(names), "different_roots": different,
                                   "stems": count}
                                  for (names, different), count in sorted(collisions.items())],
            "examples": list(examples.values()),
            "calculated_triples_including_empty_ending": with_endings}


def audit():
    """Replay the pinned catalog. Ending triples are calculated, not replayed."""
    catalog = derivation.pattern_catalog()
    return {"schema": SCHEMA, "law_id": catalog["law_id"], "table_sha256": catalog["table_sha256"],
            "alphabet_id": catalog["alphabet_id"], "scope": "INSTALLED_FORMAL_STEMS_BEFORE_ENDINGS",
            "authority": "NONE", "complete_arabic": False, "root_licensed": False,
            **_exhaust(catalog["patterns"], catalog["radicals"])}
