"""Install an operator-provided pinned checkpoint for the existing NTP review.

Run outside the gateway, once, on an idle checkout. Copies files, never downloads.
"""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / "artifacts/local/sanad116"
MANIFEST = ROOT / "tools/grammar_catalog/data/sanad116/pins.json"
SHA = "fd78874b83dffe988e48ffd946d30b0765898c9cd6296c360ba923daf25abbcd"


def check(folder, pins):
    for name, record in pins.items():
        path = folder / name
        if (
            not path.is_file()
            or path.is_symlink()
            or path.stat().st_size != record["size"]
        ):
            raise ValueError(f"Unexpected file or length: {name}")
        with path.open("rb") as fh:
            if hashlib.file_digest(fh, "sha256").hexdigest() != record["sha256"]:
                raise ValueError(f"Digest mismatch: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, nargs="?", help="Omit to verify current installation"
    )
    args = parser.parse_args()
    raw = MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA or DEST.resolve() != DEST:
        raise ValueError("Check manifest and installation path")
    pins = json.loads(raw)
    if args.source is None:
        check(DEST, pins)
    else:
        if DEST.exists():
            raise FileExistsError(DEST)
        DEST.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DEST.parent) as work:
            pending = Path(work) / "checked"
            pending.mkdir()
            for name in pins:
                shutil.copyfile(args.source / name, pending / name)
            check(pending, pins)
            pending.rename(DEST)
    print(f"Verified {len(pins)} ALLaM files at {DEST}")


if __name__ == "__main__":
    main()
