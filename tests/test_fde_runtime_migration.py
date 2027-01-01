"""Current runtime identity migration preserves independent historical judgments."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import tarfile
import sys
import unittest
from unittest.mock import patch

from tools import fde_runtime_migration as migration
from tools import (arabic_coverage_postreview_v7 as holdout, construction_evaluation,
                   discourse_evaluation, inflection_evaluation, morphology_evaluation,
                   verify_construction_package as package, word_evaluation)
from tools.text_evaluation.integrity import verify_code_freeze

ROOT = Path(__file__).resolve().parents[1]
CURRENT = ROOT / "evidence/fde_sufficiency_v0_6/code_freeze_v0_6.json"
OLD = ROOT / "evidence/interpretive_links_v1/code_freeze_v1.json"
sys.path.insert(0, str(ROOT / "tools"))
try:
    from tools import governor_evaluation
finally:
    sys.path.remove(str(ROOT / "tools"))


class RuntimeIdentityMigrationTests(unittest.TestCase):
    def test_current_exact_inventory_preserves_every_predecessor_source(self):
        before = json.loads(OLD.read_bytes())
        # Replay the immutable110-file predecessor against its own exact archive.
        after = json.loads(CURRENT.read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = CURRENT.parent / after["archive_filename"]
            self.assertEqual(sha256(archive.read_bytes()).hexdigest(), after["archive_sha256"])
            with tarfile.open(archive, "r:gz") as saved:
                self.assertEqual({m.name for m in saved.getmembers()}, {r["path"] for r in after["files"]})
                for member in saved.getmembers():
                    self.assertTrue(member.isfile() and not Path(member.name).is_absolute() and ".." not in Path(member.name).parts)
                    target = root / member.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(saved.extractfile(member).read())
            self.assertEqual(verify_code_freeze(CURRENT, root), after)
        old_rows = {row["path"]: row for row in before["files"]}
        new_rows = {row["path"]: row for row in after["files"]}
        self.assertEqual(len(old_rows), 99)
        self.assertEqual({path: new_rows[path] for path in old_rows}, old_rows)
        self.assertTrue(set(new_rows) - set(old_rows))
        self.assertTrue(all(path.startswith("src/nabt/cognitive_fde/") for path in set(new_rows) - set(old_rows)))
        with self.assertRaisesRegex(ValueError, "exactly the authoritative"):
            verify_code_freeze(OLD, ROOT)

    def test_regression_policy_changes_only_runtime_identity_and_lineage(self):
        before = json.loads((ROOT / "evidence/interpretive_links_v1/regression_policy_v1.json").read_bytes())
        after = json.loads((CURRENT.parent / "regression_policy_v0_6.json").read_bytes())
        identity = {"runtime_file_count", "runtime_freeze_sha256", "runtime_snapshot_sha256",
                    "schema", "previous_policy_sha256", "scope", "review_timing"}
        self.assertEqual({k: v for k, v in after.items() if k not in identity},
                         {k: v for k, v in before.items() if k not in identity})
        self.assertEqual(after["suites"], before["suites"])
        self.assertEqual(after["previous_policy_sha256"], sha256((ROOT / "evidence/interpretive_links_v1/regression_policy_v1.json").read_bytes()).hexdigest())

    def test_workflow_inverse_preserves_commands_budgets_and_makefile(self):
        value = migration.validate_migration()
        current = (ROOT / ".github/workflows/ci.yml").read_bytes()
        restored = migration.restore_workflow(current)
        self.assertEqual(sha256(restored).hexdigest(), migration.PREVIOUS_WORKFLOW_SHA256)
        for changed in (current + b"# extra\n", current.replace(b"python -m unittest", b"echo skipped"),
                        current.replace(b"evidence/lafz_binary_bridge_v2/code_freeze_v2.json", b"evidence/fde_sufficiency_v0_6/code_freeze_v0_6.json"),
                        current.replace(b"timeout-minutes: 90", b"timeout-minutes: 120")):
            with self.subTest(changed=sha256(changed).hexdigest()), self.assertRaises(ValueError):
                migration.restore_workflow(changed)
        row = next(r for r in value["files"] if r["path"] == "Makefile")
        self.assertEqual(row["before"], row["after"])

    def test_unknown_manifest_cannot_enter_any_existing_runtime_pin_registry(self):
        freeze = json.loads(CURRENT.read_bytes())
        freeze["unapproved_authority"] = True
        raw = json.dumps(freeze, sort_keys=True).encode()
        unknown = sha256(raw).hexdigest()
        for pins in (governor_evaluation.APPROVED_CODE_FREEZES, holdout.RUNTIME_PINS, package.CODE_FREEZE_PINS, construction_evaluation.PINS,
                     discourse_evaluation.PINS, inflection_evaluation.PINNED_RUNTIME_FREEZES):
            self.assertNotIn(unknown, pins)
        self.assertNotIn(unknown, {v[0] for v in word_evaluation.CODE_FREEZES.values()})
        self.assertNotIn(unknown, {v[0] for v in morphology_evaluation.CODE_FREEZES.values()})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "unknown.json"
            path.write_bytes(raw)
            with self.assertRaisesRegex(governor_evaluation.oracle.ReplayValidationError, "not an explicitly approved snapshot"):
                governor_evaluation.verify_code_freeze(ROOT, path)
            checks = (lambda: construction_evaluation.runtime_snapshot(path, ROOT),
                      lambda: discourse_evaluation.runtime_snapshot(path, ROOT),
                      lambda: inflection_evaluation.runtime_snapshot(path, ROOT),
                      lambda: package.validate(Path(folder) / "no-build", path))
            for check in checks:
                with self.subTest(check=check), self.assertRaisesRegex(ValueError, "[Uu]napproved|not independently pinned"):
                    check()
            for module, name in ((word_evaluation, "verify_implementation_freeze"),
                                 (morphology_evaluation, "verify_runtime_freeze")):
                with patch.dict(module.CODE_FREEZE_PATHS, {"fde_sufficiency_v0_6": path}):
                    args = ("fde_sufficiency_v0_6",) if module is word_evaluation else (morphology_evaluation.snapshot(), "fde_sufficiency_v0_6")
                    with self.assertRaisesRegex(ValueError, "freeze|Freeze"):
                        getattr(module, name)(*args)

    def test_unknown_inventory_and_changed_source_migration_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "incomplete.json"
            freeze = json.loads(CURRENT.read_bytes())
            freeze["files"].pop()
            freeze["snapshot_sha256"] = sha256(json.dumps(freeze["files"], sort_keys=True,
                                                         separators=(",", ":")).encode()).hexdigest()
            path.write_text(json.dumps(freeze))
            with self.assertRaisesRegex(ValueError, "exactly the authoritative"):
                verify_code_freeze(path, ROOT)
            path.write_bytes(migration.MIGRATION.read_bytes() + b" ")
            with patch.object(migration, "MIGRATION", path), self.assertRaisesRegex(ValueError, "Unapproved runtime source migration"):
                migration.validate_migration()
