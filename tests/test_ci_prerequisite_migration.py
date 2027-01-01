"""The reviewed CI prerequisite is exact; current rollback cannot grant admission."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools import ci_prerequisite_migration as migration
from tools import fde_runtime_migration as previous
from tools import interpretive_links_regression as oracle


class NativePrerequisiteMigration(unittest.TestCase):
    def test_exact_inverse_and_immutable_predecessor_chain(self):
        value = migration.validate()
        historical = migration.historical_bytes(value)
        current = (migration.ROOT / ".github/workflows/ci.yml").read_bytes()
        self.assertEqual(len(migration.INSERTION), 627)
        self.assertEqual(migration.restore_workflow(current), historical[".github/workflows/ci.yml"])
        self.assertEqual(sha256(previous.restore_workflow(current)).hexdigest(), previous.PREVIOUS_WORKFLOW_SHA256)
        previous.validate_migration()
        self.assertEqual(sha256((migration.DIRECTORY / "runtime_migration_before_v0_6.tar.gz").read_bytes()).hexdigest(),
                         "9fff5bcf837051bf0fa98ffea7445cdfaeaf76c031e396b0f1f6f23805f111c4")

    def test_entire_v5_inventory_preserved_and_v6_contains_its_lineage(self):
        frozen = json.loads((migration.DIRECTORY / "oracle_dependency_freeze_v5.json").read_bytes())
        self.assertEqual(len(frozen["files"]), 116)
        for row in frozen["files"]:
            with self.subTest(path=row["path"]):
                self.assertEqual(migration.previous_file_row(migration.ROOT / row["path"]), row)
        current = oracle.check_dependencies()
        self.assertTrue({r["path"] for r in frozen["files"]} <= {r["path"] for r in current["files"]})
        self.assertTrue(migration.dependency_paths() <= {r["path"] for r in current["files"]})

    def test_missing_duplicated_edited_or_rolled_back_workflow_rejected(self):
        current = (migration.ROOT / ".github/workflows/ci.yml").read_bytes()
        mutations = (
            current.replace(migration.INSERTION, b"", 1),
            current.replace(migration.INSERTION, migration.INSERTION * 2, 1),
            current.replace(b"contents: read", b"contents: write", 1),
            current.replace(b"timeout-minutes: 90", b"timeout-minutes: 120", 1),
            current.replace(b"build linguisticTruth", b"build lexicalDenotation", 1),
            current.replace(b"test -x formal/.lake/build/bin/linguisticTruth", b"true", 1),
            current.replace(b"python -m unittest", b"echo skipped", 1),
            current + b"# unrelated change\n",
        )
        for raw in mutations:
            with self.subTest(digest=sha256(raw).hexdigest()), self.assertRaises(ValueError):
                migration.restore_workflow(raw)

    def test_live_validation_rejects_old_ci_and_either_old_helper(self):
        historical = migration.historical_bytes()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in migration.PATHS:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((migration.ROOT / name).read_bytes())
            migration.validate(root)
            for name in sorted(migration.PATHS):
                target = root / name
                current = target.read_bytes()
                target.write_bytes(historical[name])
                try:
                    with self.subTest(path=name), self.assertRaisesRegex(ValueError, "rollback"):
                        migration.validate(root)
                finally:
                    target.write_bytes(current)

    def test_successor_manifest_and_archive_cannot_be_recomputed_by_caller(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("runtime_migration_v0_6.json", "oracle_dependency_freeze_v5.json",
                         "runtime_prerequisite_migration_v0_6_1.json", "runtime_prerequisite_before_v0_6_1.tar.gz"):
                shutil.copyfile(migration.DIRECTORY / name, root / name)
            with patch.object(migration, "DIRECTORY", root), patch.object(migration, "MIGRATION", root / migration.MIGRATION.name):
                manifest = migration.MIGRATION.read_bytes()
                migration.MIGRATION.write_bytes(manifest + b" ")
                with self.assertRaisesRegex(ValueError, "Unapproved prerequisite migration"):
                    migration.validate()
                migration.MIGRATION.write_bytes(manifest)
                archive = root / "runtime_prerequisite_before_v0_6_1.tar.gz"
                archive.write_bytes(archive.read_bytes() + b" ")
                with self.assertRaisesRegex(ValueError, "archive changed"):
                    migration.historical_bytes()
                forged = json.loads(manifest)
                forged["archive_sha256"] = sha256(archive.read_bytes()).hexdigest()
                migration.MIGRATION.write_text(json.dumps(forged))
                with self.assertRaisesRegex(ValueError, "Unapproved prerequisite migration"):
                    migration.validate()

    def test_dependency_successor_cannot_drop_a_predecessor_row(self):
        current = json.loads(oracle.DEPENDENCIES.read_bytes())
        forged = deepcopy(current)
        forged["files"].pop(0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "incomplete.json"
            path.write_text(json.dumps(forged))
            with patch.object(oracle, "DEPENDENCIES", path), self.assertRaisesRegex(ValueError, "Incomplete dependency inventory"):
                oracle.check_dependencies()
