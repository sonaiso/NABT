"""Standalone verification and exact lookup for a decompressed lexical ledger."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import unicodedata

RECORD = struct.Struct("<III")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def independent_runs(raw):
    """Scan code points once, independently of the producer's regex."""
    start = None
    offset = 0
    for c in raw.decode("utf-8"):
        group = unicodedata.category(c)[0]
        if group == "L" and "ARABIC" in unicodedata.name(c, ""):
            if start is None:
                start = offset
        elif group != "M" and start is not None:
            yield (start, offset)
            start = None
        offset += len(c.encode("utf-8"))
    if start is not None:
        yield (start, offset)


def read_table(folder, report, word=None):
    fingerprint = sha256()
    words = []
    statuses = bytearray()
    found = None
    with (folder / "types.tsv").open("rb") as table:
        require(next(table).startswith(b"type_id\ttoken\tbijective256_hex\t"), "Header")
        for i, row in enumerate(table):
            fingerprint.update(row)
            fields = row.rstrip(b"\n").split(b"\t")
            require(len(fields) == 9 and int(fields[0]) == i, "Nonconsecutive row")
            token = fields[1]
            # Independent closed form for a bijective-base-256 address.
            delta = (256**len(token) - 1) // 255
            address = int(fields[2], 16)
            require((address - delta).to_bytes(len(token), "big") == token, "Lossy address")
            require(len(fields[3]) == 4 and all(c in b"SHBDR" for c in fields[3].upper()), "Mode code")
            if word == token:
                found = i
                print(row.decode().rstrip())
            words.append(token)
            statuses.extend(fields[3])
    require(fingerprint.hexdigest() == report["codebook_data_sha256"], "Codebook digest mismatch")
    require(len(set(words)) == len(words) == report["types"], "Duplicate or missing words")
    return words, statuses, found


def check(folder, word=None, original=None, reference=False):
    report = json.loads((folder / "report.json").read_bytes())
    editions = json.loads((folder / "editions.json").read_bytes())
    order = editions["order"]
    require(len(set(order)) == len(order) and set(order) == set(report["sources"]), "Source keys")
    if original:
        require(original[0] in order, "Unknown source key")
    rows, statuses, target = read_table(folder, report, word)
    total = next_id = 0
    for key in order:
        require(Path(key).name == key and key not in (".", ".."), "Invalid source ID")
        source = report["sources"][key]
        index = (folder / (key + ".idx")).read_bytes()
        require(sha256(index).hexdigest() == source["index_sha256"], "Index digest " + key)
        require(len(index) == RECORD.size * source["occurrences"], "Record count " + key)
        raw = None
        if original and original[0] == key:
            raw = Path(original[1]).read_bytes()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
        elif reference:
            info = editions["files"][key]
            if key.startswith("quran_ocr_"):
                path = Path("driveinputs/book" + key[-1] + ".txt")
            else:
                path = Path(info["path"]) if key.startswith("private_") else Path("impl")/info["path"]
            raw = path.read_bytes()
            if path.suffix == ".gz":
                raw = gzip.decompress(raw)
        if raw is not None:
            require(sha256(raw).hexdigest() == source["source_sha256"], "Source digest " + key)
        runs = independent_runs(raw) if raw is not None else None
        hits, count, prev = [], 0, 0
        freq = Counter()
        for seq, (i, lo, hi) in enumerate(RECORD.iter_unpack(index)):
            require(i <= next_id and i < len(rows), "Reference preceded first occurrence")
            if i == next_id:
                next_id += 1
            require(prev <= lo < hi <= source["bytes"] and len(rows[i]) == hi-lo, "Span " + key)
            if raw is not None:
                require(next(runs, None) == (lo, hi), "Missing or partial run " + key)
                require(raw[lo:hi] == rows[i], "Source spelling differs at " + key + " " + str(lo))
            freq[i] += 1
            if i == target:
                count += 1
                if len(hits) < 3:
                    hits.append([seq, lo, hi])
            prev = hi
        if runs is not None:
            require(next(runs, None) is None, "Omitted trailing run " + key)
        if count:
            print(key, editions["files"][key]["title"], count, hits)
        require(len(freq) == source["types"], "Unique count " + key)
        for k, mode in enumerate(report["modes"]):
            buckets = Counter()
            extra = 0
            for i, n in freq.items():
                s = chr(statuses[4*i+k])
                buckets[s.upper()] += n
                if s.islower():
                    extra += n
            expected = source["occurrences_by_mode"][mode]
            require(buckets == expected["primary"] and extra == expected["additional_hypothesis"],
                    "Occurrence tallies " + key)
        total += source["occurrences"]
    require(total == report["occurrences"] and next_id == len(rows), "Incomplete ledger")
    if word is not None and target is None:
        print("No exact spelling in these sources.")
    hashes = {}
    if any((folder / (stem + ext)).exists() for stem in ("matches", "compatible")
           for ext in (".tsv", ".json")):
        for stem in ("types", "matches", "compatible"):
            path = folder / (stem + ".tsv")
            if path.exists():
                checksum = sha256()
                with path.open("rb") as f:
                    for block in iter(lambda: f.read(1024 * 1024), b""):
                        checksum.update(block)
                hashes[stem + "_tsv_sha256"] = checksum.hexdigest()
            if stem == "types":
                continue
            meta = folder / (stem + ".json")
            if path.exists() or meta.exists():
                require(path.exists() and meta.exists(), "Incomplete " + stem)
                info = json.loads(meta.read_bytes())
                require(info["types"] == len(rows) and all(info[k] == v for k, v in hashes.items()),
                        "Broken join " + stem)
                require("matches_tsv_sha256" in hashes, "Missing exact match data")
    for stem in ("matches", "compatible"):
        path = folder / (stem + ".tsv")
        if path.exists() and target is not None:
            with path.open("rb") as f:
                for line in f:
                    if line.startswith(str(target).encode() + b"\t"):
                        print(stem, line.decode().rstrip())
    print(json.dumps({"checked_indices": len(order), "types": next_id, "occurrences": total,
                      "original_files_checked": len(order) if reference else int(bool(original)),
                      "linguistic_license": False}))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--word")
    args.add_argument("--source", nargs=2, metavar=("ID", "PATH"))
    args.add_argument("--folder", type=Path, default=Path(__file__).parent)
    opts = args.parse_args()
    try:
        check(opts.folder, opts.word.encode() if opts.word else None, opts.source)
    except (OSError, ValueError, OverflowError, KeyError, IndexError) as err:
        sys.exit("Verification failed: " + str(err))
