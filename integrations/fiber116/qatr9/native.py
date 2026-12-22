"""Use the existing NABT conditional reader, building only in a temporary tree.

LEAN=/tmp/lean116/bin/lean python -B qatr9/native.py trial7/formal
The optional JSON transport requires Lean.olean. A lean installation with
Init and Std alone runs the same casesFor directly via a tiny IO wrapper.
"""

from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    formal = Path(sys.argv[1]).resolve()
    if (formal / "formal").is_dir():
        formal = formal / "formal"
    lean = shutil.which(os.environ.get("LEAN", "lean"))
    if not lean:
        raise RuntimeError("Lean 4.34.1 is required")
    book = formal.parent / "src/nabt/data/source_evidence/qatr.txt"
    wanted = {"nun_deleted": ["nasb", "jazm"], "nun_retained": ["raf"]}
    with tempfile.TemporaryDirectory(prefix="qatr-native-") as tmp:
        out = Path(tmp)
        env = dict(os.environ, LEAN_PATH=tmp)

        def run(*args, stdin="", cwd=formal):
            p = subprocess.run(
                [lean, *args],
                cwd=cwd,
                input=stdin,
                text=True,
                env=env,
                capture_output=True,
                timeout=80,
            )
            if p.returncode:
                raise RuntimeError((p.stdout + p.stderr)[-2500:])
            return p.stdout.strip()

        version = run("--version").splitlines()[0]
        assert "version 4.34.1," in version
        lib = Path(run("--print-prefix")) / "lib/lean"
        sources = {}

        def build(name):
            if name in sources or name in {"Init", "Std", "Lean"}:
                return
            path = Path(*name.split(".")).with_suffix(".lean")
            src = formal / path
            for dep in re.findall(r"^import ([A-Za-z0-9_.]+)", src.read_text(), re.M):
                build(dep)
            target = (out / path).with_suffix(".olean")
            target.parent.mkdir(parents=True, exist_ok=True)
            run("-j1", "-o", str(target), str(path))
            sources[name] = digest(src)

        build("Nabt.QatrReading")
        wrapper = out / "Direct.lean"
        wrapper.write_text("""import Nabt.QatrReading
open Nabt.QatrReading
def label : Nabt.Governors.Case → String
 | .nasb => "nasb" | .raf => "raf" | .jarr => "jarr" | .jazm => "jazm"

def main : IO Unit := do
  IO.println sourceSha256
  for mark in [Mark.nunDeleted, Mark.nunRetained] do
    let q : Query := ⟨.verb, mark, some [.fKhamsaW]⟩
    let q' : Query := ⟨.verb, mark, none⟩
    IO.println (mark.label ++ " " ++ String.intercalate "," ((casesFor q).map label))
    IO.println (mark.label ++ " " ++ String.intercalate "," ((casesFor q').map label))
""")
        lines = run("-j1", "--run", wrapper.name, cwd=out).splitlines()
        assert len(lines) == 5 and lines[0] == digest(book), lines
        for index, (mark, target) in enumerate(wanted.items()):
            for row in lines[1 + 2 * index : 3 + 2 * index]:
                label, cases = row.split()
                assert (label, cases.split(",")) == (mark, target), row
        transport = "not run: Lean.olean unavailable, used Std direct wrapper"
        if (lib / "Lean.olean").is_file():
            build("ProbeJson")
            reqs = [
                dict(kind="verb", mark=m, classes=None, proposed=None) for m in wanted
            ]
            data = "".join(json.dumps(req) + "\n" for req in reqs)
            result = run("-j1", "--run", "QatrReadingMain.lean", stdin=data)
            replies = [json.loads(s) for s in result.splitlines()]
            assert [s["cases"] for s in replies] == list(wanted.values())
            transport = "QatrReadingMain JSONL verified"
            sources["QatrReadingMain"] = digest(formal / "QatrReadingMain.lean")
        receipt = dict(
            version=version,
            tool="lean --run",
            reader="Nabt.QatrReading.casesFor",
            source_sha256=lines[0],
            explicit_class_and_open_class=wanted,
            source_modules=sources,
            authority="CONDITIONAL_TABLE_ONLY",
            json_transport=transport,
        )
    Path(__file__).with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
