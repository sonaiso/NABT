"""Exact identity successor and unchanged historical evidence boundaries."""
from copy import deepcopy
import ast
from hashlib import sha256
import json
import re
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools import computed_bridge_successor as migration
from tools import ci_budget_successor as budget
from tools import lafz_runtime_migration as lafz
from tools import interpretive_links_regression as oracle

class ComputedBridgeSuccessor(unittest.TestCase):
    def test_exact_v8_inventory_and_older_inverses_are_preserved(self):
        value=migration.validate()
        previous=json.loads((migration.ROOT/migration.PREVIOUS_DEPENDENCIES).read_bytes())
        self.assertEqual(len(previous['files']),139)
        self.assertEqual(sha256((migration.ROOT/migration.PREVIOUS_DEPENDENCIES).read_bytes()).hexdigest(),
                         migration.PREVIOUS_DEPENDENCIES_SHA256)
        for row in previous['files']:
            with self.subTest(path=row['path']):
                self.assertEqual(migration.previous_file_row(migration.ROOT/row['path']),row)
        for owner,count in ((budget,133),(lafz,122)):
            frozen=json.loads((owner.ROOT/owner.PREVIOUS_DEPENDENCIES).read_bytes())
            self.assertEqual(len(frozen['files']),count)
            for row in frozen['files']:
                self.assertEqual(owner.previous_file_row(owner.ROOT/row['path']),row)
        self.assertEqual({r['path'] for r in value['files']},migration.PATHS)

    def test_current_to_03fb_is_applied_once_even_outside_old_budget_paths(self):
        historical=migration.historical_bytes()
        for name in migration.PATHS:
            raw=(migration.ROOT/name).read_bytes()
            self.assertEqual(migration.predecessor_bytes(name,raw),historical[name])
            with self.assertRaisesRegex(ValueError,'rollback'):
                migration.predecessor_bytes(name,historical[name])
            if name not in budget.PATHS:
                self.assertEqual(budget.predecessor_bytes(name,raw),historical[name])
        self.assertFalse(migration.PATHS <= budget.PATHS)

    def test_rollback_truncation_extra_bytes_are_rejected_for_every_owned_path(self):
        old=migration.historical_bytes()
        for name in migration.PATHS:
            current=(migration.ROOT/name).read_bytes()
            for invalid in (old[name],current[:-1],current+b'\n'):
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'rollback'):
                    migration.predecessor_bytes(name,invalid)
        # An unrelated path is passed through, never certified by this inverse.
        self.assertEqual(migration.predecessor_bytes('unowned.py',b'changed'),b'changed')

    def test_manifest_and_closed_inventory_are_not_caller_recomputable(self):
        for field in ('files','assets','base_head','archive_sha256'):
            forged=deepcopy(migration.manifest())
            if field=='files': forged['files'].append(deepcopy(forged['files'][0]))
            elif field=='assets': forged['assets']['unowned.py']={'bytes':0,'sha256':'0'*64}
            else: forged[field]='0'*64
            with tempfile.TemporaryDirectory() as folder:
                p=Path(folder)/'forged.json';p.write_text(json.dumps(forged))
                with patch.object(migration,'MIGRATION',p),self.assertRaisesRegex(ValueError,'Unapproved computed'):
                    migration.manifest()

    def test_cached_archive_is_rehashed_before_each_use(self):
        value=migration.manifest();migration.historical_bytes()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/value['archive_filename']
            p.write_bytes((migration.DIRECTORY/value['archive_filename']).read_bytes()+b' ')
            with patch.object(migration,'DIRECTORY',Path(folder)),self.assertRaisesRegex(ValueError,'archive changed'):
                migration.historical_bytes()

    def test_live_inputs_and_assets_reject_missing_symlink_and_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            descriptor=migration.d30_manifest()
            d30_paths={migration.D30_DESCRIPTOR,migration.D30_ARCHIVE,
                       migration.D30_PREVIOUS_FREEZE,migration.D30_PREVIOUS_MIGRATION,
                       *descriptor['current_files'],*descriptor['added_files']}
            repair_paths={migration.REPAIR_DESCRIPTOR,migration.REPAIR_ARCHIVE,
                          migration.REPAIR_PREVIOUS_FREEZE,migration.REPAIR_PREVIOUS_MIGRATION,
                          *migration.REPAIR_SOURCE_PATHS,*migration.REPAIR_FAILURE_PATHS}
            for name in migration.PATHS | migration.ASSETS | d30_paths | repair_paths | {migration.PREVIOUS_DEPENDENCIES,migration.RUNTIME}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            migration.validate(root)
            for name in sorted(migration.PATHS | migration.ASSETS):
                target=root/name;raw=target.read_bytes();target.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaises(ValueError): migration.validate(root)
                target.write_bytes(raw)
            target=root/next(iter(migration.PATHS));raw=target.read_bytes();target.unlink()
            with self.assertRaisesRegex(ValueError,'Missing or symlink'):migration.validate(root)
            elsewhere=root/'elsewhere';elsewhere.write_bytes(raw);target.symlink_to(elsewhere)
            with self.assertRaisesRegex(ValueError,'Missing or symlink'):migration.validate(root)

    def test_v16_retains_historical_rows_and_dynamic_current_sources(self):
        checked=oracle.check_dependencies()
        value=json.loads(oracle.DEPENDENCIES.read_bytes())
        self.assertEqual(value['schema'],'nabt.interpretive-links-oracle-dependencies.v16')
        self.assertEqual(value['storage_repack']['status'],'LOCAL_CHECKED_STORAGE_REPACK')
        self.assertIs(value['storage_repack']['release_approval'],False)
        self.assertEqual(value['supersedes_failed_candidate_v9'],migration.FAILED_FREEZE_SHA256)
        self.assertEqual(value['previous_dependency_freeze_sha256'],migration.PREVIOUS_DEPENDENCIES_SHA256)
        paths={r['path'] for r in checked['files']}
        old=json.loads((migration.ROOT/migration.PREVIOUS_DEPENDENCIES).read_bytes())
        self.assertTrue({r['path'] for r in old['files']} <= paths)
        self.assertTrue(migration.dependency_paths() <= paths)
        self.assertIn('tools/cognitive_fde/typed_support.py',paths)
        self.assertIn('tools/cognitive_fde/signed_support.py',paths)
        self.assertIn('formal/Nabt/SignedSupportCertificate.lean',paths)

    def test_v16_omission_lineage_and_unlisted_byte_forgery_are_rejected(self):
        current=json.loads(oracle.DEPENDENCIES.read_bytes())
        for mode in ('omission','lineage','unlisted-byte'):
            value=deepcopy(current)
            if mode=='omission':
                value['files']=[r for r in value['files'] if r['path']!='tools/cognitive_fde/typed_support.py']
            elif mode=='lineage':value['previous_dependency_freeze_sha256']='0'*64
            else:
                next(r for r in value['files'] if r['path']=='tools/cognitive_fde/typed_support.py')['sha256']='0'*64
            with tempfile.TemporaryDirectory() as folder:
                p=Path(folder)/'forged.json';p.write_text(json.dumps(value))
                with patch.object(oracle,'DEPENDENCIES',p),self.assertRaises(ValueError):oracle.check_dependencies()

    def test_every_failed_v9_source_is_reconstructible_and_not_approved(self):
        frozen=json.loads((migration.ROOT/migration.FAILED_FREEZE).read_bytes())
        before=migration.failed_candidate_bytes()
        self.assertEqual(len(before),810)
        self.assertEqual(set(before),{r['path'] for r in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(before[row['path']])},row)
        descriptor=json.loads((migration.ROOT/migration.FAILED_DESCRIPTOR).read_bytes())
        self.assertEqual(descriptor['status'],'FAILED_NTP_JSON_SHAPE')
        self.assertIs(descriptor['release_approval'],False)
        self.assertNotEqual(before['tools/cognitive_fde/typed_support.py'],
                            (migration.ROOT/'tools/cognitive_fde/typed_support.py').read_bytes())

    def test_failed_candidate_cache_does_not_hide_archive_or_freeze_tampering(self):
        migration.failed_candidate_bytes()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in (migration.FAILED_DESCRIPTOR,migration.FAILED_FREEZE,
                         migration.STORAGE_DESCRIPTOR,*migration.STORAGE_PARTS):
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in (migration.FAILED_DESCRIPTOR,migration.FAILED_FREEZE,*migration.STORAGE_PARTS):
                target=root/name;raw=target.read_bytes();target.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaises(ValueError):
                    migration.failed_candidate_bytes(root)
                target.write_bytes(raw)

    def storage_copy(self, root, sources=False):
        names={migration.STORAGE_DESCRIPTOR,*migration.STORAGE_PARTS}
        if sources:
            names.add(migration.storage_manifest()['source_archive']['path'])
        for name in names:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(migration.ROOT/name,target)

    def test_storage_parts_reconstruct_original_byte_identity(self):
        descriptor=migration.storage_manifest()
        raw=migration.failed_archive_bytes()
        self.assertEqual(migration.record(raw),{
            'bytes':14979434,'sha256':migration.FAILED_ARCHIVE_SHA256})
        self.assertEqual(tuple(p['path'] for p in descriptor['parts']),migration.STORAGE_PARTS)
        self.assertTrue(all(p['bytes']<8000000 for p in descriptor['parts']))
        self.assertFalse((migration.ROOT/migration.FAILED_ARCHIVE).exists())

    def test_each_storage_part_tamper_is_rejected_after_cache_warmup(self):
        migration.failed_candidate_bytes()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.storage_copy(root)
            for name in migration.STORAGE_PARTS:
                path=root/name;raw=path.read_bytes()
                path.write_bytes(bytes([raw[0]^1])+raw[1:])
                with self.subTest(part=name),self.assertRaisesRegex(ValueError,'Storage part changed'):
                    migration.failed_archive_bytes(root)
                path.write_bytes(raw)

    def test_each_storage_part_deletion_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.storage_copy(root)
            for name in migration.STORAGE_PARTS:
                path=root/name;raw=path.read_bytes();path.unlink()
                with self.subTest(part=name),self.assertRaisesRegex(ValueError,'Missing or symlink'):
                    migration.failed_archive_bytes(root)
                path.write_bytes(raw)

    def test_swapped_part_bytes_and_descriptor_order_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.storage_copy(root)
            first,second=(root/name for name in migration.STORAGE_PARTS)
            a,b=first.read_bytes(),second.read_bytes()
            first.write_bytes(b);second.write_bytes(a)
            with self.assertRaisesRegex(ValueError,'Storage part changed'):
                migration.failed_archive_bytes(root)
            first.write_bytes(a);second.write_bytes(b)
            descriptor=migration.storage_manifest();descriptor['parts'].reverse()
            (root/migration.STORAGE_DESCRIPTOR).write_text(json.dumps(descriptor))
            with self.assertRaisesRegex(ValueError,'Storage descriptor changed'):
                migration.failed_archive_bytes(root)

    def test_recomputed_descriptor_and_assembled_cache_cannot_bypass_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.storage_copy(root)
            descriptor=migration.storage_manifest();descriptor['original']['sha256']='0'*64
            target=root/migration.STORAGE_DESCRIPTOR;before=target.read_bytes()
            target.write_text(json.dumps(descriptor))
            with self.assertRaisesRegex(ValueError,'Storage descriptor changed'):
                migration.failed_archive_bytes(root)
            target.write_bytes(before)
            (root/migration.FAILED_ARCHIVE).write_bytes(b'forged assembled cache')
            with self.assertRaisesRegex(ValueError,'assembled archive cache'):
                migration.failed_archive_bytes(root)

    def test_v10_all_815_inputs_are_restored_with_original_rows(self):
        restored=migration.checked_v10_bytes()
        frozen=json.loads((migration.ROOT/migration.CHECKED_FREEZE).read_bytes())
        self.assertEqual(len(restored),815)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        descriptor=migration.storage_manifest()
        self.assertEqual(descriptor['status'],'LOCAL_CHECKED_STORAGE_REPACK')
        self.assertIs(descriptor['release_approval'],False)
        self.assertEqual(migration.manifest()['base_head'],migration.BASE_HEAD)
        self.assertEqual(migration.manifest()['previous_dependency_freeze_sha256'],
                         migration.PREVIOUS_DEPENDENCIES_SHA256)

    def test_v10_and_v5_remain_original_and_predecessor_archive_tamper_fails(self):
        descriptor=migration.storage_manifest()
        for key in ('previous_dependencies','previous_migration'):
            row=descriptor[key]
            self.assertEqual(migration.record((migration.ROOT/row['path']).read_bytes()),
                             {'bytes':row['bytes'],'sha256':row['sha256']})
        before=migration.storage_source_bytes()
        self.assertEqual(set(before),migration.STORAGE_SOURCE_PATHS)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.storage_copy(root,sources=True)
            path=root/descriptor['source_archive']['path'];path.write_bytes(path.read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError,'Storage predecessor source archive changed'):
                migration.storage_source_bytes(root)

    def test_assets_are_exactly_catalogue_and_all_six_required_layer_indices(self):
        expected={'proof_catalog.json','grammar_link_summary.json','mantuq_proof_links.json',
                  'linguistic_proof_links.json','licensed_proof_links.json',
                  'article_proof_links.json','sourced_proof_links.json'}
        self.assertEqual({Path(name).name for name in migration.ASSETS},expected)
        source=ast.parse((migration.ROOT/'tests/test_current_proof_references.py').read_text())
        dictionaries=[node.value for node in ast.walk(source) if isinstance(node,ast.Assign)
                      and any(isinstance(target,ast.Name) and target.id=='fields' for target in node.targets)]
        self.assertEqual(len(dictionaries),1)
        self.assertEqual({name+'.json' for name in ast.literal_eval(dictionaries[0])}|{'proof_catalog.json'},expected)
        selector=(migration.ROOT/'integrations/current_proof_references.mk').read_text()
        selected=set(re.findall(r'\$\(NABT_PROOF_REFERENCE_DIR\)/([^\s]+\.json)',selector))
        self.assertTrue(selected<=expected)
        self.assertEqual({path.name for path in (migration.DIRECTORY/'integration').glob('*.json')},expected)

    def test_v11_all_821_inputs_are_restored_without_relabeling_its_local_checks(self):
        restored=migration.retained_v11_bytes()
        frozen=json.loads((migration.ROOT/migration.LAYER_PREVIOUS_FREEZE).read_bytes())
        self.assertEqual(len(restored),821)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        descriptor=migration.layer_manifest()
        self.assertEqual(descriptor['previous_status'],'CI_FAILED_MISSING_LAYER_INDICES')
        self.assertEqual(descriptor['reason'],'MISSING_CURRENT_LAYER_INDICES')
        self.assertIs(descriptor['proof_failure'],False)
        self.assertIs(descriptor['release_approval'],False)
        self.assertEqual(descriptor['retained_local_checks']['pass_events'],72)
        self.assertFalse(any('evidence/computed_bridge_v1/integration/'+name in restored
                             for name in descriptor['missing_assets']))

    def test_v11_restoration_rejects_changed_descriptor_freeze_migration_and_archive(self):
        migration.retained_v11_bytes()
        descriptor=migration.layer_manifest()
        names=[migration.LAYER_DESCRIPTOR,migration.LAYER_PREVIOUS_FREEZE,
               descriptor['previous_migration']['path'],descriptor['source_archive']['path']]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in names:
                path=root/name;raw=path.read_bytes();path.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'changed'):
                    migration.retained_v11_bytes(root)
                path.write_bytes(raw)

    def test_v6_v11_preserved_and_only_changed_sources_are_archived(self):
        descriptor=migration.layer_manifest()
        self.assertEqual(set(migration.layer_source_bytes()),migration.STORAGE_SOURCE_PATHS)
        for key in ('previous_dependencies','previous_migration'):
            row=descriptor[key]
            self.assertEqual(migration.record((migration.ROOT/row['path']).read_bytes()),
                             {'bytes':row['bytes'],'sha256':row['sha256']})
        self.assertEqual(migration.manifest()['base_head'],migration.BASE_HEAD)
        self.assertEqual(migration.manifest()['previous_dependency_freeze_sha256'],
                         migration.PREVIOUS_DEPENDENCIES_SHA256)

    def test_v12_all_827_inputs_are_restored_before_direct_entry_repair(self):
        restored=migration.retained_v12_bytes()
        frozen=json.loads((migration.ROOT/migration.DIRECT_PREVIOUS_FREEZE).read_bytes())
        self.assertEqual(len(restored),827)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        self.assertNotIn(migration.DIRECT_TEST,restored)
        self.assertEqual(set(migration.direct_entry_source_bytes()),migration.STORAGE_SOURCE_PATHS)

    def test_v16_inventory_keeps_cli_regression_and_retained_failure_records(self):
        paths=migration.dependency_paths()
        self.assertIn(migration.DIRECT_TEST,paths)
        self.assertTrue(migration.DIRECT_FAILURE_RECORDS <= paths)
        self.assertIn(migration.DIRECT_PREVIOUS_FREEZE,paths)
        value=migration.direct_entry_manifest()
        self.assertEqual(value['reason'],'DIRECT_SCRIPT_IMPORT_PACKAGE_ROOT_MISSING')
        self.assertEqual(value['previous_status'],'CI_FAILED_DIRECT_SCRIPT_IMPORT')
        self.assertIs(value['proof_failure'],False)
        self.assertIs(value['release_approval'],False)

    def test_v12_restoration_rejects_changed_descriptor_freeze_migration_and_archive(self):
        migration.retained_v12_bytes()
        descriptor=migration.direct_entry_manifest()
        names=[migration.DIRECT_DESCRIPTOR,migration.DIRECT_PREVIOUS_FREEZE,
               descriptor['previous_migration']['path'],descriptor['source_archive']['path']]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in names:
                path=root/name;raw=path.read_bytes();path.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'changed'):
                    migration.retained_v12_bytes(root)
                path.write_bytes(raw)

    def test_failed_ci_and_interrupted_make_remain_unqualified_and_tamper_rejected(self):
        records=migration.direct_entry_failure_bytes()
        prefix='evidence/computed_bridge_v1/direct_entry_failures_v8/'
        ci=json.loads(records[prefix+'ci_failure.json'])
        stopped=json.loads(records[prefix+'make3_final.json'])
        self.assertEqual(ci['exit_code'],1)
        self.assertIs(ci['unit_test_failure_observed'],False)
        self.assertEqual(stopped['status'],'INTERRUPTED')
        self.assertIs(stopped['release_qualified'],False)
        self.assertEqual(stopped['commands'][0]['exit_code'],-15)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in migration.DIRECT_FAILURE_RECORDS|{migration.DIRECT_DESCRIPTOR}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in sorted(migration.DIRECT_FAILURE_RECORDS):
                path=root/name;raw=path.read_bytes();path.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'failure record changed'):
                    migration.direct_entry_failure_bytes(root)
                path.write_bytes(raw)

    def test_v7_v12_remain_byte_exact_and_lineage_is_still_03fb_v8(self):
        value=migration.direct_entry_manifest()
        for key in ('previous_dependencies','previous_migration'):
            row=value[key]
            self.assertEqual(migration.record((migration.ROOT/row['path']).read_bytes()),
                             {'bytes':row['bytes'],'sha256':row['sha256']})
        self.assertEqual(migration.manifest()['base_head'],migration.BASE_HEAD)
        self.assertEqual(migration.manifest()['previous_dependency_freeze_sha256'],
                         migration.PREVIOUS_DEPENDENCIES_SHA256)

    def budget_copy(self, root, failures=False, runtime=False, upstream=False):
        names={migration.BUDGET_DESCRIPTOR,migration.BUDGET_ARCHIVE}
        if failures:names.update(migration.BUDGET_FAILURE_RECORDS)
        if runtime:names.add(migration.BUDGET_RUNTIME)
        if upstream:names.update({migration.UPSTREAM_DESCRIPTOR,*migration.UPSTREAM_PATHS})
        for name in names:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(migration.ROOT/name,target)

    def test_v13_all_840_inputs_and_previous_budget_are_reconstructible(self):
        restored=migration.retained_v13_bytes()
        frozen=json.loads((migration.ROOT/migration.BUDGET_PREVIOUS_FREEZE).read_bytes())
        self.assertEqual(len(restored),840)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        before=migration.budget_source_bytes()
        self.assertEqual(restored[migration.BUDGET_RUNTIME],before[migration.BUDGET_RUNTIME])
        self.assertNotEqual(restored[migration.BUDGET_RUNTIME],
                            (migration.ROOT/migration.BUDGET_RUNTIME).read_bytes())
        self.assertTrue(migration.BUDGET_ADDED_PATHS.isdisjoint(restored))

    def test_v10_v11_v12_use_exact_historical_budget_without_double_inverse(self):
        before=migration.budget_source_bytes()
        for loader,count in ((migration.checked_v10_bytes,815),
                             (migration.retained_v11_bytes,821),(migration.retained_v12_bytes,827)):
            restored=loader();self.assertEqual(len(restored),count)
            self.assertEqual(restored[migration.BUDGET_RUNTIME],before[migration.BUDGET_RUNTIME])
        # A layer's own older archive must win over the later 495 before-image.
        older=migration.storage_source_bytes()
        name='tools/interpretive_links_regression.py'
        self.assertNotEqual(older[name],before[name])
        with patch.object(migration,'budget_source_bytes',side_effect=AssertionError('double historical view')):
            self.assertEqual(migration.historical_v13_source(migration.ROOT,name,older),older[name])

    def test_v13_reconstruction_rejects_descriptor_archive_freeze_and_migration_tampering(self):
        migration.retained_v13_bytes()
        names=[migration.BUDGET_DESCRIPTOR,migration.BUDGET_ARCHIVE,
               migration.BUDGET_PREVIOUS_FREEZE,migration.BUDGET_PREVIOUS_MIGRATION]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in names:
                target=root/name;raw=target.read_bytes();target.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'changed'):
                    migration.retained_v13_bytes(root)
                target.write_bytes(raw)

    def test_current_budget_guard_rejects_rollback_and_unlisted_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.budget_copy(root,runtime=True)
            change=migration.validate_budget_change(root)
            self.assertEqual(change['before_cpu_wall_seconds'],[20,30])
            self.assertEqual(change['after_cpu_wall_seconds'],[120,180])
            target=root/migration.BUDGET_RUNTIME;current=target.read_bytes()
            for invalid in (migration.budget_source_bytes(root)[migration.BUDGET_RUNTIME],current[:-1],current+b'\n'):
                target.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError,'rollback'):migration.validate_budget_change(root)
            target.write_bytes(current);migration.validate_budget_change(root)

    def test_failed_make_and_sigxcpu_diagnostic_remain_unqualified(self):
        rows=migration.budget_failure_bytes();prefix='evidence/computed_bridge_v1/cognitive_budget_failures_v9/'
        failed=json.loads(rows[prefix+'make4/final.json'])
        measured=json.loads(rows[prefix+'diagnostic/final.json'])
        cpu=json.loads(rows[prefix+'diagnostic/communicate_1.json'])
        ci=json.loads(rows[prefix+'ci_terminal_summary.json'])
        self.assertEqual(failed['status'],'FAILED');self.assertEqual(failed['make_exit_code'],2)
        self.assertIs(failed['release_qualified'],False);self.assertIs(measured['qualification'],False)
        self.assertIs(measured['NTP_started'],False);self.assertEqual(cpu['returncode'],-24)
        self.assertEqual(cpu['termination_signal'],{'number':24,'name':'SIGXCPU'})
        self.assertEqual(measured['head'],migration.BUDGET_PREVIOUS_HEAD)
        self.assertIs(ci['all_required_workflows_success'],True)
        self.assertIs(ci['release_approved_by_this_audit'],False)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.budget_copy(root,failures=True)
            for name in sorted(migration.BUDGET_FAILURE_RECORDS):
                target=root/name;raw=target.read_bytes();target.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'failure record changed'):
                    migration.budget_failure_bytes(root)
                target.write_bytes(raw)

    def test_combined_inventory_pins_new_and_existing_budget_tests(self):
        paths=migration.dependency_paths()
        self.assertTrue(migration.BUDGET_ADDED_PATHS<=paths)
        self.assertTrue(migration.BUDGET_FAILURE_RECORDS<=paths)
        self.assertTrue(migration.UPSTREAM_PATHS<=paths)
        self.assertIn('tests/test_cognitive_graph.py',paths)
        self.assertIn('tests/test_io_gateway_replay_resources.py',paths)
        self.assertIn(migration.BUDGET_PREVIOUS_FREEZE,paths)
        self.assertEqual(migration.manifest()['cognitive_budget_repair'],migration.budget_repair_lineage())
        self.assertEqual(migration.manifest()['upstream_merge'],migration.upstream_lineage())

    def test_upstream_additions_are_byte_pinned_without_release_authority(self):
        value=migration.validate_upstream()
        self.assertEqual(len(value['files']),7);self.assertEqual(value['overlap_with_v13_840'],[])
        self.assertIs(value['release_approval'],False)
        self.assertEqual(migration.upstream_lineage()['status'],'IDENTITY_ONLY_PENDING_COMBINED_TREE_QUALIFICATION')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.budget_copy(root,upstream=True)
            migration.validate_upstream(root)
            for name in sorted({migration.UPSTREAM_DESCRIPTOR,*migration.UPSTREAM_PATHS}):
                target=root/name;raw=target.read_bytes();target.write_bytes(raw+b' ')
                with self.subTest(path=name),self.assertRaises(ValueError):migration.validate_upstream(root)
                target.write_bytes(raw)




    def test_v14_all_881_inputs_are_retained_without_relabeling_qualification(self):
        restored=migration.retained_v14_bytes()
        raw=(migration.ROOT/migration.D30_PREVIOUS_FREEZE).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),migration.D30_PREVIOUS_FREEZE_SHA256)
        frozen=json.loads(raw)
        self.assertEqual(len(restored),881)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        self.assertEqual(migration.d30_manifest()['authority'],'SOURCE_IDENTITY_ONLY')
        self.assertIs(migration.d30_manifest()['release_approval'],False)
        self.assertIs(migration.d30_manifest()['semantic_license'],False)

    def test_d30_historical_fallback_preserves_formal_inputs_in_all_older_views(self):
        before=migration.d30_source_bytes()
        names=('formal/Audit.lean','formal/Nabt.lean','formal/lakefile.lean','formal/theorems.json')
        for loader,count in ((migration.checked_v10_bytes,815),(migration.retained_v11_bytes,821),
                             (migration.retained_v12_bytes,827),(migration.retained_v13_bytes,840),
                             (migration.retained_v14_bytes,881)):
            restored=loader();self.assertEqual(len(restored),count)
            for name in names:
                self.assertEqual(restored[name],before[name])
                self.assertNotEqual(restored[name],(migration.ROOT/name).read_bytes())
        older={'formal/Nabt.lean':b'older layer owns its exact bytes'}
        with patch.object(migration,'d30_source_bytes',side_effect=AssertionError('double inverse')):
            self.assertEqual(migration.historical_v13_source(migration.ROOT,'formal/Nabt.lean',older),
                             older['formal/Nabt.lean'])

    def test_d30_gnumakefile_inverse_precedes_old_owner_and_rejects_rollback(self):
        name='GNUmakefile';current=(migration.ROOT/name).read_bytes()
        before=migration.d30_source_bytes()[name]
        self.assertNotIn(name,migration.PATHS)
        self.assertEqual(migration.predecessor_bytes(name,current),before)
        for bad in (before,current+b' ',current[:-1]):
            with self.assertRaisesRegex(ValueError,'rollback'):
                migration.predecessor_bytes(name,bad)
        self.assertEqual(migration.d30_predecessor_bytes('unowned.py',b'any'),b'any')
        for name in migration.PATHS:
            # The direct current-to-03fb mapping must not pass through e5 first.
            with patch.object(migration,'d30_predecessor_bytes',side_effect=AssertionError('double inverse')):
                self.assertEqual(migration.predecessor_bytes(name,(migration.ROOT/name).read_bytes()),
                                 migration.historical_bytes()[name])

    def test_d30_descriptors_and_cached_archive_cannot_be_replaced(self):
        migration.d30_source_bytes()
        names=(migration.D30_DESCRIPTOR,migration.D30_ARCHIVE,
               migration.D30_PREVIOUS_FREEZE,migration.D30_PREVIOUS_MIGRATION)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            for name in names:
                target=root/name;original=target.read_bytes();target.write_bytes(original+b' ')
                with self.subTest(path=name),self.assertRaises(ValueError):migration.d30_source_bytes(root)
                target.write_bytes(original)
            self.assertEqual(migration.d30_source_bytes(root),migration.d30_source_bytes())

    def test_d30_current_inventory_includes_route_registry_and_ci(self):
        value=migration.validate_d30_current()
        paths=migration.dependency_paths()
        for name in ('tools/entropy_framework/registry.json','tests/test_current_proof_references.py',
                     '.github/workflows/d30-completion.yml','tests/test_ntp_d30_completion.py',
                     'tools/grammar_catalog/d30_completion.py'):
            self.assertIn(name,paths)
        self.assertTrue(migration.ASSETS<=paths)
        self.assertTrue(migration.PREVIOUS_ASSETS<=paths)
        self.assertEqual(set(value['current_files']),migration.D30_SOURCE_PATHS-migration.D30_SELF_PATHS)
        self.assertEqual(value['self_pinned_by_current_freeze'],sorted(migration.D30_SELF_PATHS))
        checked={row['path']:row for row in oracle.check_dependencies()['files']}
        for name in migration.D30_SELF_PATHS:
            self.assertEqual(checked[name],{'path':name,**migration.record((migration.ROOT/name).read_bytes())})
            with self.assertRaisesRegex(ValueError,'self-source'):
                migration.d30_predecessor_bytes(name,(migration.ROOT/name).read_bytes())

    def test_d30_identity_lineage_cannot_be_promoted_or_removed(self):
        current=json.loads(oracle.DEPENDENCIES.read_bytes())
        self.assertEqual(current['d30_registration'],migration.d30_lineage())
        for changed in (None,{**migration.d30_lineage(),'release_approval':True}):
            forged=deepcopy(current)
            if changed is None:del forged['d30_registration']
            else:forged['d30_registration']=changed
            with tempfile.TemporaryDirectory() as folder:
                target=Path(folder)/'forged.json';target.write_text(json.dumps(forged))
                with patch.object(oracle,'DEPENDENCIES',target),self.assertRaises((ValueError,KeyError)):
                    oracle.check_dependencies()


    def test_v15_all_909_sources_and_failed_admission_are_retained(self):
        restored=migration.retained_v15_bytes()
        frozen=json.loads((migration.ROOT/migration.REPAIR_PREVIOUS_FREEZE).read_bytes())
        self.assertEqual(len(restored),909)
        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})
        for row in frozen['files']:
            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)
        failures=migration.repair_failure_bytes()
        record=json.loads(failures['evidence/computed_bridge_v1/a116_import_failures_v11/failure_record.json'])
        self.assertEqual(record['status'],'FAILED')
        self.assertEqual((record['passed'],record['skipped'],record['failures']),(663,5,1))
        self.assertIs(record['release_approval'],False)
        self.assertIs(record['whole_runtime_refinement'],False)

    def test_a116_test_before_image_survives_all_previous_views(self):
        name='tests/test_a116_unpack_refinement.py'
        original=migration.repair_source_bytes()[name]
        self.assertNotEqual(original,(migration.ROOT/name).read_bytes())
        for loader,count in ((migration.checked_v10_bytes,815),
                             (migration.retained_v11_bytes,821),
                             (migration.retained_v12_bytes,827),
                             (migration.retained_v13_bytes,840),
                             (migration.retained_v14_bytes,881),
                             (migration.retained_v15_bytes,909)):
            with self.subTest(loader=loader.__name__):
                restored=loader()
                self.assertEqual(len(restored),count)
                self.assertEqual(restored[name],original)

    def test_repair_exact_inverse_rejects_rollbacks_and_unlisted_bytes(self):
        previous=migration.repair_source_bytes()
        for name in migration.REPAIR_SOURCE_PATHS-migration.REPAIR_SELF_PATHS:
            current=(migration.ROOT/name).read_bytes()
            self.assertEqual(migration.repair_predecessor_bytes(name,current),previous[name])
            for bad in (previous[name],current+b' ',current[:-1]):
                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'rollback'):
                    migration.repair_predecessor_bytes(name,bad)
        self.assertEqual(migration.repair_predecessor_bytes('unowned.py',b'unchanged'),b'unchanged')
        self.assertEqual(migration.d30_predecessor_bytes('unowned.py',b'unchanged'),b'unchanged')
        with patch.object(migration,'repair_predecessor_bytes',side_effect=AssertionError('double inverse')):
            for name in migration.PATHS:
                self.assertEqual(migration.predecessor_bytes(name,(migration.ROOT/name).read_bytes()),
                                 migration.historical_bytes()[name])
        name='tests/test_computed_bridge_successor.py'
        self.assertEqual(migration.d30_predecessor_bytes(name,(migration.ROOT/name).read_bytes()),
                         migration.d30_source_bytes()[name])
        name='tests/test_a116_unpack_refinement.py'
        self.assertEqual(migration.d30_predecessor_bytes(name,(migration.ROOT/name).read_bytes()),
                         previous[name])

    def test_repair_oldest_archive_keeps_priority(self):
        name='tools/interpretive_links_regression.py'
        oldest=migration.d30_source_bytes()[name]
        with patch.object(migration,'historical_v15_source',side_effect=AssertionError('older owner already selected')):
            self.assertEqual(migration.historical_v14_source(migration.ROOT,name),oldest)

    def test_repair_descriptor_archive_failures_and_pins_reject_tampering(self):
        value=migration.validate_repair_current()
        paths={migration.REPAIR_DESCRIPTOR,migration.REPAIR_ARCHIVE,
               migration.REPAIR_PREVIOUS_FREEZE,migration.REPAIR_PREVIOUS_MIGRATION,
               *migration.REPAIR_FAILURE_PATHS,*migration.REPAIR_SOURCE_PATHS}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in paths:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(migration.ROOT/name,target)
            migration.validate_repair_current(root)
            for name in sorted(paths-migration.REPAIR_SELF_PATHS):
                target=root/name;raw=target.read_bytes()
                target.write_bytes(raw+b' ')
                with self.subTest(path=name,mutation='bytes'),self.assertRaises(ValueError):
                    migration.validate_repair_current(root)
                target.write_bytes(raw)
                target.unlink()
                with self.subTest(path=name,mutation='missing'),self.assertRaisesRegex(ValueError,'Missing or symlink'):
                    migration.validate_repair_current(root)
                target.write_bytes(raw)
                elsewhere=root/'same-bytes-outside-selected-path'
                elsewhere.write_bytes(raw)
                target.unlink();target.symlink_to(elsewhere)
                with self.subTest(path=name,mutation='same-bytes-symlink'),self.assertRaisesRegex(ValueError,'Missing or symlink'):
                    migration.validate_repair_current(root)
                target.unlink();target.write_bytes(raw);elsewhere.unlink()
            migration.validate_repair_current(root)
            self.assertEqual(migration.repair_manifest(root),value)

    def test_repair_lineage_and_self_source_cannot_promote_authority(self):
        descriptor=migration.validate_repair_current()
        self.assertEqual(descriptor['authority'],'SOURCE_IDENTITY_ONLY')
        for field in ('release_approval','semantic_license','whole_runtime_refinement'):
            self.assertIs(descriptor[field],False)
        self.assertEqual(set(descriptor['current_files']),
                         migration.REPAIR_SOURCE_PATHS-migration.REPAIR_SELF_PATHS)
        self.assertEqual(descriptor['self_pinned_by_current_freeze'],sorted(migration.REPAIR_SELF_PATHS))
        current=json.loads(oracle.DEPENDENCIES.read_bytes())
        self.assertEqual(current['a116_import_repair'],migration.a116_import_lineage())
        checked={row['path']:row for row in oracle.check_dependencies()['files']}
        for name in migration.REPAIR_SELF_PATHS:
            self.assertEqual(checked[name],{'path':name,**migration.record((migration.ROOT/name).read_bytes())})
            with self.assertRaisesRegex(ValueError,'self-source'):
                migration.repair_predecessor_bytes(name,(migration.ROOT/name).read_bytes())
        for changed in (None,{**migration.a116_import_lineage(),'release_approval':True}):
            forged=deepcopy(current)
            if changed is None:del forged['a116_import_repair']
            else:forged['a116_import_repair']=changed
            with tempfile.TemporaryDirectory() as folder:
                target=Path(folder)/'forged.json';target.write_text(json.dumps(forged))
                with patch.object(oracle,'DEPENDENCIES',target),self.assertRaises((ValueError,KeyError)):
                    oracle.check_dependencies()

if __name__=='__main__':unittest.main()
