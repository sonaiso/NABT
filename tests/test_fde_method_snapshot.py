"""The external receipt must bind all fixed historical audit bytes."""
from hashlib import sha256
from pathlib import Path
import unittest
from tools.grammar_catalog import gateway


class MethodSnapshotBinding(unittest.TestCase):
    def test_every_retained_audit_asset_is_in_external_snapshot(self):
        root = Path(__file__).resolve().parents[1]
        bundle = root / 'evidence/fde_method_v1/audit_v0_3'
        files = list(bundle.rglob('*'))
        files = [p for p in files if p.is_file()]
        self.assertGreater(len(files), 1)
        snapshot = gateway.snapshot()
        for path in files:
            with self.subTest(path=path.name):
                self.assertEqual(snapshot['files'][path.relative_to(root).as_posix()],
                                 sha256(path.read_bytes()).hexdigest())
