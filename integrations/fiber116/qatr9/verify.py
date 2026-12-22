"""Build local proofs, inspect axioms, and run the emitted relation and governor tables."""

from pathlib import Path
import tempfile, subprocess, os, re, itertools, json
from adjudicate import D, decide, moods, derive


def combine(both, a, b):
    if (
        type(both) != bool
        or a not in ("yes", "no", "openQ")
        or b not in ("yes", "no", "openQ")
    ):
        raise ValueError("invalid")
    absorbing = "no" if both else "yes"
    if absorbing in (a, b):
        return absorbing
    return "openQ" if "openQ" in (a, b) else a


def verify():
    lean = os.environ.get("LEAN", "lean")
    ver = subprocess.check_output([lean, "--version"], text=True)
    assert "4.34.1" in ver
    total = 0
    counts = {}
    for f, ns in [("QatrScope", "QatrScope"), ("Paths", "QatrPaths")]:
        src = (D / (f + ".lean")).read_text()
        names = re.findall(r"^theorem (\w+)", src, re.M)
        assert not re.search(r"\b(axiom|sorry|unsafe|admit|native_decide)\b", src)
        src += "\n" + "\n".join("#print axioms " + ns + "." + n for n in names) + "\n"
        expected = []
        if f == "QatrScope":
            src += """
open QatrScope in
#eval show IO Unit from do
  for r in [Rel.lt,.le,.gt,.ge,.eq,.ne] do
    for p in [Polarity.positive,.localNegative,.unresolved] do
      for z in [:9] do
        for y in [:9] do
          let s := assess [.nasb] true (some r) p (some (Int.ofNat z - 4)) (Int.ofNat y - 4)
          IO.println ("ROW " ++ (match s with
            | .yes => "SUFFICIENT"
            | .no => "BLOCKED"
            | .defer => "DEFER"
            | .conflict => "CONFLICT"))
  for g in [Governor.unknown,.clear,.lamNeg,.lan,.an .ordinary,.an .knowledge,.an .conjecture] do
    for five in [false,true] do
      for n in [Nun.unknown,.retained,.removed] do
        let ms := candidates g five n
        IO.println ("ROW " ++ String.intercalate "," (ms.map fun m => match m with
          | .raf => "raf" | .nasb => "nasb" | .jazm => "jazm"))
"""
            expected = [
                decide(derive(r, bool(n)) if n < 2 else None, k, x)
                for r, n, x, k in itertools.product(
                    ("LT", "LE", "GT", "GE", "EQ", "NE"),
                    range(3),
                    range(-4, 5),
                    range(-4, 5),
                )
            ]
            expected += [
                ",".join(moods(g, b, n))
                for g, b, n in itertools.product(
                    ["unknown", "free", "lam", "lan", "an", "knowledge", "conjecture"],
                    [False, True],
                    ["unknown", "retained", "removed"],
                )
            ]
        else:
            src += """
open QatrPaths in
#eval show IO Unit from do
  for both in [true,false] do
    for a in [State.yes,.no,.openQ] do
      for b in [State.yes,.no,.openQ] do
        IO.println ("ROW " ++ (match combine both a b with
          | .yes => "yes" | .no => "no" | .openQ => "openQ"))
"""
            expected = [
                combine(z, a, b)
                for z, a, b in itertools.product(
                    [True, False], ["yes", "no", "openQ"], ["yes", "no", "openQ"]
                )
            ]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Check.lean"
            p.write_text(src)
            c = subprocess.run(
                [lean, "-j1", "-DwarningAsError=true", str(p)],
                capture_output=True,
                text=True,
            )
            if c.returncode:
                raise RuntimeError((c.stdout + c.stderr)[:1150])
            lines = c.stdout.splitlines()
            ax = [line for line in lines if line.startswith("'")]
            assert len(ax) == len(names) and names
            for x in ax:
                assert "does not depend" in x or set(
                    x.split("[")[1].rstrip("]").split(", ")
                ) <= {"Classical.choice", "propext", "Quot.sound"}
            assert [v[4:] for v in lines if v.startswith("ROW ")] == expected
        counts[f] = {"theorems": len(names), "comparisons": len(expected)}
        total += len(names)
    print(json.dumps(dict(lean=ver.strip(), parts=counts, theorems=total), indent=2))


if __name__ == "__main__":
    verify()
