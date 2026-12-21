"""Kernel-check the thresholded circuit from the installed Fiber116 ledger.

The extraction and the link to the trained weights remain external to Lean.
Only integer signs for the bit reader and three gates enter the instance.
"""
from hashlib import sha256
import json
import base64
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog.fiber116 import _ledger, _signs  # noqa: E402


def render(model):
    # The first column is the MSB of each cell, but is stored at offset
    # zero within its block so that the bit index is exactly 7*x+j.
    rows = model['cells']
    if len(rows) != 116:
        raise ValueError('Incomplete learned tape')
    bits = [b for row in rows for b in _signs(row, 7)]
    for name, size in [('eq', 4), ('and', 4), ('not', 2)]:
        bits.extend(_signs(model['gates'][name], size))
    packed = sum(int(b) << i for i, b in enumerate(bits))
    return (HERE / 'CellTree.lean').read_text(encoding='utf-8') + f"""
namespace Nabt.Fiber.CellTree

def signs : Nat := {packed}

def installed : Gates where
  bit x j := signs.testBit (7 * x.val + j.val)
  xnor a b := signs.testBit (812 + 2 * a.toNat + b.toNat)
  both a b := signs.testBit (816 + 2 * a.toNat + b.toNat)
  flip a := signs.testBit (820 + a.toNat)

theorem installed_check : check installed = true := by decide +kernel

theorem installed_recovery (xs : Tape) : decode (emit installed xs) = some xs :=
  recover ((check_iff installed).mp installed_check) xs

theorem installed_grant (a b q : Tape) :
    grant installed a b q = true ↔ a = q ∧ b ≠ q :=
  verified_grant installed_check a b q

theorem installed_no_false_grant (a b q : Tape) (h : a ≠ q ∨ b = q) :
    grant installed a b q = false := by
  apply Bool.eq_false_iff.mpr
  intro yes
  obtain ⟨same,clear⟩ := (installed_grant a b q).mp yes
  exact h.elim (fun ne => ne same) (fun eq => clear eq)

end Nabt.Fiber.CellTree
"""


def verify(lean, model):
    source = render(model).encode('utf-8')
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'Installed.lean'
        path.write_bytes(source)
        subprocess.run([lean, '-j1', '-DwarningAsError=true', str(path)], check=True)
    return dict(weights_sha256=model['weights_sha256'], instance_sha256=sha256(source).hexdigest(),
                bit_checks=812, gate_checks=10, checks=822, instance_theorems=4)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: instantiate.py LEAN')
    model = _ledger()['model']
    if model is None:
        raise ValueError('No deployed tree')
    weights = json.loads((HERE / 'rows.json').read_text(encoding='utf-8'))
    raw = base64.b64decode(weights['data'], validate=True)
    if (weights['format'] != 'BF16_LE' or weights['tensor'] != 'lm_head.weight'
            or weights['first_row'] != 3 or weights['shape'] != [8, 4096]
            or len(raw) != 65536 or weights['sha256'] != sha256(raw).hexdigest()
            or weights['sha256'] != model['weights_sha256']):
        raise ValueError('Wrong replacement rows')
    print(json.dumps(verify(sys.argv[1], model), sort_keys=True))
