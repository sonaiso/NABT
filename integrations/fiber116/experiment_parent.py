"""Frozen parent of both all-layer trials. No runtime profile chooses this directory."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent / 'experiment_parent'
LEDGER = 'b8e7f7f7248d4f0fe3bdb509c10e1c29aef6edb8deb616dd1e33ff36fd0d9837'
ROWS = 'abf135588d6519786da8b6378cc9664ed155f06e4d55075400ce410a5b4779d4'
WEIGHTS = '30fbde09b93f0cda8f4da0515d5a8e939a6dcd97e8a74285882dedbc73426d78'


def _read(name, pin):
    path = HERE / name
    if HERE.is_symlink() or path.is_symlink() or path.stat().st_size > 100000:
        raise ValueError('Noncanonical experiment parent')
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError('Changed experiment parent')
    return json.loads(raw)


def ledger():
    return _read('fiber116_v1.json', LEDGER)


def rows():
    return _read('rows.json', ROWS)
