"""Recheck Scope6.lean, inspect each named theorem, and compare with scope6.py."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LEAN = os.environ.get("LEAN", "lean")
FLAGS = ["-j1", "-DwarningAsError=true"]
OPS = {"LE", "LT", "GT", "GE", "EQ", "NE"}
AXIOMS = {"propext", "Quot.sound", "Classical.choice"}
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[2] / "tools/grammar_catalog"))
import scope6  # noqa: E402


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def compare_rows(rows):
    counts = Counter()
    seen = set()
    point_ops, fact_ops = set(), set()
    for row in rows.splitlines():
        fields = row.split()
        kind, op, *args, lean_result = fields
        check(op in OPS, row)
        key = tuple(fields[:-1])
        check(key not in seen, f"duplicate row {row}")
        seen.add(key)
        if kind == "invert":
            expected = scope6.invert(op)
        elif kind == "point":
            k, v = args
            expected = scope6.decide(op, int(k), None if v == "none" else int(v))
            point_ops.add(op)
        elif kind == "fact":
            k, f, v = args
            expected = scope6._compare(op, Fraction(k), f, Fraction(v))
            fact_ops.add((op, f))
        else:
            raise RuntimeError(row)
        check(lean_result == expected, f"Lean {row} vs Python {expected}")
        counts[kind] += 1
    check(counts == {"invert": 6, "point": 936, "fact": 6084}, counts)
    check(point_ops == OPS, "missing operator")
    check(fact_ops == {(r, f) for r in OPS for f in OPS}, "missing pair")
    return {"matched": sum(counts.values()), "by_kind": dict(counts), "mismatches": 0}


def audit_lemmas(source, tmp, lean):
    names = re.findall(r"^theorem ([a-z0-9_]+)\b", source, re.M)
    check(len(set(names)) == len(names) > 0, "unexpected theorem declarations")
    check(
        not re.search(r"\b(?:sorry|admit|axiom|opaque|unsafe|extern)\b", source),
        "unexpected declaration or placeholder",
    )
    check(
        re.findall(r"^import .+$", source, re.M) == ["import Init"],
        "unexpected imports",
    )
    audit = tmp / "Audit.lean"
    audit.write_text(
        "import Scope6\n" + "".join(f"#print axioms Scope6.{name}\n" for name in names),
        encoding="utf-8",
    )
    lines = lean(str(audit)).splitlines()
    check(len(lines) == len(names), "unexpected audit length")
    dependencies = Counter()
    for name, line in zip(names, lines):
        prefix = f"'Scope6.{name}' "
        check(line.startswith(prefix), line)
        tail = line[len(prefix) :]
        if tail == "does not depend on any axioms":
            dependencies["none"] += 1
        else:
            match = re.fullmatch(r"depends on axioms: \[([^\]]+)\]", tail)
            check(match is not None, line)
            group = match[1].split(", ")
            check(set(group) <= AXIOMS, line)
            dependencies[", ".join(group)] += 1
    return {
        "named_theorems": len(names),
        "dependency_groups": dict(dependencies),
        "nonstandard_axioms": [],
        "placeholders": 0,
    }


def main():
    version = subprocess.check_output([LEAN, "--version"], text=True).strip()
    check("version 4.34.1," in version, version)
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        tmp = Path(folder)
        env = dict(os.environ, LEAN_PATH=folder)

        def lean(*args):
            result = subprocess.run(
                [LEAN, *FLAGS, *args],
                cwd=HERE,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            check(result.returncode == 0, result.stdout)
            return result.stdout

        source = (HERE / "Scope6.lean").read_text(encoding="utf-8")
        check(
            lean("-o", str(tmp / "Scope6.olean"), "Scope6.lean") == "",
            "compiler output",
        )
        audit = audit_lemmas(source, tmp, lean)
        comparison = compare_rows(lean("--run", "Rows.lean"))
        files = [
            "Scope6.lean",
            "Rows.lean",
            "verify.py",
            "../../../tools/grammar_catalog/scope6.py",
        ]
        digests = {f: sha256((HERE / f).read_bytes()).hexdigest() for f in files}
        print(
            json.dumps(
                {
                    "lean": version,
                    "flags": FLAGS,
                    "imports": ["Init"],
                    "audit": audit,
                    "crosscheck": comparison,
                    "sha256": digests,
                },
                indent=2,
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
