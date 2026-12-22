"""Recheck every Lean theorem and compare its executable semantics to meaning.py.

Usage: LEAN=lean python3 -B check_meaning3.py [path/to/meaning.py]
No third-party packages or network access are required.
"""
from collections import Counter
from fractions import Fraction
from itertools import product, zip_longest
from pathlib import Path
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LEAN = os.environ.get("LEAN", "lean")
OPS = ("GT", "GE", "LT", "LE", "EQ")
LARGE = (2**53, 2**53 + 1, 10**30 + 1)
INTEGERS = (*(-n for n in reversed(LARGE)), *range(-10, 11), *LARGE)
TAGS = {False: "F", None: "?", True: "T"}


def get_runtime():
    if len(sys.argv) > 2:
        raise SystemExit("usage: check_meaning3.py [path/to/meaning.py]")
    if len(sys.argv) == 2:
        return runpy.run_path(str(Path(sys.argv[1]).resolve(strict=True)))
    paths = [HERE.parent / "meaning.py", HERE / "meaning.py", HERE / "run3" / "meaning.py"]
    matches = [path for path in paths if path.is_file()]
    if len(matches) != 1:
        raise SystemExit("Supply the path to the intended meaning.py")
    return runpy.run_path(str(matches[0]))


def recheck():
    with tempfile.TemporaryDirectory() as tmp:
        def invoke(*args):
            return subprocess.check_output(
                [LEAN, "-DwarningAsError=true", *args],
                cwd=HERE, env=dict(os.environ, LEAN_PATH=tmp), text=True,
            ).splitlines()

        audit = invoke("-o", str(Path(tmp) / "Meaning3.olean"), "Meaning3.lean")
        source = (HERE / "Meaning3.lean").read_text(encoding="utf-8")
        names = re.findall(r"^theorem (\w+)", source, re.M)
        wanted = [f"'Meaning3.{n}' does not depend on any axioms" for n in names]
        if len(names) != 54 or audit != wanted:
            raise RuntimeError(f"Unexpected audit report: {audit!r}")
        rows = invoke("--run", "Meaning3Bridge.lean")
    return len(names), rows


def python_rows(api):
    """Use the actual API. Every tuple contains one Lean input and its Python runs."""
    for op, limit in product(OPS, INTEGERS):
        # The two positive factors represent different exact unit conversions.
        threshold = (Fraction(limit, 100), "length", Fraction(1, 10))
        for value in (*INTEGERS, None):
            x = None if value is None else Fraction(value, 1000)
            measured = None if x is None else (Fraction(value, 10), "length", Fraction(1, 100))
            prefix = f"{op},{limit},{'?' if value is None else value}"
            yield f"C,{prefix}", {
                "compare_int": api["compare"](op, limit, value),
                "compare_fraction": api["compare"](op, Fraction(limit, 1000), x),
                "measure_exact": api["measure"](op, threshold, measured),
            }
            if measured is not None:
                wrong_unit = (measured[0], "mass", measured[2])
                yield f"M,{prefix}", {"measure_mismatch": api["measure"](op, threshold, wrong_unit)}
    for xs in product(TAGS, repeat=6):
        yield "A," + ",".join(TAGS[x] for x in xs), {"analogy": api["analogy"](*xs)}


def main():
    api = get_runtime()
    theorems, rows = recheck()
    checks = Counter()
    for index, (line, item) in enumerate(zip_longest(rows, python_rows(api)), 1):
        if item is None or line is None:
            raise RuntimeError(f"Unexpected end of one table at row {index}")
        key, outcomes = item
        case, expected = line.rsplit(",", 1)
        if case != key:
            raise RuntimeError(f"Unexpected case {case!r} at row {index}, wanted {key!r}")
        for method, actual in outcomes.items():
            if expected != actual:
                raise RuntimeError(f"{key}, {method}: Lean={expected!r}, Python={actual!r}")
            checks[method] += 1
    print(json.dumps({
        "lean": subprocess.check_output([LEAN, "--version"], text=True).strip(),
        "theorems": theorems, "axiom_dependencies": 0,
        "lean_rows": len(rows), "python_checks": sum(checks.values()),
        "by_api": dict(checks),
        "scope": "Finite API comparisons on checked premises. Parsing, external facts and neural correctness excluded.",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
