"""Exact byte join from the completed lexical ledger to installed formal tuples.

Internal developer replay for the local lexical-fold ledger.
The input row number is the type ID. The order of matching patterns is the
order of the pinned registry. A bare ending is an empty fourth TSV field.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from nabt import derivation
from tools.grammar_catalog import graded_generation, graded_endings


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _read(path, report):
    """Intern raw tokens in ID order. A value holds 2 bytes per reading."""
    index = {}
    rows, complete = sha256(), sha256()
    with path.open("rb") as source:
        head = source.readline()
        _require(head.rstrip(b"\r\n").split(b"\t")[:2] == [b"type_id", b"token"], "Bad header")
        complete.update(head)
        for i, line in enumerate(source):
            rows.update(line)
            complete.update(line)
            _require(line.endswith(b"\n"), "Incomplete row")
            number, token = line.rstrip(b"\r\n").split(b"\t", 2)[:2]
            _require(number == str(i).encode("ascii"), "Non-contiguous type IDs")
            _require(token and token not in index, "Empty or repeated type")
            token.decode("utf-8", "strict")
            index[token] = b""
    _require(len(index) == report["types"], "Type count differs from ledger report")
    _require(rows.hexdigest() == report["codebook_data_sha256"], "Codebook changed or incomplete")
    return index, complete.hexdigest()


def _join(index, catalog):
    """Exercise the forward and inverse maps for all admitted formal inputs."""
    patterns, radicals = catalog["patterns"], catalog["radicals"]
    graded_endings._buckets(patterns, radicals)  # checks the literal boundary invariant
    total_pairs = total_tuples = hits = 0
    for i, p in enumerate(patterns):
        endings = [(e.encode(), bytes((i, j))) for j, e in enumerate(["", *p["endings"]])]
        pairs = tuples = 0
        for stem, _ in graded_generation._checked_pairs(p, radicals):
            pairs += 1
            prefix = stem.encode("utf-8")
            for boundary, code in endings:
                tuples += 1
                raw = prefix + boundary
                readings = index.get(raw)
                if readings is not None:
                    index[raw] = readings + code
                    hits += 1
        _require(pairs == graded_endings._expected(p, radicals), "Incomplete radical domain")
        _require(tuples == pairs * len(endings), "Incomplete ending domain")
        total_pairs += pairs
        total_tuples += tuples
    return total_pairs, total_tuples, hits


def _hist(values):
    return {str(k): n for k, n in sorted(Counter(values).items())}


def _write(path, index, patterns):
    matched = ambiguous = cross_root = total = 0
    by_pattern = {p["id"]: {"matches": 0, "bare": 0, "explicit": 0} for p in patterns}
    by_ending = Counter({e: 0 for p in patterns for e in ["", *p["endings"]]})
    per_pattern_roots = [set() for _ in patterns]
    root_matches, root_types, n_roots, multiplicity = Counter(), Counter(), Counter(), Counter()
    checksum = sha256()
    with path.open("wb") as output:
        def emit(data):
            output.write(data)
            checksum.update(data)

        emit(b"type_id\tpattern_id\tradicals\tending\n")
        for type_id, (raw, codes) in enumerate(index.items()):
            if not codes:
                continue
            matched += 1
            surface = raw.decode("utf-8")
            roots = set()
            for pos in range(0, len(codes), 2):
                i, j = codes[pos], codes[pos+1]
                p = patterns[i]
                name = p["id"]
                ending = p["endings"][j-1] if j else ""
                stem = surface[:-1] if ending else surface
                root = derivation._recover(p, stem)
                _require(root is not None and (derivation._fill(p, root) + ending).encode() == raw,
                         "Exact UTF-8 recovery failed")
                emit(f"{type_id}\t{name}\t{root}\t{ending}\n".encode("utf-8"))
                total += 1
                by_pattern[name]["matches"] += 1
                by_pattern[name]["explicit" if ending else "bare"] += 1
                by_ending[ending] += 1
                per_pattern_roots[i].add(root)
                root_matches[root] += 1
                roots.add(root)
            root_types.update(roots)
            size = len(codes) // 2
            multiplicity[str(size)] += 1
            n_roots[str(len(roots))] += 1
            ambiguous += int(size > 1)
            cross_root += int(len(roots) > 1)
    for p, roots in zip(patterns, per_pattern_roots):
        by_pattern[p["id"]]["distinct_roots"] = len(roots)
    missing = len(index) - matched
    n_roots["0"] = multiplicity["0"] = missing
    _require(sum(root_matches.values()) == sum(by_ending.values()) == total,
             "Reading counts disagree")
    return {"types": len(index), "matched_types": matched, "unmatched_types": missing,
            "matches": total, "ambiguous_types": ambiguous, "cross_root_types": cross_root,
            "excess_readings": total - matched, "distinct_roots": len(root_types),
            "bare_matches": by_ending[""], "explicit_matches": total - by_ending[""],
            "by_pattern": by_pattern, "by_ending": dict(by_ending),
            "readings_per_type": dict(multiplicity), "distinct_roots_per_type": dict(n_roots),
            "types_per_root": _hist(root_types.values()), "matches_per_root": _hist(root_matches.values()),
            "matches_tsv_sha256": checksum.hexdigest()}


def run(directory):
    path = directory / "types.tsv"
    report_path = directory / "report.json"
    before = path.stat()
    source = report_path.read_bytes()
    report = json.loads(source)
    index, digest = _read(path, report)
    catalog = derivation.pattern_catalog()
    pairs, tuples, hits = _join(index, catalog)
    _require((pairs, tuples) == (3260232, 18924064), "Unexpected formal inventory")
    with TemporaryDirectory(dir=directory.parent, prefix="crossjoin-") as temp:
        tsv, meta = Path(temp) / "matches.tsv", Path(temp) / "matches.json"
        stats = _write(tsv, index, catalog["patterns"])
        _require(stats["matches"] == hits, "Lost readings")
        data = {"schema": "nabt.lexical-formal-join.v1", "scope": "EXACT_UTF8_ENTIRE_TYPE",
                "authority": "NONE", "semantic_license": False, "root_licensed": False,
                "normalization": "NONE", "occurrence_disambiguation": False,
                "patterns": len(catalog["patterns"]), "pairs_checked": pairs, "tuples_checked": tuples,
                "law_id": catalog["law_id"], "alphabet_id": catalog["alphabet_id"],
                "table_sha256": catalog["table_sha256"], "types_tsv_sha256": digest,
                "codebook_data_sha256": report["codebook_data_sha256"], **stats}
        meta.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                        encoding="utf-8")
        after = path.stat()
        _require((before.st_ino, before.st_size, before.st_mtime_ns) ==
                 (after.st_ino, after.st_size, after.st_mtime_ns) and report_path.read_bytes() == source,
                 "Input changed during the join")
        tsv.replace(directory / tsv.name)
        meta.replace(directory / meta.name)
    return data


if __name__ == "__main__":
    result = run(Path("artifacts/local/lexical-fold"))
    print(json.dumps({k: v for k, v in result.items() if not isinstance(v, dict)}, sort_keys=True))
