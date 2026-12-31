"""Coordinator-only offline helper. Never reads a model or accepts a judgement."""
import argparse
import hmac
import json
from pathlib import Path
import unicodedata

INVENTORY = Path(__file__).with_name("masdar_inventory.json")
LABELS = {
    "status": ("مؤيد", "تصحيح", "متعدد", "غير محسوم"),
    "role": ("مصدر أصلي", "مرة", "هيئة", "ميمي", "زمان", "مكان", "اسم مفعول",
             "غير ذلك", "متعدد", "غير محسوم"),
    "transitivity": ("لازم", "متعد", "كلاهما", "غير محسوم"),
}
FIELDS = (*LABELS, "correction", "context", "citation")


def unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return row


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def prepare(seed_file):
    seeds = load(seed_file)
    if (not isinstance(seeds, list) or len(seeds) != 2 or
            not all(isinstance(s, str) and len(s.strip()) >= 24 for s in seeds)
            or seeds[0].strip() == seeds[1].strip()):
        raise ValueError("Supply two distinct private seeds in a JSON array")
    rows = [r for r in load(INVENTORY)["cases"] if r["id"].startswith(("T", "D", "S"))]
    if len(rows) != 67 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Expected exactly 67 separate case IDs")
    result = []
    for seed in seeds:
        deck = {}
        for row in rows:
            body = json.dumps([row[k] for k in ("id", "verb", "noun")], ensure_ascii=False)
            slot = hmac.digest(seed.encode(), body.encode(), "sha256").hex()[:32]
            if slot in deck:
                raise ValueError("Slot collision")
            deck[slot] = row
        result.append({slot: deck[slot] for slot in sorted(deck)})
    a, b = result
    if a.keys() & b.keys() or list(a.values()) == list(b.values()):
        raise ValueError("Choose fresh independent seeds")
    return result


def export(decks, out):
    out.mkdir(mode=0o700, exist_ok=False)
    for side, deck in zip(("A", "B"), decks, strict=True):
        records = [dict(slot=k, verb=r["verb"], noun=r["noun"], **dict.fromkeys(FIELDS, ""))
                   for k, r in deck.items()]
        with (out / (side + ".json")).open("x", encoding="utf-8") as out_file:
            json.dump(records, out_file, ensure_ascii=False, indent=2)
            out_file.write("\n")


def collect(deck, path):
    rows = load(path)
    if not isinstance(rows, list) or len(rows) != len(deck):
        raise ValueError("Missing or extra rows")
    answers = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"slot", "verb", "noun", *FIELDS}
                or not all(isinstance(v, str) for v in row.values())):
            raise ValueError("Invalid worksheet fields")
        source = deck.get(row["slot"])
        if (not source or source["id"] in answers or
                (row["verb"], row["noun"]) != (source["verb"], source["noun"])):
            raise ValueError("Mismatched, changed or duplicated item")
        ans = {k: unicodedata.normalize("NFC", row[k].strip()) for k in FIELDS}
        if any(ans[k] not in choices for k, choices in LABELS.items()):
            raise ValueError("Missing or invalid label at slot " + row["slot"])
        if not ans["context"] or (not ans["citation"] and ans["status"] != "غير محسوم"):
            raise ValueError("Explain the use or uncertainty and cite the source when resolved")
        if bool(ans["correction"]) != (ans["status"] == "تصحيح"):
            raise ValueError("Supply the corrected form only for a correction")
        answers[source["id"]] = ans
    return answers


def compare(decks, left, right):
    a, b = collect(decks[0], left), collect(decks[1], right)
    fields = (*LABELS, "correction")
    diffs, unclear = {}, []
    for key in sorted(a):
        delta = [f for f in fields if a[key][f] != b[key][f]]
        if delta:
            diffs[key] = delta
        if any(r[key]["status"] in ("غير محسوم", "متعدد") for r in (a, b)):
            unclear.append(key)
    return dict(authority="NONE", identities_verified=False, independent_reviews_verified=False,
                promoted=False, context_and_citations_checked=False, cases=len(a),
                same_labels=len(a)-len(diffs), different_labels=len(diffs), disagreements=diffs,
                unresolved_or_multiple=unclear,
                per_field_equal={k: sum(a[i][k] == b[i][k] for i in a) for k in LABELS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    issue, check = commands.add_parser("export"), commands.add_parser("compare")
    for cmd in (issue, check):
        cmd.add_argument("seeds", type=Path)
    issue.add_argument("out", type=Path)
    check.add_argument("a", type=Path)
    check.add_argument("b", type=Path)
    args = parser.parse_args()
    prepared = prepare(args.seeds)
    if args.command == "export":
        export(prepared, args.out)
    else:
        print(json.dumps(compare(prepared, args.a, args.b), ensure_ascii=False, indent=2))
