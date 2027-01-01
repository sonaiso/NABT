"""Exact CI budget migration boundaries; these tests do not execute native owners."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from tools import ci_budget_successor as budget
from tools import lafz_runtime_migration as lafz
from tools import ci_prerequisite_migration as prerequisite
from tools import interpretive_links_regression as oracle

class BudgetSuccessorTests(unittest.TestCase):
    def test_workflow_commands_tests_and_non_gateway_budgets_are_preserved(self):
        old = budget.historical_bytes()
        for name, before, after in (
                (budget.WORKFLOW, budget.BEFORE_BUDGET, budget.AFTER_BUDGET),
                (budget.NATIVE_WORKFLOW, budget.BEFORE_NATIVE, budget.AFTER_NATIVE)):
            raw = (budget.ROOT / name).read_bytes()
            self.assertEqual(old[name].count(before), 1)
            self.assertEqual(old[name].replace(before, after, 1), raw)
            self.assertEqual(old[name].count(b"- name:"), raw.count(b"- name:"))
        native = (budget.ROOT / budget.NATIVE_WORKFLOW).read_bytes()
        self.assertIn(b"matrix.suite == 'gateway' && 90 || 75", native)
        self.assertIn(b"timeout-minutes: 5", native)
        self.assertIn(b'run: test "$SUITES_RESULT" = success', native)

    def test_every_source_rejects_rollback_truncation_and_extra_byte(self):
        value = budget.validate(); old = budget.historical_bytes()
        for row in value["files"]:
            name = row["path"]; raw = (budget.ROOT / name).read_bytes()
            with self.subTest(path=name):
                self.assertEqual(budget.predecessor_bytes(name, raw), old[name])
                self.assertNotEqual(raw, old[name])
                for wrong in (old[name], raw + b"\n", raw[:-1]):
                    with self.assertRaisesRegex(ValueError, "rollback"):
                        budget.predecessor_bytes(name, wrong)

    def test_workflow_composes_with_all_historical_exact_inverses(self):
        raw = (budget.ROOT / budget.WORKFLOW).read_bytes()
        self.assertEqual(sha256(lafz.restore_workflow(raw)).hexdigest(),
                         prerequisite.CURRENT_WORKFLOW_SHA256)
        with self.assertRaises(ValueError):
            lafz.restore_workflow(budget.historical_bytes()[budget.WORKFLOW])

    def test_all133_v7_and122_v6_rows_restore_exactly(self):
        old = json.loads((budget.ROOT / budget.PREVIOUS_DEPENDENCIES).read_bytes())
        self.assertEqual(len(old["files"]), 133)
        for row in old["files"]:
            self.assertEqual(budget.previous_file_row(budget.ROOT / row["path"]), row)
        older = json.loads((lafz.ROOT / lafz.PREVIOUS_DEPENDENCIES).read_bytes())
        self.assertEqual(len(older["files"]), 122)
        for row in older["files"]:
            self.assertEqual(lafz.previous_file_row(lafz.ROOT / row["path"]), row)
        rows = oracle.check_dependencies()["files"]
        self.assertTrue({r["path"] for r in old["files"]} <= {r["path"] for r in rows})
        self.assertTrue(budget.dependency_paths() <= {r["path"] for r in rows})

    def test_recomputed_manifest_claim_is_not_authority(self):
        forged = deepcopy(budget.manifest())
        forged["files"][0]["after"]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "forged.json"; path.write_text(json.dumps(forged))
            with patch.object(budget, "MIGRATION", path):
                with self.assertRaisesRegex(ValueError, "Unapproved CI budget migration"):
                    budget.manifest()

    def test_archive_is_rehashed_after_successful_cached_read(self):
        value = budget.manifest(); budget.historical_bytes()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / value["archive_filename"]).write_bytes(
                (budget.DIRECTORY / value["archive_filename"]).read_bytes() + b" ")
            with patch.object(budget, "DIRECTORY", root):
                with self.assertRaisesRegex(ValueError, "archive changed"):
                    budget.historical_bytes()

    def test_missing_tampered_and_symlink_sources_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in budget.PATHS | {budget.PREVIOUS_DEPENDENCIES, budget.RUNTIME}:
                target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(budget.ROOT / name, target)
            budget.validate(root)
            target = root / budget.WORKFLOW; raw = target.read_bytes()
            target.write_bytes(raw + b"\n")
            with self.assertRaisesRegex(ValueError, "rollback"): budget.validate(root)
            target.unlink()
            with self.assertRaisesRegex(ValueError, "Missing or symlink"): budget.validate(root)
            elsewhere = root / "elsewhere.yml"; elsewhere.write_bytes(raw); target.symlink_to(elsewhere)
            with self.assertRaisesRegex(ValueError, "Missing or symlink"): budget.validate(root)

    def test_current_profile_cannot_drop_history_or_change_lineage(self):
        value = json.loads(oracle.DEPENDENCIES.read_bytes())
        for change in ("drop", "lineage", "runtime"):
            forged = deepcopy(value)
            if change == "drop":
                forged["files"] = [r for r in forged["files"] if r["path"] != budget.PREVIOUS_DEPENDENCIES]
            elif change == "lineage": forged["previous_dependency_freeze_sha256"] = "0" * 64
            else: forged["runtime_freeze_sha256"] = "0" * 64
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "forged.json"; path.write_text(json.dumps(forged))
                with self.subTest(change=change), patch.object(oracle, "DEPENDENCIES", path):
                    with self.assertRaises(ValueError): oracle.check_dependencies()

    def test_no_runtime_or_formal_source_is_part_of_transition(self):
        self.assertEqual(sha256((budget.ROOT / budget.RUNTIME).read_bytes()).hexdigest(),
                         budget.RUNTIME_SHA256)
        self.assertFalse(any(name.startswith(("src/", "formal/")) for name in budget.PATHS))

if __name__ == "__main__": unittest.main()

