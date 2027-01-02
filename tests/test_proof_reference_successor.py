import json
import unittest
from hashlib import sha256

from tools import proof_reference_successor as migration
from tools import interpretive_links_regression as oracle


class ReferenceLineage(unittest.TestCase):
    def test_all_v8_inputs_and_new_paths_are_retained(self):
        old = json.loads((migration.ROOT / migration.PRIOR).read_bytes())
        new = oracle.check_dependencies()
        self.assertLessEqual(migration.dependencies(), {r['path'] for r in new['files']})
        for row in old['files']:
            path = row['path']
            before = migration.predecessor_bytes(path, (migration.ROOT / path).read_bytes())
            self.assertEqual(row['sha256'], sha256(before).hexdigest())
            self.assertEqual(row['bytes'], len(before))

    def test_only_reviewed_successors_are_invertible(self):
        for name in migration.PATHS:
            data = (migration.ROOT / name).read_bytes()
            old = migration.predecessor_bytes(name, data)
            for wrong in (old, data[:-1], data + b' '):
                with self.assertRaisesRegex(ValueError, 'rollback'):
                    migration.predecessor_bytes(name, wrong)

    def test_predecessor_tampering(self):
        from unittest.mock import patch
        with patch.object(migration, 'ARCHIVE_SHA', '0' * 64), self.assertRaises(ValueError):
            migration.dependencies()
        with patch.object(migration, 'PRIOR_SHA', '0' * 64), self.assertRaises(ValueError):
            migration.dependencies()
