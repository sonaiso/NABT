"""Internal offline verification only. It does not decide gateway admission."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAL = ROOT / "formal"
DEFAULT_TEXTS = (
    "كَتَبَ زَيْدٌ بِالْقَلَمِ. قَرَأَ زَيْدٌ فِي الْبَيْتِ.",
    "كَتَبَ زَيْدٌ بِالْقَلَمِ فِي الْبَيْتِ.",
    "فَتَحَ خَالِدٌ الْبَابَ بِالْمِفْتَاحِ فِي الْبَيْتِ. جَلَسَ زَيْدٌ فِي الْغُرْفَةِ.",
    "ذَهَبَ زَيْدٌ مِنَ الْبَيْتِ إِلَى الْمَدْرَسَةِ.",
    "حَضَرَ خَالِدٌ.",
    "لَمْ يَكْتُبْ زَيْدٌ بِالْقَلَمِ.",
    "لَمْ يَكْتُبُ زَيْدٌ بِالْقَلَمِ.",
    "كَتَبَ زَيْدٌ بِالْقَلَمُ.",
    "كَتَبَ زَيْدٌ بِالْحَجَرِ.",
    "الْكِتَابُ فَوْقَ الطَّاوِلَةِ.",
    "كتب زيد بالقلم في البيت. ثم خرج زيد إلى المدرسة صباحًا.",
    "كتب زيد بالقلم وقرأ خالد في البيت ثم لعب زيد.",
)


def run_owner(requests):
    """Call the repository's Python owner in developer test mode only."""
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from tools.grammar_catalog.document116 import analyze

    if requests is not None:
        return [analyze(request) for request in requests]
    cases = [analyze({"text": text}) for text in DEFAULT_TEXTS]
    before = next(
        case
        for case in cases
        if case["compound"]["status"] == "LICENSED"
        and len(case["clauses"]) > 1
        and case["clauses"][0]["phrases"]
    )
    for target in (
        "c0.p0.semantic",
        "c0.p0.attachment",
        "c0.concept",
        "link1",
        "compound",
    ):
        node = next(row for row in before["graph"] if row["id"] == target)
        after = analyze({"text": before["text"], "withdraw": node["positive"]})
        if (
            after["compound"]["status"] == "LICENSED"
            or after["compound"]["id"] is not None
        ):
            raise AssertionError("withdrawal did not revoke compound " + target)
        cases.append(after)
    if analyze({"text": before["text"]}) != before:
        raise AssertionError(
            "restoring the evidence did not restore the original result"
        )
    for text, wid in [
        (before["text"], "law.property.قلم"),
        (DEFAULT_TEXTS[-2], "support.c0.p1.attachment"),
    ]:
        after = analyze({"text": text, "withdraw": [wid]})
        if after["compound"]["status"] != "DEFER":
            raise AssertionError("missing required property or second attachment")
        cases.append(after)
    span = before["clauses"][0]["phrases"][0]["target"]["span"]
    evidence = [
        {
            "id": name,
            "source_sha256": before["source_sha256"],
            "span": span,
            "claim": name,
            "entity": "pencil",
            "positive": True,
        }
        for name in ("binding", "condition", "clearance")
    ]
    evidence.append(dict(evidence[-1], id="broken", positive=False))
    for withdrawn in ([], ["obs.broken"], ["obs.clearance"]):
        cases.append(
            analyze(
                {"text": before["text"], "witnesses": evidence, "withdraw": withdrawn}
            )
        )
    ambiguous = analyze({"text": "قرأ زيد الكتاب في البيت."})
    witnesses = [
        {
            "id": f"a{i}",
            "source_sha256": ambiguous["source_sha256"],
            "span": ambiguous["clauses"][0]["phrases"][0]["span"],
            "claim": "attachment",
            "positive": sign,
        }
        for i, sign in enumerate([True, False])
    ]
    cases.append(ambiguous)
    for withdrawn, expected in (
        ([], "CONFLICT"),
        (["obs.a1"], "LICENSED"),
        (["obs.a0"], "REJECT"),
    ):
        result = analyze(
            {"text": ambiguous["text"], "witnesses": witnesses, "withdraw": withdrawn}
        )
        if result["compound"]["status"] != expected:
            raise AssertionError("unexpected decision on signed attachments")
        cases.append(result)
    pen = json.loads(
        (ROOT / "examples/io_gateway/document_reference.json").read_text(encoding="utf-8")
    )["payload"]["input"]
    for gone, expected in (([], "LICENSED"), (["obs.pen"], "DEFER")):
        result = analyze(dict(pen, reference_mode="licensed-v1", withdraw=gone))
        if result["references"][0]["status"] != expected:
            raise AssertionError("unexpected pen binding after reference replay")
        cases.append(result)
    for text in (
        "الكتاب الذي قرأه زيد في البيت.",
        "الطالبان اللذان خرجا في البيت.",
        "أَنَا فِي الْبَيْتِ.",
        "سافر زيد أمس.",
        "أين القلم؟",
    ):
        cases.append(analyze({"text": text, "reference_mode": "licensed-v1"}))
    for name in ("relative", "views", "context", "proposition"):
        f = ROOT / f"examples/io_gateway/document_reference_{name}.json"
        payload = json.loads(f.read_text(encoding="utf-8"))["payload"]["input"]
        doc = analyze(payload)
        if doc["compound"]["status"] != "LICENSED":
            raise AssertionError("unlicensed reference example: " + name)
        cases.append(doc)
        for w in payload["witnesses"]:
            loss = analyze(dict(payload, withdraw=["obs." + w["id"]]))
            if loss["compound"]["status"] != "DEFER":
                raise AssertionError("stale reference example: " + name)
            cases.append(loss)
    return cases


def inventory_replay(stage, check):
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from tools.grammar_catalog.document116.reference_forms import _inventory, derive
    from tools.grammar_catalog.document116.proof import Graph

    traces = []
    for rows in _inventory().values():
        for row in rows:
            graph = Graph({})
            trace = derive(graph, "r" + str(len(traces)), row)
            traces.append(dict(trace=trace, graph=graph.close()))
    if not traces:
        raise AssertionError("empty reference inventory")
    (stage / "inventory.json").write_text(json.dumps(traces, ensure_ascii=False), encoding="utf-8")
    count = json.loads(check("--run", "Replay.lean", "--inventory", "inventory.json"))
    if count != sum(len(t["trace"]["stages"]) for t in traces):
        raise AssertionError("partial inventory replay")
    return dict(readings=len(traces), forms=len({t["trace"]["citation"] for t in traces}), stages=count)


def run_checks(data, executable: str) -> dict:
    path = shutil.which(executable)
    if path is None:
        raise FileNotFoundError("Lean 4.34.1 is required")
    if not isinstance(data, list) or not data:
        raise ValueError("expected a nonempty list of document analyses")
    for d in data:
        if hashlib.sha256(d["text"].encode("utf-8")).hexdigest() != d["source_sha256"]:
            raise ValueError("source digest mismatch")
    exe = Path(os.path.abspath(path))
    toolchain = (FORMAL / "lean-toolchain").read_text(encoding="utf-8").strip()
    environment = {
        **os.environ,
        "PATH": str(exe.parent) + os.pathsep + os.environ["PATH"],
    }
    version = subprocess.check_output(
        [str(exe), "--version"], cwd=FORMAL, env=environment, text=True
    ).strip()
    if "version " + toolchain.split(":v")[-1] + "," not in version:
        raise RuntimeError("wrong toolchain: " + version)
    subprocess.run(
        ["lake", "build", "Nabt.Sequence", "Nabt.SemanticInference", "Nabt.DiscourseEvidence"],
        cwd=FORMAL,
        env=environment,
        timeout=240,
        check=True,
        stdout=subprocess.PIPE,
    )
    model = HERE / "DocumentProof.lean"
    reference = HERE / "Reference116.lean"
    reader = HERE / "Replay.lean"
    names, examples = [], []
    for module, namespace in (
        (model, "DocumentConcept"),
        (reference, "DocumentConcept.Reference116"),
    ):
        source = module.read_text(encoding="utf-8")
        declarations = re.findall(r"^theorem (\w+)", source, re.MULTILINE)
        if not declarations:
            raise AssertionError("empty theorem audit for " + module.name)
        names.extend(f"{namespace}.{name}" for name in declarations)
        examples.extend(re.findall(r"^example ", source, re.MULTILINE))
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for p in (model, reference, reader, FORMAL / "lean-toolchain"):
            shutil.copyfile(p, stage / p.name)
        env = {
            **environment,
            "LEAN_PATH": os.pathsep.join(
                [str(stage), str(FORMAL / ".lake/build/lib/lean")]
            ),
        }

        def lean(*args):
            result = subprocess.run(
                [str(exe), *args],
                cwd=stage,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                timeout=180,
                check=False,
            )
            if (
                result.returncode
                or "warning:" in result.stdout
                or "sorryAx" in result.stdout
            ):
                raise RuntimeError(result.stdout[:3000])
            return result.stdout.strip()

        lean("-o", "DocumentProof.olean", model.name)
        lean("-o", "Reference116.olean", reference.name)
        audit = "import Reference116\n" + "".join(
            f"#print axioms {name}\n" for name in names
        )
        (stage / "AuditLocal.lean").write_text(audit, encoding="utf-8")
        dependencies = lean("AuditLocal.lean")
        if not all(f"{name}'" in dependencies for name in names):
            raise AssertionError("incomplete local audit")
        data_bytes = json.dumps(
            data, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode()
        (stage / "documents.json").write_bytes(data_bytes)
        stats = json.loads(lean("--run", reader.name, "documents.json"))
        expected = {
            "cases": len(data),
            "decisions": sum(len(d["graph"]) for d in data),
            "clauses": sum(len(d["clauses"]) for d in data),
            "phrases": sum(len(c["phrases"]) for d in data for c in d["clauses"]),
            "referenceStages": sum(
                len(r["derivation"]["stages"])
                for d in data
                for ref in d.get("references", [])
                for r in ref["readings"]
            ),
        }
        if (
            any(stats[k] != v for k, v in expected.items())
            or stats["licensed"] != stats["staleRejected"]
        ):
            raise AssertionError("partial replay")
        mutations = tampering(data)
        (stage / "mutations.json").write_text(
            json.dumps(mutations, ensure_ascii=False), encoding="utf-8"
        )
        rejection_report = json.loads(
            lean("--run", reader.name, "--mutations", "mutations.json")
        )
        if rejection_report["rejected"] != len(mutations):
            raise AssertionError("incomplete tampering suite")
        return {
            "verification": "PASS",
            "lean": version,
            "local_integration_theorems": len(names),
            "local_examples": len(examples),
            "document_payload_sha256": hashlib.sha256(data_bytes).hexdigest(),
            "proof_sources_sha256": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (model, reference, reader)
            },
            "replay": stats,
            "reference_inventory": inventory_replay(stage, lean),
            "tampering_rejected": [m["reason"] for m in mutations],
            "scope": "Developer tests of a supplied finite proof DAG. No registration of new formal "
            "declarations, gateway admission, parsing completeness, or external truth asserted.",
        }


def tampering(data):
    """Independent structural adversaries. Status comparisons are never treated as evidence."""
    attacks = []

    def test(case, reason):
        mutated = deepcopy(case)
        attacks.append({"reason": reason, "document": mutated})
        return mutated

    base = data[0]
    test(base, "decision mismatch")["graph"][0]["status"] = "FORGED"
    test(base, "duplicate or empty node identity")["graph"].append(
        deepcopy(base["graph"][0])
    )
    test(base, "absent predecessor")["graph"][0]["requires"] = ["compound"]
    test(base, "compound members differ")["compound"]["members"] = []
    test(base, "bad source slice")["clauses"][0]["span"] = [0, 0]
    test(base, "external overclaim")["compound"]["external_cause"] = True
    test(base, "external overclaim")["compound"]["external_occurrence"] = True
    test(base, "external overclaim")["compound"]["adopted"] = True
    test(base, "external truth overclaim")["world_truth_established"] = True
    test(base, "bad ordered expression")["compound"]["expression"] = []
    if base["profiles"]:
        next(iter(test(base, "profile number mismatch")["profiles"].values()))[
            "number"
        ] = "0"
    test(base, "bad selection")["compound"]["id"] = (
        None if base["compound"]["status"] == "LICENSED" else "unearned"
    )
    multi = next(
        (
            d
            for d in data
            if len(d["clauses"]) > 1 and d["compound"]["status"] == "LICENSED"
        ),
        None,
    )
    if multi:
        test(multi, "external link overclaim")["links"][0]["causal_entailment"] = True
        test(multi, "missing or unexpected edge compound")["graph"][-1][
            "requires"
        ].remove("link1")
        bad = test(multi, "missing or unexpected edge link1")
        next(n for n in bad["graph"] if n["id"] == "link1")["requires"].remove(
            "c0.concept"
        )
    pp = next(
        (
            (d, i)
            for d in data
            for i, c in enumerate(d["clauses"])
            if c["phrases"] and d["compound"]["status"] == "LICENSED"
        ),
        None,
    )
    if pp:
        doc, i = pp
        test(doc, "bad A116 cell")["clauses"][i]["phrases"][0]["cells"] = [116]
        for node, dep in [("concept", "semantic"), ("proposition", "attachment")]:
            bad = test(doc, "missing or unexpected edge " + f"c{i}.{node}")
            row = next(n for n in bad["graph"] if n["id"] == f"c{i}.{node}")
            row["requires"].remove(f"c{i}.p0.{dep}")
    for doc in data:
        selected = next(
            (i for i, r in enumerate(doc.get("references", [])) if r["selected"] is not None),
            None,
        )
        if selected is not None:
            bad = test(doc, "bad reference projection")["references"][selected]
            bad["selected"]["kind"] = "FORGED"
            bad = test(doc, "bad reference slice")["references"][selected]
            bad["utf8_span"][1] += 1
            bad = test(doc, "bad reference number")["references"][selected]
            bad["readings"][0]["derivation"]["stages"][0]["number"] = "0"
            break
    for doc in data:
        join = next((r for r in doc["graph"] if r["rule"] == "A116_JOIN"), None)
        if join:
            bad = test(doc, "bad reference join")
            next(r for r in bad["graph"] if r["id"] == join["id"])["requires"].reverse()
            break
    return attacks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--requests", type=Path, help="JSON list of internal requests to analyze"
    )
    source.add_argument(
        "--input", type=Path, help="JSON list of already computed documents"
    )
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--save-input", type=Path)
    args = parser.parse_args()
    if args.input:
        data = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        requests = (
            json.loads(args.requests.read_text(encoding="utf-8"))
            if args.requests
            else None
        )
        data = run_owner(requests)
    report = run_checks(data, args.lean)
    if args.save_input:
        args.save_input.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
