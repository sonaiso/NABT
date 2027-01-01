"""Exact successor identity; no acceptance from caller-recomputed manifests."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools import lafz_runtime_migration as migration
from tools import ci_prerequisite_migration as prerequisite
from tools import fde_runtime_migration as previous
from tools import interpretive_links_regression as oracle
from tools.text_evaluation.integrity import verify_code_freeze


class LafzRuntimeMigrationTests(unittest.TestCase):
    def _copy_current_inputs(self, root):
        manifest=migration.manifest()
        runtime=json.loads((migration.ROOT/migration.RUNTIME).read_bytes())
        names=migration.PATHS|set(manifest['assets'])|{r['path'] for r in runtime['files']}|migration.budget_successor.dependency_paths()
        for name in names:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(migration.ROOT/name,target)
        return manifest

    def test_exact111_file_runtime_preserves_all110_predecessor_bytes(self):
        migration.validate()
        current=verify_code_freeze(migration.ROOT/migration.RUNTIME,migration.ROOT)
        old=json.loads((migration.ROOT/'evidence/fde_sufficiency_v0_6/code_freeze_v0_6.json').read_bytes())
        before={r['path']:r for r in old['files']};after={r['path']:r for r in current['files']}
        self.assertEqual((len(before),len(after)),(110,111))
        self.assertEqual({p:after[p] for p in before},before)
        self.assertEqual(set(after)-set(before),{'src/nabt/lafz_raw_cells.py'})
        with self.assertRaisesRegex(ValueError,'exactly the authoritative'):
            verify_code_freeze(migration.ROOT/'evidence/fde_sufficiency_v0_6/code_freeze_v0_6.json',migration.ROOT)

    def test_exact_workflow_inverse_keeps_all_historical_migrations(self):
        current=(migration.ROOT/migration.WORKFLOW).read_bytes()
        restored=migration.restore_workflow(current)
        self.assertEqual(sha256(restored).hexdigest(),prerequisite.CURRENT_WORKFLOW_SHA256)
        self.assertEqual(sha256(previous.restore_workflow(current)).hexdigest(),previous.PREVIOUS_WORKFLOW_SHA256)
        previous.validate_migration()
        with self.assertRaisesRegex(ValueError,'rollback'):migration.restore_workflow(restored)
        with self.assertRaisesRegex(ValueError,'rollback'):prerequisite.restore_workflow(restored)

    def test_each_owned_source_rejects_rollback_and_any_unlisted_edit(self):
        value=migration.manifest();history=migration.historical_bytes(value)
        for row in value['files']:
            name=row['path'];current=(migration.ROOT/name).read_bytes()
            with self.subTest(path=name):
                self.assertEqual(migration.predecessor_bytes(name,current),history[name])
                self.assertNotEqual(current,history[name])
                with self.assertRaisesRegex(ValueError,'rollback'):migration.predecessor_bytes(name,history[name])
                with self.assertRaisesRegex(ValueError,'rollback'):migration.predecessor_bytes(name,current+b'\n')

    def test_all122_v6_dependency_rows_are_preserved_under_exact_inverse(self):
        frozen=json.loads((migration.ROOT/migration.PREVIOUS_DEPENDENCIES).read_bytes())
        self.assertEqual(len(frozen['files']),122)
        for row in frozen['files']:
            with self.subTest(path=row['path']):
                self.assertEqual(migration.previous_file_row(migration.ROOT/row['path']),row)
        result=oracle.check_dependencies()
        self.assertTrue({r['path'] for r in frozen['files']} <= {r['path'] for r in result['files']})
        self.assertTrue(migration.dependency_paths() <= {r['path'] for r in result['files']})

    def test_policy_changes_identity_only_and_preserves_all_cases_and_failures(self):
        before=json.loads((migration.ROOT/'evidence/fde_sufficiency_v0_6/regression_policy_v0_6.json').read_bytes())
        after=json.loads((migration.ROOT/migration.POLICY).read_bytes())
        identity={'runtime_file_count','runtime_freeze_sha256','runtime_snapshot_sha256','previous_policy_sha256','scope','review_timing'}
        self.assertEqual({k:v for k,v in before.items() if k not in identity},{k:v for k,v in after.items() if k not in identity})
        self.assertEqual(before['suites'],after['suites'])
        self.assertEqual(after['previous_policy_sha256'],sha256((migration.ROOT/'evidence/fde_sufficiency_v0_6/regression_policy_v0_6.json').read_bytes()).hexdigest())

    def test_forged_manifest_and_recomputed_checksum_do_not_grant_admission(self):
        value=deepcopy(migration.manifest());value['files'][0]['after']['sha256']='0'*64
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'forged.json';path.write_text(json.dumps(value))
            with patch.object(migration,'MIGRATION',path),self.assertRaisesRegex(ValueError,'Unapproved lafz migration'):
                migration.manifest()

    def test_changed_archive_rejected_even_after_a_successful_cached_read(self):
        migration.historical_bytes()
        value=migration.manifest()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/value['archive_filename']
            path.write_bytes((migration.DIRECTORY/value['archive_filename']).read_bytes()+b' ')
            with patch.object(migration,'DIRECTORY',root),self.assertRaisesRegex(ValueError,'archive changed'):
                migration.historical_bytes()

    def test_copied_current_inputs_reject_missing_changed_and_symlink_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self._copy_current_inputs(root);migration.validate(root)
            name='tools/word_evaluation.py';target=root/name;raw=target.read_bytes()
            target.write_bytes(raw+b'\n')
            with self.assertRaisesRegex(ValueError,'rollback'):migration.validate(root)
            target.unlink()
            with self.assertRaisesRegex(ValueError,'Missing or symlink'):migration.validate(root)
            elsewhere=root/'elsewhere.py';elsewhere.write_bytes(raw);target.symlink_to(elsewhere)
            with self.assertRaisesRegex(ValueError,'Missing or symlink'):migration.validate(root)

    def test_extra_runtime_file_and_changed_raw_owner_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self._copy_current_inputs(root)
            extra=root/'src/nabt/extra.py';extra.write_text('# unjustified\n')
            with self.assertRaisesRegex(ValueError,'not exact'):migration.validate(root)
            extra.unlink();target=root/'src/nabt/lafz_raw_cells.py';target.write_bytes(target.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError,'runtime source changed'):migration.validate(root)

    def test_new_dependency_freeze_cannot_drop_prior_rows(self):
        value=json.loads(oracle.DEPENDENCIES.read_bytes());value['files'].pop()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'incomplete.json';path.write_text(json.dumps(value))
            with patch.object(oracle,'DEPENDENCIES',path),self.assertRaisesRegex(ValueError,'Incomplete dependency inventory'):
                oracle.check_dependencies()

    def test_selectors_are_current_but_previous_makefile_is_immutable(self):
        selection=(migration.ROOT/'integrations/current_runtime_freeze.mk').read_text()
        self.assertIn('RUNTIME_FREEZE_VERSION ?= lafz_binary_bridge_v2\n',selection)
        self.assertIn('TEXT_CODE_FREEZE ?= '+migration.RUNTIME+'\n',selection)
        old=previous._historical_bytes(previous._manifest())
        self.assertEqual((migration.ROOT/'Makefile').read_bytes(),old['Makefile'])

if __name__=='__main__':unittest.main()
