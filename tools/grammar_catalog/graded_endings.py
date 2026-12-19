"""Exhaust installed (pattern, radicals, literal boundary) triples offline.

Strings are compared exactly, without supplying missing vowels or resolving
lexical roles. The four boundary checks use only transparent A116 spellings
with an independent word onset. No following word or pronunciation is inferred.
"""
from collections import Counter, defaultdict

from nabt import alphabet, derivation
from nabt.errors import NabtError
from nabt.machine import DEAD_STATE, STATE_COUNT, Machine
from . import graded_generation, graded_segments

SCHEMA = "nabt.graded-endings.v1"


def _require(condition, detail):
    if not condition:
        raise NabtError("DERIVATION_ENDING_AUDIT_FAILED", detail, status="DEFER")


def _expected(pattern, radicals):
    """Independent cardinalities for the two installed radical predicates."""
    if pattern["root_domain"] == "radicals28_shape_only":
        return len(radicals) ** pattern["arity"]
    _require(pattern["root_domain"] == "sound_triliteral_distinct" and pattern["arity"] == 3,
             "Unrecognized radical predicate")
    n = len(set(radicals) - set("وءي"))
    return n * n * (n - 1)


def _buckets(patterns, radicals):
    marks = {e for p in patterns for e in p["endings"]}
    _require(bool(radicals) and len(set(radicals)) == len(radicals)
             and set(radicals) <= set(alphabet.CARRIERS), "Expected distinct radical carriers")
    _require(all(len(e) == 1 for e in marks) and not marks.intersection(radicals),
             "Boundaries must be single non-radical characters")
    groups = defaultdict(list)
    for p in patterns:
        _require(len(set(p["endings"])) == len(p["endings"]), "Repeated ending")
        _require(p["tokens"][-1] not in marks, "Stem can end in a boundary mark")
        # Consequently equal surfaces imply equal endings, equal stems and
        # equal keys here, including when a fixed letter matches a radical.
        key = tuple(None if type(t) is int or t in radicals else t for t in p["tokens"])
        groups[key].append(p)
    return groups, marks


def _profiles(key, radicals, endings):
    # parse_word tests carrier/mark positions. Substituting one allowed
    # radical carrier for another cannot change this representation test.
    sample = "".join(radicals[0] if t is None else t for t in key)
    result = {}
    for ending in endings:
        try:
            alphabet.parse_word(sample + ending)
        except NabtError as exc:
            if exc.status != "DEFER":
                raise
            result[ending] = exc.code
        else:
            result[ending] = None
    return result


def _strict_reader():
    """Index the installed cell and transition maps once for the hot loop."""
    machine = Machine("wasl")
    cells = {alphabet.render_word((a,)): a for a in range(alphabet.ALPHABET_SIZE)}
    steps = tuple({pair: machine.transition(q, a)[0] for pair, a in cells.items()}
                  for q in range(STATE_COUNT))

    def read(surface):
        first = q = steps[0][surface[:2]]
        for i in range(2, len(surface), 2):
            q = steps[q][surface[i:i+2]]
        return first != DEAD_STATE, q

    return read


def _strict_summary(exits, deferred, total, distinct):
    wasl, waqf = Machine("wasl"), Machine("waqf")
    strict = sum(exits.values())
    _require(strict + sum(deferred.values()) == distinct, "Unclassified spelling")
    by_mode = dict.fromkeys(graded_segments.MODES, 0)
    for (started, q), count in exits.items():
        # Same standalone conditions as graded_segments.inspect.
        by_mode["ibtida"] += count * (started and waqf.final(q))
        by_mode["wasl"] += count * wasl.final(q)
        by_mode["fasl"] += count * (wasl.final(q) and graded_segments.separator(q) != DEAD_STATE)
        by_mode["waqf"] += count * waqf.final(q)
    return {"alphabet_id": alphabet.ALPHABET_ID, "law_id": alphabet.LAW_ID,
            "table_sha256": wasl.table_sha256, "following_word_checked": False,
            "tuples": total, "distinct_surfaces": strict, "deferred_distinct": dict(deferred),
            "by_mode": {mode: {"admitted_distinct": n, "blocked_distinct": strict - n}
                        for mode, n in by_mode.items()}}


def audit():
    """Exercise every literal ending, including the unmarked alternative."""
    catalog = derivation.pattern_catalog()
    patterns, radicals = catalog["patterns"], catalog["radicals"]
    groups, marks = _buckets(patterns, radicals)
    read = _strict_reader()
    hist = {e: Counter() for e in ("", *sorted(marks))}
    by_pattern, examples = {}, {}
    exits, deferred = Counter(), Counter()
    expected = tested = pairs = cross_root = strict = 0
    for key, group in groups.items():
        frequency = Counter(e for p in group for e in ("", *p["endings"]))
        profiles = _profiles(key, radicals, frequency)
        shared = defaultdict(list)
        for p in group:
            name = p["id"]
            endings = ("", *p["endings"])
            roots = checked = 0
            expected_roots = _expected(p, radicals)
            expected += expected_roots * len(endings)
            for stem, root in graded_generation._checked_pairs(p, radicals):
                roots += 1
                for ending in endings:
                    surface = stem + ending
                    last = surface[-1:]
                    if last in marks:
                        restored, boundary = surface[:-1], last
                    else:
                        restored, boundary = surface, ""
                    # _checked_pairs has replayed _recover(p, stem) == root.
                    # Reuse that result only after exact source recovery.
                    if restored != stem or boundary != ending:
                        raise NabtError("DERIVATION_BOUNDARY_LOST", "Literal ending did not replay",
                                        status="DEFER", details={"pattern": name, "root": root,
                                                                 "ending": ending, "surface": surface})
                    checked += 1
                    if frequency[ending] > 1:
                        readings = shared[surface]
                        readings.append((name, root))
                        if len(readings) > 1:
                            continue
                    reason = profiles[ending]
                    if reason is None:
                        exits[read(surface)] += 1
                    else:
                        deferred[reason] += 1
            _require(roots == expected_roots and checked == roots * len(endings),
                     "Incomplete pattern domain")
            pairs += roots
            tested += checked
            by_pattern[name] = {"pairs": roots, "tuples": checked}
            for e in endings:
                if profiles[e] is None:
                    strict += roots
                if frequency[e] == 1:
                    hist[e][1] += roots
        for surface, readings in shared.items():
            e = surface[-1:] if surface[-1:] in marks else ""
            hist[e][len(readings)] += 1
            if len(readings) > 1:
                different = len({root for _, root in readings}) > 1
                cross_root += int(different)
                group_id = tuple(name for name, _ in readings), different, bool(e)
                if group_id not in examples and len(examples) < 16:
                    examples[group_id] = {"surface": surface, "ending": e,
                                          "readings": [{"pattern": name, "root": root}
                                                       for name, root in readings]}
    by_ending = {e: {"tuples": sum(k * n for k, n in h.items()), "distinct_surfaces": sum(h.values()),
                     "ambiguous_surfaces": sum(h.values()) - h[1]} for e, h in hist.items()}
    histogram = sum(hist.values(), Counter())
    recovered = sum(k * n for k, n in histogram.items())
    distinct = sum(histogram.values())
    _require(recovered == tested == expected, "Tuple count mismatch")
    return {"schema": SCHEMA, "law_id": catalog["law_id"], "table_sha256": catalog["table_sha256"],
            "alphabet_id": catalog["alphabet_id"], "scope": "INSTALLED_LITERAL_ENDINGS",
            "authority": "NONE", "complete_arabic": False, "root_licensed": False,
            "patterns": len(patterns), "pairs": pairs, "expected_tuples": expected,
            "tuples": tested, "recovered": recovered, "distinct_surfaces": distinct,
            "ambiguous_surfaces": distinct - histogram[1], "cross_root_surfaces": cross_root,
            "excess_readings": tested - distinct, "by_pattern": by_pattern, "by_ending": by_ending,
            "multiplicity_histogram": {str(k): n for k, n in sorted(histogram.items())},
            "examples": list(examples.values()),
            "strict_a116": _strict_summary(exits, deferred, strict, distinct)}
