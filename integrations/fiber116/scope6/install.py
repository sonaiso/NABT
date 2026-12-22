"""Stage the signed addend beside an installed, pinned NABT base. Never overwrite it."""

from pathlib import Path
from hashlib import file_digest
import json, os, sys, shutil, tempfile, zipfile

HERE = Path(__file__).resolve().parent


def digest(p):
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def install(destination, inputs):
    base = destination.parent
    if not base.is_dir() or base.is_symlink():
        raise ValueError("Install the pinned ALLaM base first")
    if (
        destination.is_symlink()
        or destination.exists()
        or base.resolve() != base.absolute()
    ):
        raise ValueError("Use a new directory under the installed model")
    manifest = HERE.parents[2] / "tools/grammar_catalog/data/sanad116/step6.json"
    if (
        digest(manifest)
        != "81639e978c287a6a7bd4e954e3c4e997a52b5b9f40822b50baeef355e6e06e34"
    ):
        raise ValueError("Wrong step")
    m = json.loads(manifest.read_bytes())
    for name, v in m["base_pins"].items():
        p = base / name
        if p.is_symlink() or p.stat().st_size != v["size"] or digest(p) != v["sha256"]:
            raise ValueError("Wrong ALLaM checkpoint")
    todo = {}
    for k, v in m["tensors"].items():
        for ext, field, n in [
            ("bits", "sha256", v["size"] // 8),
            ("zero", "zero_sha256", 4 * v["zeros"]),
        ]:
            if v[field]:
                todo["run6/delta/" + k + "." + ext] = (n, v[field])
    if len(m["tensors"]) != 291:
        raise ValueError("Incomplete update")
    staging = Path(tempfile.mkdtemp(dir=base, prefix=".new-step-"))
    try:
        for name, chunk in json.loads((HERE / "chunks.json").read_bytes()).items():
            p = inputs / name
            if p.is_symlink() or digest(p) != chunk["sha256"]:
                raise ValueError("Bad part " + name)
            with zipfile.ZipFile(p) as z:
                for item in z.infolist():
                    n, pin = todo.pop(item.filename)
                    if item.file_size != n:
                        raise ValueError("size")
                    target = staging / Path(item.filename).name
                    with z.open(item) as a, target.open("xb") as b:
                        shutil.copyfileobj(a, b)
                    if digest(target) != pin:
                        raise ValueError("verification")
        if todo or destination.exists() or destination.is_symlink():
            raise ValueError("incomplete or conflicting")
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    print("verified", m["parameters"], "parameters in", len(m["tensors"]), "tensors")


if __name__ == "__main__":
    install(HERE.parents[2] / "artifacts/local/sanad116/step6", Path(sys.argv[1]))
