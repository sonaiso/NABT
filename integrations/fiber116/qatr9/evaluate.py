"""Compare an unlicensed reader, an explicit local scope calculation and their agreement."""

import json, math, operator, re
from collections import Counter
import numpy as np
from adjudicate import (
    D,
    LAW,
    digest,
    encode,
    profile,
    decide,
    shape,
    judgment,
    sources,
    clean,
)


def get(name):
    return json.loads((D / (name + ".json")).read_text())


def check_files():
    for line in (D / "seal.sha256").read_text().splitlines():
        h, name = line.split()
        if digest((D / name).read_bytes()) != h:
            raise ValueError(name)


def train(rows):
    cache = get("gram")
    if cache["inputs"] != [
        digest((D / (n + ".json")).read_bytes())
        for n in ["train", "diagnosis", "holdout"]
    ]:
        raise ValueError("input mismatch")
    V = np.array(cache["gram"])
    assert V.shape == (116, 64) and np.isfinite(V).all()

    def feats(r):
        tape = list(map(tuple, encode(r["base"])))
        return Counter(
            tuple(tape[i : i + n])
            for n in range(2, 5)
            for i in range(len(tape) - n + 1)
        )

    fs = [feats(r) for r in rows]

    def dot(a, b):
        return sum(t * b[k] for k, t in a.items())

    L = [math.sqrt(dot(a, a)) for a in fs]
    C = np.array(
        [
            [dot(a, b) / (L[i] * L[j]) for j, b in enumerate(fs[:64])]
            for i, a in enumerate(fs)
        ]
    )
    Y = np.array([r["answers"] for r in rows[:64]]) * 2 - 1
    # Center the Gram matrix on training rows only. Gram entries are neural similarities, never factual labels.
    assert (Y.mean(0) == 0).all()

    def infer(M):
        K = M[:64]
        Z = M[64:]
        z = K.mean(0, keepdims=True)
        a = np.linalg.solve(K - z - z.T + z.mean() + 0.1 * np.eye(64), Y)
        scores = (Z - Z.mean(1, keepdims=True) - z + z.mean()) @ a
        return [
            ("LT", "LE", "GT", "GE")[int(e > 0) + 2 * int(d > 0)] for e, d in scores
        ]

    return dict(cv116=infer(C), allam=infer(V), combined=infer((V + C) / 2))


def metrics(records, key):
    hit = missing = false = block = ops = bad = traps = traps_ok = ok3 = 0
    for rec in records:
        q = rec["predictions"][key]
        op = rec["gold"]
        if op == "DEFER":
            traps += 1
            traps_ok += int(q is None)
            continue
        ops += 1
        bad += int(q is None)
        correct = 0
        for j in (-1, 0, 1):
            expected = {
                "LT": operator.lt,
                "LE": operator.le,
                "GT": operator.gt,
                "GE": operator.ge,
            }[op](j, 0)
            v = decide(q, 0, j)
            correct += int(v == ("SUFFICIENT" if expected else "BLOCKED"))
            block += int(not expected)
            false += int(not expected and v == "SUFFICIENT")
            missing += int(v == "DEFER")
        ok3 += int(correct == 3)
        hit += correct
    return dict(
        correct_relations=ok3,
        relations=ops,
        correct_points=hit,
        points=ops * 3,
        blocked=block,
        false_grants=false,
        defer_points=missing,
        defer_relations=bad,
        trap_defer=traps_ok,
        traps=traps,
    )


def full():
    check_files()
    a, b, c = get("train"), get("diagnosis"), get("holdout")
    rows = a + b + c
    normalized = lambda s: re.sub(r"\s+", " ", clean(s)).strip()
    assert len(set(normalized(r["base"]) for r in rows)) == 116
    votes = train(rows)
    rec = []
    for i, row in enumerate(b + c):
        t = row["base"]
        card = profile(t)
        v = {k: ls[i] for k, ls in votes.items()}
        op = card["operator"]
        v.update(
            constant="LT",
            lexical=card.get("lexical"),
            global_flip=card.get("global_flip"),
            no_mood=profile(t, use_mood=False)["operator"],
            scope=op,
            agreed=op if op == v["combined"] else None,
        )
        if op:
            assert row["k"] == card["k"]
        item = dict(
            base=t,
            id=row.get("id", f"D{i + 1:02d}"),
            gold=row["op"],
            predictions=v,
            trace=card,
        )
        if i >= len(b):
            fixed = []
            for x in range(row["k"] - 1, row["k"] + 2):
                obs = row["template"].format(x)
                num = re.findall(r"\d+", obs)
                assert len(num) == 1 and int(num[0]) == x
                before = judgment(card, x, binding=True)
                assert before == judgment(profile(t), int(num[0]), binding=True)
                assert (
                    judgment(card, None, binding=True) == "DEFER"
                    and judgment(card, x) == "DEFER"
                )
                fixed.append(dict(observation=obs, value=x, result=before))
            item["samples"] = fixed
        rec.append(item)
    dev, held = rec[:20], rec[20:]

    def summarize(rs):
        return {k: metrics(rs, k) for k in rs[0]["predictions"]}

    filtered = [r for r in held if r["trace"]["grammar_refs"]]
    change = 0
    restored = 0
    for r in filtered:
        altered = profile(r["base"], ["source"])
        change += int(
            r["trace"]["operator"] is not None and altered["operator"] is None
        )
        restored += int(profile(r["base"]) == r["trace"])
    report = dict(
        law=LAW,
        authority="NONE",
        development=summarize(dev),
        holdout=summarize(held),
        source_refs=sources(),
        source_linked=len(filtered),
        source_removed=change,
        source_restored=restored,
        source_linked_ids=[r["id"] for r in filtered],
        reasons=dict(Counter(r["trace"]["reason"] for r in held)),
        withdrawal=dict(
            quantity_checks=3 * len(held),
            answered_before=sum(
                s["result"] in ("BLOCKED", "SUFFICIENT")
                for r in held
                for s in r["samples"]
            ),
        ),
        scope_errors=[
            r["id"] for r in held if (r["predictions"]["scope"] or "DEFER") != r["gold"]
        ],
    )
    return report, rec


if __name__ == "__main__":
    report, records = full()
    for name, thing in [("results", report), ("records", records)]:
        p = D / (name + ".json")
        if p.is_file():
            assert get(name) == thing, name
        else:
            p.write_text(json.dumps(thing, ensure_ascii=False, indent=1) + "\n")
    for key, val in report["holdout"].items():
        print(
            key,
            *[
                val[n]
                for n in (
                    "correct_relations",
                    "correct_points",
                    "false_grants",
                    "defer_relations",
                    "trap_defer",
                )
            ],
        )
    print("exposed", report["development"]["scope"])
    print("errors", report["scope_errors"], "source", report["source_linked"])
