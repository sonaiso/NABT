"""Build the static NTP linguistic input from an exact Takmil archive.

Development tool only. No dynamic imports from the archive, extraction,
runtime downloads, or adjudication. The host recomputes all decisions.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

PIN = "951ef5f00ce8aa79c63ecc339c90ec39ee57e5ab022c77998c91ecc2bc6fb0a6"
MODES = ("ibtida", "wasl", "fasl", "waqf")
MOVES = {
    "ride": ("animal", "custom", ["dabbah_ride", "@custom"]),
    "syntax": ("intent", "technical", ["nahw_transfer"]),
    "ritual": ("prayer", "sacred", ["prayer_transfer"]),
}
COMMON = "form dictionaryA dictionaryB custom technical sacred".split()
SHARED = COMMON + "primaryA primaryB independent".split()
FIGURE = COMMON + "literal intended relation attestedKind indication excludes".split()


def check(value, cause):
    if not value:
        raise ValueError(cause)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def address(cells):
    check(cells, "empty word")
    n = 0
    for c in cells:
        check(type(c) is int and 0 <= c < 116, "invalid cell")
        n = n * 116 + c + 1
    return str(n)


class Archive:
    def __init__(self, data):
        check(sha(data) == PIN, "Takmil revision mismatch")
        self.z = ZipFile(io.BytesIO(data))
        rows = self.z.read("takmil/SHA256SUMS").decode().splitlines()
        self.files = {r[66:]: r[:64] for r in rows}

    def read(self, path):
        data = self.z.read("takmil/" + path)
        check(sha(data) == self.files[path], path)
        return data.decode()

    def table(self, path):
        return list(csv.DictReader(io.StringIO(self.read(path)), delimiter="\t"))

    def obj(self, path):
        return json.loads(self.read(path))


def inventory(archive):
    senses = {}
    for row in archive.table("registry/profiles.tsv"):
        k = row["sense"]
        refs = row["refs"].split()
        fields = {key: row[key].split("،") if row[key] else []
                  for key in ("parts", "mental", "qualities", "powers")}
        check(fields["parts"] and refs and k not in senses, k)
        check(not set(fields["parts"]) & set(fields["mental"]), k)
        senses[k] = dict(**fields, form=row["form"], scope=row["scope"], kind=row["kind"],
                         path=row["lineage"].split("/"), refs=refs,
                         requires=sorted([*refs, "def." + k, "form." + row["form"]]))
    transfers = {}
    for dest, (src, mode, refs) in MOVES.items():
        check(senses[dest]["form"] == senses[src]["form"], dest)
        inputs = set(senses[dest]["requires"] + senses[src]["requires"] + refs)
        transfers[dest] = dict(source=src, mode=mode, requires=sorted(inputs | {"move." + dest}))
    check(len(senses) == 58, "sense count")
    return senses, transfers


def forms_for(archive, senses):
    forms = {}
    parts = {(r["id"], r["mode"]): r for r in archive.obj("article/records.json")["rows"]}
    paths = {(r["id"], r["mode"]): r for r in archive.table("bayan/carrier/paths.tsv")
             if r["status"] == "SEGMENTED" and r["branch"] == "0"}
    metadata = {r["id"]: r for r in archive.table("bayan/carrier/forms.tsv")}
    check(len(paths) == 188 and len(parts) == 16, "mode count")
    for r in archive.table("additions/forms.tsv"):
        k, text, keys = r["form"], r["vocalized"], r["senses"].split()
        check(text not in forms and keys and metadata[k]["vocalized"] == text, k)
        modes = {}
        for mode in MODES:
            a = parts.get((k, mode))
            needs = ["form." + k]
            if a:
                check(a["word"] == text and a["address"] == r[mode], k)
                cells = a["cells"]
                left = a["scope"]
                needs.extend(a["requires"])
            else:
                cells = list(map(int, paths[k, mode]["cells"].split()))
                left = ""
            check(address(cells) == r[mode], k)
            check(left == ("وَ" if a and mode == "wasl" else ""), k)
            modes[mode] = dict(cells=cells, address=r[mode], left=left, requires=needs)
        forms[text] = dict(id=k, root=metadata[k]["root"], senses=keys,
                           carrier=r["carrier"], modes=modes)
    check(len(forms) == 51 and set(senses) == {k for f in forms.values() for k in f["senses"]},
          "form inventory")
    return forms


def applications(archive):
    results = []
    for decision in archive.obj("usage/decisions.json"):
        f, text = decision["frame"], decision["text"]
        scene, = [s for s in ("attributed", "fiction", "historical", "alternate", "unspecified")
                  if sha(emit([text, s])) == f["occurrence"]]
        check(address(f["base"]) == decision["base_address"], text)
        check(address(sum(f["words"], [])) == decision["utterance_address"], text)
        address(f["target"])
        receipts = []
        for r in decision["receipts"]:
            # The old "active" bit is the assertion polarity in an intact ledger.
            # A negative claim remains an objection even on later withdrawal.
            check(sha(emit([f, r["role"], r["active"], r["deps"], r["point"]])) == r["ref"], text)
            receipts.append(dict(role=r["role"], positive=r["active"], ref=r["ref"], deps=r["deps"]))
        results.append(dict(**f, scene=scene, text=text, kind=decision["kind"],
                            before=decision["before"], after=decision["after"],
                            title=decision["title"], limit=decision["limit"], receipts=receipts))
    check(len(results) == 18, "application count")
    return results


def provenance(archive, forms, senses, usage):
    links = {j for f in usage for r in f["receipts"] for j in r["deps"]}
    aliases = {j: j[4:] for j in links if j.startswith("lex.")}
    articles = {k for f in forms.values() for m in f["modes"].values() for k in m["requires"]}
    aliases.update({k: k.split("/")[1] for k in articles if k.startswith("lex/")})
    refs, sources = {}, {}
    needed = {k for r in senses.values() for k in r["refs"]} | set(aliases.values())
    needed.update(k for _, _, ids in MOVES.values() for k in ids)
    for r in archive.table("bayan/lex/evidence.tsv"):
        if r["id"] in needed:
            w = r["work"]
            sources[w] = dict(url=r["url"].split("#")[0], sha256=r["work_sha256"])
            refs[r["id"]] = dict(source=w, lines=[int(r["first"]), int(r["last"])],
                                 span=[int(r["match_start"]), int(r["match_end"])],
                                 sha256=r["match_hash"])
    for k, r in archive.obj("bayan/references.json").items():
        if "@" + k in needed:
            refs["@" + k] = dict(url=r["url"], scope=r["scope"])
    for r in archive.obj("additions/witness.json"):
        sources.setdefault(r["source"], dict(sha256=r["sha256"]))
        refs[r["id"]] = dict(source=r["source"], lines=[r["first"], r["last"]],
                             span=[r["start"], r["end"]])
    aliases.update({"lex." + key: key for key in refs})
    aliases.update({"pt.goldEye": "gold_lisan", "lex.eye_gold": "gold_lisan"})
    for k, p in archive.obj("pointers.json").items():
        w = {"lisan.txt": "lisan", "qac.txt": "qac"}.get(p["path"].split("/")[-1], "j3")
        sources.setdefault(w, dict(sha256=p["source_hash"]))
        check(sources[w]["sha256"] == p["source_hash"], k)
        refs["pt." + k] = dict(source=w, lines=[p["first"], p["last"]],
                               span=[p["start"], p["stop"]], sha256=p["sha256"])
    for k, (title, url, _) in archive.obj("usage/web.json").items():
        refs["web." + k] = dict(url=url, title=title)
    editions = {r["work"]: r for r in archive.table("atlas/editions.tsv")}
    for r in archive.table("booklinks/claims.tsv") + archive.table("booklinks/figurative.tsv"):
        key = "span." + r["span_id"]
        if key in links:
            w = r["book"]
            sources[w] = dict(sha256=editions[w]["text_hash"], title=r["work"], url=r["url"])
            refs[key] = dict(source=w, rank=int(r["ordinal"]),
                             span=[int(r["start"]), int(r["end"])], status=r["status"])
    art = archive.obj("article/references.json")
    for k, r in art["rules"].items():
        w = r["text"].removesuffix(".txt")
        sources[w] = dict(sha256=r["sha256"])
        refs["rule/" + k] = dict(source=w, lines=[r["first"], r["last"]],
                                 span=[r["start"], r["end"]], sha256=r["span_sha256"])
    sources["A116"] = dict(sha256=archive.files["bayan/carrier/law.json"])
    sources["article"] = dict(sha256=archive.files["article/references.json"],
                              implementation_sha256=art["implementation_sha256"])
    sources["tokens"] = dict(sha256=archive.files["tokens.json"])
    sources["context"] = dict(sha256=archive.files["native/Surface.lean"])
    for key in articles:
        if key.startswith(("noun/", "native/", "left/")):
            refs[key] = dict(source="article")
        elif key == "law/A116":
            refs[key] = dict(source="A116")
    for key in links:
        if key.startswith("token."):
            refs[key] = dict(source="tokens" if key != "token.الْقَرْيَةَ" else "context",
                             fragment=key[6:])
        elif key.startswith("analysis."):
            refs[key] = dict(scope=key[9:])
    check(needed <= refs.keys() and links <= (refs.keys() | aliases.keys()), "unresolved citation")
    return refs, sources, aliases


def build(data):
    archive = Archive(data)
    senses, transfers = inventory(archive)
    forms = forms_for(archive, senses)
    usage = applications(archive)
    refs, sources, aliases = provenance(archive, forms, senses, usage)
    return dict(schema="nabt.takmil.v1", source_sha256=PIN, forms=forms, senses=senses,
                transfers=transfers, refs=refs, sources=sources, aliases=aliases, usage=usage,
                withdrawals={"pt.primary": ["gold_j3"]},
                required=dict(shared=SHARED, likeness=FIGURE, location=FIGURE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = emit(build(args.archive.read_bytes())) + b"\n"
    if args.check:
        check(args.output.read_bytes() == content, "projection differs")
    else:
        args.output.write_bytes(content)
    print(sha(content), len(content))


if __name__ == "__main__":
    main()
