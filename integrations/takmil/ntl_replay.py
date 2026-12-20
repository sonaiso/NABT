"""Run from NABT checkout with PYTHONPATH=.:src; pass frozen NABT_Takmil.zip as argv[1]."""
from collections import Counter, defaultdict
import csv, hashlib, io, json, sys, zipfile
from pathlib import Path
from tools.lexical_training.ntl_core import indication


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


p = Path(sys.argv[1])
require(hashlib.sha256(p.read_bytes()).hexdigest() == "951ef5f00ce8aa79c63ecc339c90ec39ee57e5ab022c77998c91ecc2bc6fb0a6", "source changed")
with zipfile.ZipFile(p) as z:
    def rows(path):
        return list(csv.DictReader(io.StringIO(z.read("takmil/" + path + ".tsv").decode()), delimiter="\t"))
    forms = rows("additions/forms")
    questions = defaultdict(list)
    for record in rows("registry/queries"):
        if record["query"]:
            questions[record["sense"]].append(record)
count = Counter()
for form in forms:
    for sense in form["senses"].split():
        for q in questions[sense]:
            for mode in ("ibtida", "wasl", "fasl", "waqf"):
                d = dict(text=form["vocalized"], query=q["query"].split("،"), mode=mode)
                if form["carrier"] == "ARTICLE" and mode == "wasl":
                    d["left"] = "وَ"
                r = indication({"takmil":d})
                records = r["trace"]["owner"]["readings"]
                row, = (x for x in records if x["sense"] == sense)
                v = "".join(str(int(x)) for x in row["vector"])
                require(v == q["vector"], (sense,mode,q))
                if r["answer"]:
                    require(v != "000" and all(x["vector"] == row["vector"] and x["status"] == "LICENSED" for x in records), "unsupported common response")
                    count[r["answer"]["decision"]] += 1
                else:
                    require(v == "000" or len(records) > 1, "unexpected rejection")
                    count[r["trace"]["reason"]] += 1
print(json.dumps(dict(rows=sum(count.values()),counts=count),sort_keys=True))
