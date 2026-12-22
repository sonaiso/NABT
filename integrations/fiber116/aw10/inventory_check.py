"""Replay the inherited NABT inventory and excerpt rules, outside the source tree.

LEAN=/path/to/lean python inventory_check.py [NABT_ROOT] [--check]
The numbers identify this edition. They do not validate the new Arabic exercises.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

PINS = {
    "formal/Nabt/ClassicalLanguageEvidence.lean": "065013819368bc4004477e3907f119432bb7eb8f4be6338846cf40cd1ad6a988",
    "formal/Nabt/AwamilInventory.lean": "226bed5dfb011e6d57bc463db4169185ee2aaf4d52c0259d094c6d575ff1429e",
    "formal/Nabt/AwamilRules.lean": "d7ea49957f3fd93f1d74e1c329df09b7ad17b8905c9009d5d5c3e8447d779e25",
    "evidence/mantuq_mafhum/awamil_inventory.json": "de54722920383d3b3a1b4992389787d0c5cb6b891541ef3ebde287b6222f049e",
    "evidence/classical_language/sources/awamil_jurjani_excerpt.metadata.json": "bc123f577bce55eb3b0a1bb8a321a80a3f5e3ce447c66a2d9181ccec9cf0a02e",
}
DUMP = r"""
#eval show IO Unit from do
  for e in Nabt.AwamilInventory.entries do
    IO.println s!"ROW {e.number}\t{e.name}\t{e.page}\t{e.group}\t{e.family}"
"""


def require(valid, message):
    if not valid:
        raise ValueError(message)


def check(root):
    lean = os.environ.get("LEAN", "lean")
    env = dict(os.environ, ELAN_TOOLCHAIN="leanprover/lean4:v4.34.1")
    version = subprocess.check_output([lean, "--version"], text=True, env=env).strip()
    require((root / "formal/lean-toolchain").read_text().strip() == "leanprover/lean4:v4.34.1"
            and version.startswith("Lean (version 4.34.1,"), version)
    for path, digest in PINS.items():
        require(sha256((root / path).read_bytes()).hexdigest() == digest, path)
    directory = root / "evidence/mantuq_mafhum"
    catalog = json.loads((directory / "awamil_inventory.json").read_bytes())
    tsv = (directory / "sources/awamil_inventory.tsv").read_bytes()
    require(sha256(tsv).hexdigest() == catalog["inventory_sha256"], "inventory TSV")
    headers, *rows = tsv.decode().splitlines()
    fields = headers.split("\t")
    require(len(rows) == 100 and rows == [
        "\t".join(str(entry[key]) for key in fields) for entry in catalog["rows"]
    ], "catalogue and TSV differ")
    path = root / catalog["source_metadata"]
    metadata = json.loads(path.read_bytes())
    require(metadata["source_scan"]["sha256"] == catalog["source_scan_sha256"], "scan metadata")
    excerpt = path.parent / metadata["local_file"]
    require(sha256(excerpt.read_bytes()).hexdigest() == metadata["sha256"]
            and excerpt.stat().st_size == metadata["bytes"], "excerpt bytes")

    theorem_counts, names = {}, []
    with TemporaryDirectory() as temp:
        def run(*args):
            p = subprocess.run([lean, "-j1", "-DwarningAsError=true", *args], cwd=temp,
                               env=dict(env, LEAN_PATH=temp), text=True, timeout=120,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            require(p.returncode == 0, p.stdout)
            return p.stdout

        (Path(temp) / "Nabt").mkdir()
        for file in PINS:
            if file.endswith(".lean"):
                source = (root / file).read_text(encoding="utf-8")
                module = Path(file).stem
                require(not re.search(r"\b(sorry|admit|axiom)\b", source), file)
                found = re.findall(r"^(?:theorem|lemma) (\w+)", source, re.M)
                theorem_counts[module] = len(found)
                names.extend(f"Nabt.{module}.{name}" for name in found)
                copy = Path("Nabt") / Path(file).name
                (Path(temp) / copy).write_text(source, encoding="utf-8")
                run("-o", copy.with_suffix(".olean"), copy)
        audit = "import Nabt.AwamilInventory\nimport Nabt.AwamilRules\n"
        audit += "".join(f"#print axioms {name}\n" for name in names) + DUMP
        (Path(temp) / "Audit.lean").write_text(audit)
        output = run("Audit.lean")
    require([x[4:] for x in output.splitlines() if x.startswith("ROW ")] == rows,
            "Lean inventory differs from TSV")
    for name in names:
        require(f"'{name}' " in output, f"missing axiom report for {name}")
    axioms = sorted({a.strip() for group in re.findall(r"depends on axioms: \[([^]]*)\]", output)
                     for a in group.split(",")})
    require("sorryAx" not in output and set(axioms) <= {"Quot.sound", "propext", "Classical.choice"},
            "unexpected axiom: " + repr(axioms))
    return dict(lean=version, pinned_files=PINS, theorem_counts=theorem_counts, axioms=axioms,
                sorry=False, lean_tsv_json_equal_rows=len(rows), tsv_sha256=catalog["inventory_sha256"],
                pdf_sha256_metadata_only=catalog["source_scan_sha256"],
                excerpt_verified_sha256=metadata["sha256"],
                scope="Inherited inventory, excerpt rules and their dependency only. No PDF verification.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true", help="compare to saved result without writing")
    args = parser.parse_args()
    root = args.repo or next(p for p in Path(__file__).resolve().parents
                             if (p / "formal/Nabt/AwamilInventory.lean").is_file())
    report = check(root.resolve())
    target = Path(__file__).with_suffix(".json")
    if args.check:
        require(report == json.loads(target.read_bytes()), "saved report differs")
    else:
        target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(report["theorem_counts"], report["lean_tsv_json_equal_rows"])
