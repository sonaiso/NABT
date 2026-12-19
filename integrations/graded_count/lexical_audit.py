"""Internal replay of the six pinned UTF-8 dictionary deposits.

Keep gap bytes independent of all morphology. The reversible layer includes
each occurrence, its exact source coordinate, and its payload dictionary.
The four word observations and the four literal mask counts are separate.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import Struct
import unicodedata

from tools.grammar_catalog import graded_bytes as codec, graded_partial, graded_word_check

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE_MAP = HERE / "lexical_sources.json"
REPORT = ROOT / "evidence/graded_count/lexical_fold.json"
MODES = graded_word_check.MODES
RECORD = Struct("<III")
FIELDS = ("type_id", "token", "bijective256_hex", "outcomes", "primary_detail",
          "conditional_detail", "mask_code", "mask_counts", "features")
CODES = {"SEGMENTED": "S", "HYPOTHESIS": "H", "UNLICENSED_SHAPE": "B",
         "DEFER": "D", "REJECT": "R"}


def digest(raw):
    return sha256(raw).hexdigest()


def spans(raw):
    """Arabic-named letters followed by letters or combining marks.

    Work on the literal source, without seat folding, normalization, editorial
    repair or deletion of metadata. All gaps remain byte-for-byte in place.
    """
    text = raw.decode("utf-8", "strict")
    alphabet = sorted(set(text))
    letters = "".join(c for c in alphabet if unicodedata.category(c).startswith("L")
                      and "ARABIC" in unicodedata.name(c, ""))
    if not letters:
        return
    marks = "".join(c for c in alphabet if unicodedata.category(c).startswith("M"))
    pattern = "[" + re.escape(letters) + "][" + re.escape(letters + marks) + "]*"
    pos = byte = 0
    for hit in re.finditer(pattern, text):
        byte += len(text[pos:hit.start()].encode("utf-8"))
        token = hit.group().encode("utf-8")
        end = byte + len(token)
        if raw[byte:end] != token:
            raise ValueError("Token coordinate mismatch")
        yield byte, end, token
        pos, byte = hit.end(), end


def _detail(r):
    if not r:
        return "-"
    return ":".join((CODES[r["status"]], r["code"], r["failure"] or "-",
                     str(r["blocking_step"]) if r["blocking_step"] is not None else "-",
                     ",".join(map(str, r["cells"] or [])) or "-", "+".join(r["shapes"]) or "-"))


def _runs(parts):
    # The first value is always explicit. Later '=' repeats the previous mode.
    return "|".join("=" if i and p == parts[i-1] else p for i, p in enumerate(parts))


def _word(token):
    raw = token.decode()
    number = codec.encode(token)
    if codec.decode(number) != token:
        raise ValueError("Token codec failed")
    seen = graded_word_check.check(raw)
    mask = graded_partial.count(raw)
    direct, alternatives, code = [], [], ""
    for mode in MODES:
        p = seen[mode]["primary"]
        others = seen[mode]["conditional"]
        direct.append(_detail(p))
        alternatives.append(";".join(map(_detail, others)) or "-")
        sign = CODES[p["status"]]
        if any(x["status"] == "HYPOTHESIS" for x in others):
            sign = sign.lower()
        code += sign
    counts = mask["counts"]
    cardinalities = ",".join(str(counts[m]) for m in MODES) if counts else "-"
    classes = "".join("x" if not counts else "0" if not counts[m] else
                      "1" if counts[m] == 1 else "+" for m in MODES)
    fields = [raw, format(number, "x"), code, _runs(direct), _runs(alternatives),
              mask["code"], cardinalities, ",".join(mask["features"]) or "-"]
    return code + classes, ("\t".join(fields) + "\n").encode()


def _verdicts(rows):
    result = {}
    for i, mode in enumerate(MODES):
        primary, masks = Counter(), Counter()
        conditional = 0
        for code, n in rows.items():
            primary[code[i].upper()] += n
            conditional += int(code[i].islower()) * n
            masks[code[4+i]] += n
        result[mode] = {"primary": dict(primary), "additional_hypothesis": conditional,
                        "literal_completion_categories": dict(masks)}
    return result


class Census:
    """One append-only interning table. Original order survives each source."""
    def __init__(self, directory=None, pool=None):
        self.directory, self.pool = directory, pool
        self.index, self.words, self.outcomes = {}, [], []
        self.summaries = {}
        self.seen = set()
        self.fingerprint = sha256()
        self.global_counts = Counter()
        if directory:
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "types.tsv").write_text("\t".join(FIELDS) + "\n", encoding="utf-8")

    def add(self, key, raw):
        if not re.fullmatch("[a-zA-Z0-9_-]+", key) or key in self.summaries:
            raise ValueError("Invalid or repeated source ID")
        source_sha = digest(raw)
        if source_sha in self.seen:
            raise ValueError("Duplicate source payload")
        self.seen.add(source_sha)
        before = len(self.words)
        records, restored = bytearray(), bytearray()
        freq = Counter()
        prev = 0
        for start, end, token in spans(raw):
            i = self.index.get(token)
            if i is None:
                i = len(self.words)
                self.index[token] = i
                self.words.append(token)
            freq[i] += 1
            records.extend(RECORD.pack(i, start, end))
            if prev > start or raw[start:end] != self.words[i]:
                raise ValueError("Wrong row or overlapping occurrence")
            restored.extend(raw[prev:start])
            restored.extend(self.words[i])
            prev = end
        restored.extend(raw[prev:])
        if restored != raw or len(records) != RECORD.size * sum(freq.values()):
            raise ValueError("Full source restoration failed")
        del restored
        ids = self.words[before:]
        iterator = self.pool.imap(_word, ids, chunksize=256) if self.pool else map(_word, ids)
        ledger = (self.directory / "types.tsv").open("ab") if self.directory else None
        try:
            for i, (outcome, line) in enumerate(iterator, before):
                if i != len(self.outcomes):
                    raise ValueError("Non-contiguous codebook")
                self.outcomes.append(outcome)
                row = str(i).encode() + b"\t" + line
                self.fingerprint.update(row)
                if ledger:
                    ledger.write(row)
        finally:
            if ledger:
                ledger.close()
        if len(self.words) != len(self.outcomes):
            raise ValueError("Incomplete lexical evaluation")
        if self.directory:
            (self.directory / (key + ".idx")).write_bytes(records)
        by_type, by_occurrence = Counter(), Counter()
        for i, n in freq.items():
            by_type[self.outcomes[i]] += 1
            by_occurrence[self.outcomes[i]] += n
        self.global_counts.update(by_occurrence)
        self.summaries[key] = {
            "source_sha256": source_sha, "bytes": len(raw), "restored_bytes": len(raw),
            "index_sha256": digest(records), "occurrences": sum(freq.values()), "types": len(freq),
            "new_rows": len(ids), "occurrences_by_mode": _verdicts(by_occurrence),
            "types_by_mode": _verdicts(by_type)}
        return self.summaries[key]

    def report(self):
        n = len(self.words)
        total = sum(self.global_counts.values())
        if not (len(self.index) == len(self.outcomes) == n
                and all(self.index[token] == i for i, token in enumerate(self.words))
                and total == sum(r["occurrences"] for r in self.summaries.values())):
            raise ValueError("Not a minimal dictionary of the observed raw types")
        return {"schema": "nabt.lexical-fold.v1", "modes": list(MODES), "statuses": CODES,
                "scope": "EXACT_UTF8_ARABIC_RUNS_IN_PINNED_TEXTS", "occurrences": total, "types": n,
                "reused_occurrences": total-n, "codebook_data_sha256": self.fingerprint.hexdigest(),
                "types_by_mode": _verdicts(Counter(self.outcomes)),
                "occurrences_by_mode": _verdicts(self.global_counts), "sources": self.summaries,
                "all_source_bytes_restored": True, "semantic_license": False,
                "all_dictionaries": False, "native_reading_per_token": False}


def deposited(census):
    for key, path, sha in json.loads(SOURCE_MAP.read_bytes()):
        data = (ROOT / path).read_bytes()
        if digest(data) != sha:
            raise ValueError("Missing or changed dictionary " + key)
        census.add(key, gzip.decompress(data) if path.endswith(".gz") else data)
    return census.report()


def extended(census):
    """Requires the exact external editions, never fetch or fall back."""
    for source in json.loads((HERE / "lexical_extra.json").read_bytes()):
        path = source["path"]
        raw = (ROOT / path).read_bytes()
        if digest(raw) != source["sha256"]:
            raise ValueError("Changed external source " + path)
        text = gzip.decompress(raw) if path.endswith(".gz") else raw
        if digest(text) != source["text_sha256"]:
            raise ValueError("Decoded external source mismatch " + path)
        census.add("ext_" + source["sha256"][:10], text)
    return census.report()


if __name__ == "__main__":
    import multiprocessing as mp
    from tools.grammar_catalog import graded_endings
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--extended", action="store_true", help="Require all sixty files")
    parser.add_argument("--ledger", action="store_true", help="Write developer replay tables in artifacts/local")
    args = parser.parse_args()
    directory = ROOT / "artifacts/local/lexical-fold" if args.ledger else None
    if directory is not None and directory.exists():
        raise SystemExit("Move the previous lexical-fold output before writing a fresh ledger")
    with mp.get_context("spawn").Pool(2) as workers:
        state = Census(directory, workers)
        audit = deposited(state)
        if args.extended:
            audit = extended(state)
    if directory:
        (directory / "report.json").write_text(json.dumps(audit, sort_keys=True, indent=2)
                                               + "\n", encoding="utf-8")
        sources = json.loads(SOURCE_MAP.read_bytes())
        files = {key: {"title": key, "path": path, "sha256": sha} for key, path, sha in sources}
        if args.extended:
            for row in json.loads((HERE / "lexical_extra.json").read_bytes()):
                files["ext_" + row["sha256"][:10]] = dict(row, title=Path(row["path"]).name)
        meta = {"order": list(audit["sources"]), "files": files}
        (directory / "editions.json").write_text(json.dumps(meta, sort_keys=True, indent=2)
                                                + "\n", encoding="utf-8")
    if args.extended:
        REPORT = REPORT.with_name("lexical_extended.json")
    else:
        audit["template_endings"] = graded_endings.audit()
    payload = (json.dumps(audit, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    if args.check:
        if REPORT.read_bytes() != payload:
            raise SystemExit("Lexical audit changed")
    else:
        REPORT.write_bytes(payload)
    print(digest(payload), REPORT.relative_to(ROOT))
