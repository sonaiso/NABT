"""Offline compatibility join for the local lexical-fold ledger.

A witness deletes only installed combining marks from the generated text,
preserving all written marks, their original order and the carrier positions.
Optional bare/seat alternatives are flagged independently. No normalization,
case assignment, automatic selection or lexical authority is involved.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata

from nabt import derivation

SEATS = frozenset("أإؤئ")
FOLD = {c: "ء" for c in SEATS}
MARKS = frozenset("ٌٍَُِّْ")
HEADER = b"type_id\tpattern_id\tradicals\tcarrier_profile\tendings_json\texact_ending_json\n"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def clusters(symbols):
    bases, marks = [], []
    for s in symbols:
        if type(s) is str and unicodedata.category(s).startswith("M"):
            if not bases:
                raise ValueError("Mark without carrier")
            marks[-1] += s
        else:
            bases.append(s)
            marks.append("")
    return bases, marks


def subsets(text):
    """All order-preserving ways to omit zero or more expected marks."""
    return {"".join(c for c, keep in zip(text, mask) if keep)
            for mask in product((False, True), repeat=len(text))}


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def compile_patterns(patterns):
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for i, p in enumerate(patterns):
        bases, marks = clusters(p["tokens"])
        require(all(set(m) <= MARKS for m in marks) and all(e in MARKS for e in p["endings"]),
                "Unexpected mark in registry")
        require(marks[-1] == "" and all(len(e) == 1 for e in p["endings"]),
                "Expected zero or one final boundary mark")
        fixed = tuple(k for k, b in enumerate(bases) if type(b) is str)
        key = tuple(FOLD.get(bases[k], bases[k]) for k in fixed)
        root_slots = tuple(bases.index(k) for k in range(p["arity"]))
        allowed = tuple(subsets(m) for m in marks[:-1])
        endings = ("", *p["endings"])
        suffixes = {e: ((e,) if e else endings) for e in endings}
        suffixes = {e: (opts, compact(opts)) for e, opts in suffixes.items()}
        groups[len(bases)][fixed][key].append((i, p, bases, root_slots, allowed, suffixes))
    return groups


def candidates(token, groups):
    letters, supplied = clusters(token)
    length = len(letters)
    if length not in groups:
        return
    projected = tuple(FOLD.get(c, c) for c in letters)
    possible = []
    for fixed, bucket in groups[length].items():
        possible.extend(bucket.get(tuple(projected[k] for k in fixed), ()))
    for _, p, bases, slots, allowed, suffixes in sorted(possible):
        if supplied[-1] not in suffixes or any(m not in options for m, options in zip(supplied, allowed)):
            continue
        root = "".join(projected[k] for k in slots)
        if not derivation._root_ok(root, p):
            continue
        folded = False
        for actual, b in zip(letters, bases):
            expected = root[b] if type(b) is int else b
            if actual != expected:
                if (actual == "ء" and expected in SEATS) or (expected == "ء" and actual in SEATS):
                    folded = True
                else:
                    break
        else:
            endings, packed = suffixes[supplied[-1]]
            yield p, root, "HAMZA_SEAT" if folded else "LITERAL", endings, packed


def replay(token, generated, profile):
    """Independent subsequence check on actual emitted Unicode, not the index.

    Advancing across a skipped source carrier or moving a written mark past a
    carrier is impossible. All generated characters skipped must be marks.
    """
    i = 0
    folded = False
    for actual in token:
        while i < len(generated) and generated[i] != actual and generated[i] in MARKS:
            i += 1
        if i == len(generated):
            return False
        expected = generated[i]
        if actual != expected:
            if not ((actual == "ء" and expected in SEATS) or (actual in SEATS and expected == "ء")):
                return False
            folded = True
        i += 1
    return (profile == ("HAMZA_SEAT" if folded else "LITERAL")
            and all(c in MARKS for c in generated[i:]))


def _stream(directory, out, catalog, exact):
    groups = compile_patterns(catalog["patterns"])
    source_hash, result_hash, exact_hash = sha256(), sha256(), sha256()
    rows_hist, tuples_hist, roots_hist, suffix_hist = Counter(), Counter(), Counter(), Counter()
    by_pattern = {p["id"]: Counter() for p in catalog["patterns"]}
    by_profile = {"LITERAL": Counter(), "HAMZA_SEAT": Counter()}
    by_ending = Counter()
    distinct_roots, sampled = set(), set()
    types = covered = exact_rows = exact_types = literal = seat = cross = ambiguous = 0
    rows = options = multi_options = conflicts = 0
    with (directory / "types.tsv").open("rb") as data, (directory / "matches.tsv").open("rb") as checks:
        header = next(data)
        require(header.startswith(b"type_id\ttoken\t"), "Unexpected codebook schema")
        source_hash.update(header)
        header = next(checks)
        require(header == b"type_id\tpattern_id\tradicals\tending\n", "Unexpected strict match schema")
        exact_hash.update(header)
        out.write(HEADER)
        result_hash.update(HEADER)
        for i, line in enumerate(data):
            source_hash.update(line)
            type_id, raw, _ = line.split(b"\t", 2)
            require(type_id == str(i).encode(), "Out-of-order type ID")
            token = raw.decode("utf-8", "strict")
            types += 1
            roots, profiles = set(), set()
            nr = nt = ne = 0
            for p, root, profile, endings, packed in candidates(token, groups):
                name = p["id"]
                stem = derivation._fill(p, root)
                require(derivation._recover(p, stem) == root, "Lost generated root")
                matching = None
                for ending in endings:
                    generated = stem + ending
                    if not replay(token, generated, profile):
                        conflicts += 1
                        raise ValueError("Incompatible mark or carrier survived the index")
                    if generated.encode("utf-8") == raw:
                        require(profile == "LITERAL" and matching is None, "Ambiguous exact ending")
                        matching = ending
                        strict = f"{i}\t{name}\t{root}\t{ending}\n".encode()
                        require(checks.readline() == strict, "Exact subset differs from matches.tsv")
                        exact_hash.update(strict)
                        ne += 1
                    key = (name, profile, bool(ending))
                    if key not in sampled:
                        sample = derivation.generate_derivation(root, name, ending=ending)
                        require(sample["surface"] == generated and sample["stem"] == stem,
                                "Public generator disagreement")
                        sampled.add(key)
                    by_ending[ending] += 1
                row = f"{i}\t{name}\t{root}\t{profile}\t{packed}\t{compact(matching)}\n".encode()
                out.write(row)
                result_hash.update(row)
                roots.add(root)
                profiles.add(profile)
                nr += 1
                nt += len(endings)
                suffix_hist[str(len(endings))] += 1
                for counter in (by_profile[profile], by_pattern[name]):
                    counter["rows"] += 1
                    counter["tuples"] += len(endings)
                    counter["exact"] += int(matching is not None)
            distinct_roots.update(roots)
            covered += bool(nr)
            literal += "LITERAL" in profiles
            seat += "HAMZA_SEAT" in profiles
            exact_types += bool(ne)
            exact_rows += ne
            cross += len(roots) > 1
            ambiguous += nr > 1
            multi_options += nt > 1
            rows += nr
            options += nt
            rows_hist[str(nr)] += 1
            tuples_hist[str(nt)] += 1
            roots_hist[str(len(roots))] += 1
        require(not checks.read(1), "Missing strict match")
    require(source_hash.hexdigest() == exact["types_tsv_sha256"] and types == exact["types"],
            "Codebook changed")
    require(exact_hash.hexdigest() == exact["matches_tsv_sha256"]
            and exact_rows == exact["matches"] and exact_types == exact["matched_types"],
            "Strict match count or hash differs")
    require(sum(by_ending.values()) == options == sum(v["tuples"] for v in by_pattern.values()),
            "Lost compatible alternative")
    return {"types": types, "compatible_types": covered, "unmatched_types": types-covered,
            "literal_carrier_types": literal, "seat_only_types": covered-literal,
            "types_with_seat_candidate": seat, "exact_types": exact_types,
            "additional_types": covered-exact_types, "exact_tuples": exact_rows,
            "rows": rows, "tuples": options, "conditional_tuples": options-exact_rows,
            "distinct_roots": len(distinct_roots), "ambiguous_pattern_types": ambiguous,
            "ambiguous_tuple_types": multi_options, "cross_root_types": cross,
            "rows_per_type": rows_hist, "tuples_per_type": tuples_hist,
            "distinct_roots_per_type": roots_hist, "endings_per_row": suffix_hist,
            "by_ending": by_ending, "by_pattern": by_pattern, "by_profile": by_profile,
            "verification": {"strict_subset_replayed": exact_rows, "raw_surface_checks": options,
                             "conflicts": conflicts, "public_generator_samples": len(sampled)},
            "types_tsv_sha256": source_hash.hexdigest(), "matches_tsv_sha256": exact_hash.hexdigest(),
            "compatible_tsv_sha256": result_hash.hexdigest()}


def run(directory):
    catalog = derivation.pattern_catalog()
    strict = json.loads((directory / "matches.json").read_bytes())
    require(catalog["table_sha256"] == strict["table_sha256"], "Different pattern registry")
    info = {"schema": "nabt.compatible-formal-join.v1", "authority": "NONE",
            "semantic_license": False, "root_licensed": False, "occurrence_disambiguation": False,
            "scope": "ENTIRE_TOKEN_WITH_ORDER_PRESERVING_OMISSION_OF_GENERATED_MARKS",
            "normalization": "NONE", "omittable_generated_marks": sorted(MARKS),
            "seat_alternative": "Only bare ء versus one of أ إ ؤ ئ. No seat-to-seat replacement.",
            "exact_ending_json": "null means conditional only. Empty string denotes a bare ending.",
            "alphabet_id": catalog["alphabet_id"], "law_id": catalog["law_id"],
            "table_sha256": catalog["table_sha256"], "patterns": len(catalog["patterns"])}
    with TemporaryDirectory(dir=directory.parent, prefix="partialmatch-") as temp:
        tsv, meta = Path(temp) / "compatible.tsv", Path(temp) / "compatible.json"
        with tsv.open("wb") as out:
            info.update(_stream(directory, out, catalog, strict))
        meta.write_text(json.dumps(info, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        tsv.replace(directory / tsv.name)
        meta.replace(directory / meta.name)
    return info


if __name__ == "__main__":
    data = run(Path("artifacts/local/lexical-fold"))
    print(json.dumps({k: v for k, v in data.items() if not isinstance(v, dict)}))
    print(data["by_profile"], data["verification"])
