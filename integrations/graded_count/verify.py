"""Check the separate Lean integration and compare every bounded DP cell."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from shutil import which
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAL = ROOT / "formal"
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from nabt.machine import MAX_WEIGHT, STATE_COUNT, Machine
from tools.grammar_catalog import graded_count as graded
from tools.lexical_training.ntp_recursive import MAX_CELLS


def compare(lines):
    data = iter(lines)
    checks = 0

    def check(expected, name):
        nonlocal checks
        observed = json.loads(next(data, "null"))
        if (type(observed) is not list or observed != list(expected)
                or json.dumps(observed) != json.dumps(expected)):
            raise ValueError(f"Lean export mismatch at {name}")
        checks += 1

    classes, rows, flags = graded.projection()
    check(classes, "partition")
    waqf = Machine()
    check([waqf.pot(q) for q in range(STATE_COUNT)], "potentials")
    for i, row in enumerate(rows):
        check([list(t) for t in row], f"multiplicities {i}")
    for wasl in (False, True):
        m = Machine("wasl" if wasl else "waqf")
        check([int(f[int(wasl)]) for f in flags], m.mode)
        labels = ("UNLICENSED_SHAPE", "COUNTED", "DEFER")
        for q in range(STATE_COUNT):
            check([labels.index(graded.disposition(m.final(q), w)) for w in range(MAX_CELLS + 1)],
                  ("processing", m.mode, q))
        for f in range(3 * MAX_WEIGHT + 3):
            for w in range(MAX_WEIGHT + 1):
                check([graded._count(wasl, f, w, i) for i in range(13)], (m.mode, f, w))
        for q in range(STATE_COUNT):
            for w in range(MAX_WEIGHT + 1):
                if graded.cardinality(m, w, q) != m.count(w, q):
                    raise ValueError(f"Owner count mismatch at {(m.mode, q, w)}")
    if next(data, None) is not None:
        raise ValueError("Trailing export data")
    return {"checked_lines": checks, "dp_cells": 2 * 51 * 17 * 13,
            "runtime_histograms": STATE_COUNT,
            "processing_decisions": 2 * STATE_COUNT * (MAX_CELLS + 1),
            "state_grades": 2 * STATE_COUNT * (MAX_WEIGHT + 1), "classes": len(rows),
            "scope": "finite execution comparison with theorem-backed Lean lookup"}


def compare_arabic(lines):
    from nabt.alphabet import CARRIERS
    from tools.grammar_catalog import graded_segments as sg

    stream = iter(lines)

    def check(expected, label):
        if json.dumps(json.loads(next(stream, "null"))) != json.dumps(expected):
            raise ValueError(f"Arabic export mismatch at {label}")

    check([sg.PLACE[c] for c in CARRIERS], "contact classes")
    check([sg.separator(q) for q in range(97)], "separator")
    tags = {"C": 1, "V": 2, "CV": 3}
    machine = Machine()
    for q in range(97):
        row = []
        for a in range(116):
            exit_state, cost = machine.transition(q, a)
            row.append(0 if exit_state == 96 else tags[sg.atom_role(a, cost)])
        check(row, ("transition", q))

    def sample(m, xs):
        analysis = m.analyse(xs)
        if not analysis.licensed:
            return [0]
        return [sg.FAMILIES.index(p["shape"]) + 1 for p in sg.project_analysis(analysis)]

    for mode in ("waqf", "wasl"):
        machine = Machine(mode)
        for a in range(116):
            check([sample(machine, (a, b)) for b in range(116)], (mode, a))
        for xs in ((84,), (84, 3), (84, 11), (84, 3, 11), (84, 11, 11), (84, 3, 11, 11)):
            check(sample(machine, xs), (mode, xs))
    from tools.grammar_catalog.graded_arabic import STAGES, _ledger
    if len(STAGES) != 14:
        raise ValueError("Stage count changed")
    for block in range(128):
        expected = []
        for mask in range(128 * block, 128 * (block + 1)):
            facts = {key for k, (_, keys) in enumerate(STAGES) if mask & (1 << k) for key in keys}
            expected.append([int(r["passed"]) for r in _ledger(facts).values()])
        check(expected, ("clearance", block))
    if next(stream, None) is not None:
        raise ValueError("Trailing Arabic export data")
    return {"group_assignments": 29, "separator_states": 97, "edge_tags": 97 * 116,
            "marked_pair_endings": 2 * 116 ** 2, "family_endings": 12, "stage_assignments": 2 ** 14}


def compare_octets(lines):
    from tools.grammar_catalog.graded_bytes import encode, decode
    stream = iter(lines)
    def check(words):
        numbers = json.loads(next(stream, "null"))
        if numbers != list(map(encode, words)) or list(map(decode, numbers)) != words:
            raise ValueError("Byte address comparison failed")
    check([bytes([i]) for i in range(256)])
    for i in range(256):
        check([bytes([i, j]) for j in range(256)])
    check([b"", bytes([0, 255, 0, 255])] +
          [s.encode() for s in ("يد", "يَدٌ", "كَتَبَ", "مَدَّ", "مَدَّ", "أُولَئِكَ")])
    if next(stream, None) is not None:
        raise ValueError("Trailing lexical fold data")
    return {"singletons": 256, "pairs": 65536, "extra": 8}


def compare_masks(lines):
    from nabt.alphabet import CARRIERS
    from tools.grammar_catalog.graded_partial import count
    from tools.grammar_catalog.graded_segments import MODES
    pairs = [count(a + b)["counts"] for a in CARRIERS for b in CARRIERS]
    if list(map(json.loads, lines)) != [[row[mode] for row in pairs] for mode in MODES]:
        raise ValueError("Partial pointing counts disagree with Lean")
    return {"carrier_pairs": len(pairs), "endpoints": len(MODES)}


def verify(lake):
    subprocess.run([lake, "build", "Nabt.BoundedLaw", "Nabt.MeaningPreservation",
                    "Nabt.NabtNtlNtpComposition", "Nabt.Sequence"], cwd=FORMAL, check=True, stdout=sys.stderr)
    lean = Path(which(lake) or lake).absolute().with_name("lean")
    with tempfile.TemporaryDirectory(prefix="graded-") as work:
        env = dict(os.environ, LEAN_PATH=os.pathsep.join([work, str(FORMAL / ".lake/build/lib/lean")]))
        failures = []
        for name in ("CountProof", "Certificate", "MeaningProof", "Export", "ProgressiveArabic", "ArabicExport", "LexicalFold", "MarkMask", "SentenceProof", "EvidenceClosure", "FiberTransfer"):
            if failures and name == "Export":
                raise ValueError("Lean verification failed in " + ", ".join(failures))
            src = HERE / (name + ".lean")
            if re.search(r"\b(sorry|admit|axiom|unsafe|native_decide)\b", src.read_text(encoding="utf-8")):
                raise ValueError(f"Disallowed proof construct in {name}")
            print(f"Checking {name}", file=sys.stderr, flush=True)
            cmd = [lean, "-j2", "-o", str(Path(work) / (name + ".olean")), src.name]
            with subprocess.Popen(cmd, cwd=HERE, env=env, text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as proc:
                for line in proc.stdout:
                    print(line, end="", file=sys.stderr, flush=True)
                    if "sorryAx" in line or "uses `sorry`" in line:
                        raise ValueError("Unchecked proof dependency")
                if proc.wait():
                    if name in ("Certificate", "MeaningProof", "LexicalFold", "MarkMask", "SentenceProof", "EvidenceClosure", "FiberTransfer"):
                        failures.append(name)
                        continue
                    raise subprocess.CalledProcessError(proc.returncode, cmd)
        if failures:
            raise ValueError("Lean verification failed in " + ", ".join(failures))
        # Run the compiled exporter once without elaborating its proofs again.
        runner = Path(work) / "Run.lean"
        runner.write_text("import Export\nimport ArabicExport\nimport LexicalFold\nimport MarkMask\nimport SentenceProof\nimport EvidenceClosure\nimport FiberTransfer\ndef main : IO Unit := do\n"
                          "  exportCounts\n  exportArabic\n  IO.println \"FOLD256\"\n  Nabt.LexicalFold.exportLexicalFold\n  IO.println \"MASKS\"\n  Nabt.MarkMask.exportMasks\n  IO.println \"SENTENCES\"\n  Nabt.SentenceProof.exportSentences\n", encoding="utf-8")
        data = subprocess.run([lean, "--run", runner.name], cwd=work, env=env,
                              stdout=subprocess.PIPE, text=True, check=True).stdout
        counts, marker, arabic = data.partition("ARABIC-A116\n")
        if not marker:
            raise ValueError("Missing Arabic conformance data")
        report = compare(line for line in counts.splitlines() if line.startswith("["))
        arabic, marker, octets = arabic.partition("FOLD256\n")
        if not marker:
            raise ValueError("Missing byte proof output")
        octets, marker, masks = octets.partition("MASKS\n")
        if not marker:
            raise ValueError("Missing mark-mask output")
        masks, marker, sentences = masks.partition("SENTENCES\n")
        if not marker or json.loads(sentences) != [1, 2, 1, 1, 1, 1, 2, 0, 0, 0, 0]:
            raise ValueError("Head or attachment probe changed")
        report["sentence_probes"] = {"structural_accept": 7, "rejected": 4}
        report["mark_masks"] = compare_masks(masks.splitlines())
        report["lexical_fold"] = compare_octets(octets.splitlines())
        report["progressive_arabic"] = compare_arabic(arabic.splitlines())
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", default="lake")
    print(json.dumps(verify(parser.parse_args().lake)))
