#!/usr/bin/env python3
"""Prepare A116 import identity successor on exact 3c; no tests or release approval."""
import argparse
import ast
import gzip
from hashlib import sha1, sha256
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import traceback

HEAD = '3c269706fd8e51a63a2e2cfdd549b654db337b00'
TREE = '2691caf44afe50bbb01d044dd34703fcdb2dcdc9'
PREFIX = 'evidence/computed_bridge_v1/'
HELPER = 'tools/computed_bridge_successor.py'
ORACLE = 'tools/interpretive_links_regression.py'
SUCCESSOR_TEST = 'tests/test_computed_bridge_successor.py'
UNPACK_TEST = 'tests/test_a116_unpack_refinement.py'
MODIFIED = frozenset((HELPER, ORACLE, SUCCESSOR_TEST, UNPACK_TEST))
OLD_FREEZE = PREFIX + 'oracle_dependency_freeze_v15.json'
OLD_FREEZE_SHA = 'cce169aa5665fb65bacd1280de0f2761f94490755efc5342a7e88fbc5307ef43'
OLD_MIGRATION = PREFIX + 'runtime_migration_v10.json'
OLD_MIGRATION_SHA = 'a52d12cae56da46b7ca8b57e9d0f82f0545e83b0dced345911d497577b32a6ac'
DESCRIPTOR = PREFIX + 'a116_import_v11.json'
ARCHIVE = PREFIX + 'a116_import_before_v11.tar.gz'
MIGRATION = PREFIX + 'runtime_migration_v11.json'
FREEZE = PREFIX + 'oracle_dependency_freeze_v16.json'
FAILURE_LOG = PREFIX + 'a116_import_failures_v11/native_gateway.log'
FAILURE_RECORD = PREFIX + 'a116_import_failures_v11/failure_record.json'
ADDED = frozenset((DESCRIPTOR, ARCHIVE, MIGRATION, FREEZE, FAILURE_LOG, FAILURE_RECORD))
INPUT_BLOBS = {
    'test_a116_unpack_refinement.py': '373b1d27b9918aa0d49c75ff980d677cf2025766',
    'native_gateway.log': 'fd29178db8e882aa63f32c8bf70ff154a296adcd',
    'failure_record.json': '5bcc69129b32d3e61a33a7e95161d1cb0c0f506e',
}

PATCH_SPEC = json.loads(r'''{"helper":[["The v15 inventory adds a source-only D30 registration successor.","The v16 inventory repairs historical A116 import comparison without changing its provenance.\nThe immutable v15 inventory retains source-only D30 registration and its failed native admission."],["MIGRATION = DIRECTORY / 'runtime_migration_v10.json'","MIGRATION = DIRECTORY / 'runtime_migration_v11.json'"],["MIGRATION_SHA256 = 'a52d12cae56da46b7ca8b57e9d0f82f0545e83b0dced345911d497577b32a6ac'","MIGRATION_SHA256 = '@MIGRATION_SHA256@'"],["value['schema'] == 'nabt.computed-bridge-source-migration.v10'","value['schema'] == 'nabt.computed-bridge-source-migration.v11'"],["    require(value.get('d30_registration') == d30_lineage(), 'D30 identity lineage differs')\n","    require(value.get('d30_registration') == d30_lineage(), 'D30 identity lineage differs')\n    require(value.get('a116_import_repair') == a116_import_lineage(), 'A116 import repair lineage differs')\n"],["def require(condition, message):","\nREPAIR_DESCRIPTOR = 'evidence/computed_bridge_v1/a116_import_v11.json'\nREPAIR_DESCRIPTOR_SHA256 = '@REPAIR_DESCRIPTOR_SHA256@'\nREPAIR_ARCHIVE = 'evidence/computed_bridge_v1/a116_import_before_v11.tar.gz'\nREPAIR_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v15.json'\nREPAIR_PREVIOUS_FREEZE_SHA256 = 'cce169aa5665fb65bacd1280de0f2761f94490755efc5342a7e88fbc5307ef43'\nREPAIR_PREVIOUS_MIGRATION = 'evidence/computed_bridge_v1/runtime_migration_v10.json'\nREPAIR_PREVIOUS_MIGRATION_SHA256 = 'a52d12cae56da46b7ca8b57e9d0f82f0545e83b0dced345911d497577b32a6ac'\nREPAIR_BASE_HEAD = '3c269706fd8e51a63a2e2cfdd549b654db337b00'\nREPAIR_BASE_TREE = '2691caf44afe50bbb01d044dd34703fcdb2dcdc9'\nREPAIR_SOURCE_PATHS = frozenset((\n    'tools/computed_bridge_successor.py', 'tools/interpretive_links_regression.py',\n    'tests/test_computed_bridge_successor.py', 'tests/test_a116_unpack_refinement.py',\n))\nREPAIR_SELF_PATHS = frozenset(('tools/computed_bridge_successor.py',))\nREPAIR_FAILURE_PATHS = frozenset((\n    'evidence/computed_bridge_v1/a116_import_failures_v11/native_gateway.log',\n    'evidence/computed_bridge_v1/a116_import_failures_v11/failure_record.json',\n))\n\ndef require(condition, message):"],["        D30_DESCRIPTOR, D30_ARCHIVE, D30_PREVIOUS_FREEZE, D30_PREVIOUS_MIGRATION,","        REPAIR_DESCRIPTOR, REPAIR_ARCHIVE, REPAIR_PREVIOUS_FREEZE, REPAIR_PREVIOUS_MIGRATION,\n        *REPAIR_SOURCE_PATHS, *REPAIR_FAILURE_PATHS,\n        'evidence/computed_bridge_v1/runtime_migration_v11.json',\n        D30_DESCRIPTOR, D30_ARCHIVE, D30_PREVIOUS_FREEZE, D30_PREVIOUS_MIGRATION,"],["    retained_v14_bytes()\n    validate_d30_current()","    retained_v15_bytes()\n    validate_repair_current()\n    retained_v14_bytes()\n    validate_d30_current()"],["    if name not in D30_SOURCE_PATHS or name in PATHS:\n        return raw\n","    if name in PATHS:\n        return raw\n"],["    # The helper has no older runtime inverse. Its current bytes are bound by v15,","    # The helper has no older runtime inverse. Its current bytes are bound by v16,"],["    require(name not in D30_SELF_PATHS, 'D30 self-source requires current dependency freeze')\n    value = d30_manifest(root)","    require(name not in D30_SELF_PATHS, 'D30 self-source requires current dependency freeze')\n    raw = repair_predecessor_bytes(name, raw, root)\n    if name not in D30_SOURCE_PATHS:\n        return raw\n    value = d30_manifest(root)"],["    return local(Path(root).resolve(), name).read_bytes()\n\n\ndef retained_v14_bytes","    return historical_v15_source(root, name)\n\n\ndef retained_v14_bytes"],["        raw = before[name] if name in before else local(root, name).read_bytes()\n        require(record(raw) == wanted, 'Retained v14 source differs: ' + name)","        raw = before[name] if name in before else historical_v15_source(root, name)\n        require(record(raw) == wanted, 'Retained v14 source differs: ' + name)"],["    root = Path(root).resolve(); value = d30_manifest(root)\n    d30_source_bytes(root)\n    for section in ('current_files', 'added_files'):\n        for name, expected in value[section].items():\n            require(record(local(root, name).read_bytes()) == expected,","    root = Path(root).resolve(); value = d30_manifest(root)\n    validate_repair_current(root)\n    d30_source_bytes(root)\n    for section in ('current_files', 'added_files'):\n        for name, expected in value[section].items():\n            require(record(historical_v15_source(root, name)) == expected,"]],"helper_extension":"\n\ndef a116_import_lineage():\n    return {'authority': 'SOURCE_IDENTITY_ONLY', 'release_approval': False,\n            'reason': 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES',\n            'previous_status': 'CI_FAILED_IMPORT_IDENTITY_ASSERTION',\n            'base_head': REPAIR_BASE_HEAD, 'base_tree': REPAIR_BASE_TREE,\n            'previous_freeze_sha256': REPAIR_PREVIOUS_FREEZE_SHA256,\n            'previous_migration_sha256': REPAIR_PREVIOUS_MIGRATION_SHA256,\n            'descriptor_sha256': REPAIR_DESCRIPTOR_SHA256}\n\n\ndef repair_manifest(root=ROOT):\n    root = Path(root).resolve()\n    raw = local(root, REPAIR_DESCRIPTOR).read_bytes()\n    require(sha256(raw).hexdigest() == REPAIR_DESCRIPTOR_SHA256,\n            'Unapproved A116 import repair descriptor')\n    value = json.loads(raw)\n    require(set(value) == {\n        'schema', 'authority', 'release_approval', 'semantic_license', 'whole_runtime_refinement',\n        'reason', 'previous_status', 'base_head', 'base_tree', 'previous_dependencies',\n        'previous_migration', 'source_archive', 'current_files',\n        'self_pinned_by_current_freeze', 'failure_records'},\n        'A116 import repair descriptor fields differ')\n    require(value['schema'] == 'nabt.a116-import-identity-migration.v11'\n            and value['authority'] == 'SOURCE_IDENTITY_ONLY'\n            and value['release_approval'] is False and value['semantic_license'] is False\n            and value['whole_runtime_refinement'] is False\n            and value['reason'] == 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES'\n            and value['previous_status'] == 'CI_FAILED_IMPORT_IDENTITY_ASSERTION'\n            and value['base_head'] == REPAIR_BASE_HEAD and value['base_tree'] == REPAIR_BASE_TREE,\n            'A116 import repair authority or lineage differs')\n    require(set(value['source_archive']) == {'path', 'bytes', 'sha256', 'files'}\n            and value['source_archive']['path'] == REPAIR_ARCHIVE\n            and set(value['source_archive']['files']) == REPAIR_SOURCE_PATHS\n            and set(value['current_files']) == REPAIR_SOURCE_PATHS - REPAIR_SELF_PATHS\n            and value['self_pinned_by_current_freeze'] == sorted(REPAIR_SELF_PATHS)\n            and set(value['failure_records']) == REPAIR_FAILURE_PATHS,\n            'A116 import repair closed inventory differs')\n    for name, digest, field in (\n        (REPAIR_PREVIOUS_FREEZE, REPAIR_PREVIOUS_FREEZE_SHA256, 'previous_dependencies'),\n        (REPAIR_PREVIOUS_MIGRATION, REPAIR_PREVIOUS_MIGRATION_SHA256, 'previous_migration'),\n    ):\n        row = value[field]\n        require(set(row) == {'path', 'bytes', 'sha256'} and row['path'] == name\n                and row['sha256'] == digest\n                and record(local(root, name).read_bytes()) == {k: row[k] for k in ('bytes', 'sha256')},\n                'A116 import repair historical identity changed')\n    return value\n\n\ndef repair_source_bytes(root=ROOT):\n    root = Path(root).resolve()\n    row = repair_manifest(root)['source_archive']\n    raw = local(root, REPAIR_ARCHIVE).read_bytes()\n    require(record(raw) == {k: row[k] for k in ('bytes', 'sha256')},\n            'A116 import repair before archive changed')\n    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:\n        members = saved.getmembers()\n        require(len(members) == len(REPAIR_SOURCE_PATHS)\n                and {m.name for m in members} == REPAIR_SOURCE_PATHS\n                and all(m.isfile() for m in members),\n                'A116 import repair before inventory differs')\n        rows = {m.name: saved.extractfile(m).read() for m in members}\n    for name, content in rows.items():\n        require(record(content) == row['files'][name],\n                'A116 import repair archived source changed: ' + name)\n    return rows\n\n\ndef repair_predecessor_bytes(name, raw, root=ROOT):\n    require(type(raw) is bytes, 'A116 import repair input must be bytes')\n    if name not in REPAIR_SOURCE_PATHS:\n        return raw\n    require(name not in REPAIR_SELF_PATHS, 'A116 repair self-source requires current dependency freeze')\n    value = repair_manifest(root)\n    require(record(raw) == value['current_files'][name],\n            'Unapproved A116 import repair source or rollback: ' + name)\n    return repair_source_bytes(root)[name]\n\n\ndef historical_v15_source(root, name):\n    \"\"\"Explicit historical view; not current-source admission.\"\"\"\n    if name in REPAIR_SOURCE_PATHS:\n        return repair_source_bytes(root)[name]\n    return local(Path(root).resolve(), name).read_bytes()\n\n\ndef retained_v15_bytes(root=ROOT):\n    \"\"\"Restore 909 prior inputs; the failed native-gateway remains failed.\"\"\"\n    root = Path(root).resolve()\n    repair_manifest(root)\n    frozen = json.loads(local(root, REPAIR_PREVIOUS_FREEZE).read_bytes())\n    expected = {r['path']: {'bytes': r['bytes'], 'sha256': r['sha256']} for r in frozen['files']}\n    require(len(expected) == len(frozen['files']) == 909, 'Retained v15 inventory differs')\n    before = repair_source_bytes(root)\n    rows = {}\n    for name, wanted in expected.items():\n        raw = before[name] if name in before else local(root, name).read_bytes()\n        require(record(raw) == wanted, 'Retained v15 source differs: ' + name)\n        rows[name] = raw\n    return rows\n\n\ndef repair_failure_bytes(root=ROOT):\n    root = Path(root).resolve()\n    value = repair_manifest(root)\n    rows = {}\n    for name, wanted in value['failure_records'].items():\n        raw = local(root, name).read_bytes()\n        require(record(raw) == wanted, 'Retained A116 failure changed: ' + name)\n        rows[name] = raw\n    prefix = 'evidence/computed_bridge_v1/a116_import_failures_v11/'\n    failure = json.loads(rows[prefix + 'failure_record.json'])\n    require(failure['schema'] == 'nabt.a116-import-identity-ci-failure.v1'\n            and failure['head'] == REPAIR_BASE_HEAD and failure['tree'] == REPAIR_BASE_TREE\n            and failure['workflow_run'] == 53209880978 and failure['job_id'] == 164776387796\n            and failure['status'] == 'FAILED' and failure['platform_conclusion'] == 'failure'\n            and failure['make_exit_code'] == 2\n            and failure['release_approval'] is False\n            and failure['semantic_authority_promoted'] is False\n            and failure['whole_runtime_refinement'] is False\n            and (failure['test_invocations'], failure['passed'], failure['skipped'], failure['failures'])\n                == (669, 663, 5, 1)\n            and failure['raw_log_git_blob'] == 'fd29178db8e882aa63f32c8bf70ff154a296adcd',\n            'Historical A116 CI failure cannot become qualification')\n    log = rows[prefix + 'native_gateway.log'].decode('utf-8')\n    require('FAILED (failures=1)' in log and failure['current_proof_sha256'] in log\n            and failure['historical_proof_sha256'] in log,\n            'Retained A116 failure log lacks its original assertion')\n    return rows\n\n\ndef validate_repair_current(root=ROOT):\n    root = Path(root).resolve()\n    value = repair_manifest(root)\n    repair_source_bytes(root)\n    repair_failure_bytes(root)\n    for name, expected in value['current_files'].items():\n        require(record(local(root, name).read_bytes()) == expected,\n                'Unapproved A116 import repair source or rollback: ' + name)\n    return value\n","oracle":[["DEPENDENCIES = ROOT / \"evidence/computed_bridge_v1/oracle_dependency_freeze_v15.json\"","DEPENDENCIES = ROOT / \"evidence/computed_bridge_v1/oracle_dependency_freeze_v16.json\""],["FREEZE_VERSION = \"nabt.interpretive-links-oracle-dependencies.v15\"","FREEZE_VERSION = \"nabt.interpretive-links-oracle-dependencies.v16\""],["            \"d30_registration\": computed_successor.d30_lineage(),","            \"d30_registration\": computed_successor.d30_lineage(),\n            \"a116_import_repair\": computed_successor.a116_import_lineage(),"],["            and value[\"d30_registration\"] == computed_successor.d30_lineage()","            and value[\"d30_registration\"] == computed_successor.d30_lineage()\n            and value[\"a116_import_repair\"] == computed_successor.a116_import_lineage()"]],"tests":[["test_v15_retains_historical_rows_and_dynamic_current_sources","test_v16_retains_historical_rows_and_dynamic_current_sources"],["self.assertEqual(value['schema'],'nabt.interpretive-links-oracle-dependencies.v15')","self.assertEqual(value['schema'],'nabt.interpretive-links-oracle-dependencies.v16')"],["test_v15_omission_lineage_and_unlisted_byte_forgery_are_rejected","test_v16_omission_lineage_and_unlisted_byte_forgery_are_rejected"],["            for name in migration.PATHS | migration.ASSETS | d30_paths | {migration.PREVIOUS_DEPENDENCIES,migration.RUNTIME}:","            repair_paths={migration.REPAIR_DESCRIPTOR,migration.REPAIR_ARCHIVE,\n                          migration.REPAIR_PREVIOUS_FREEZE,migration.REPAIR_PREVIOUS_MIGRATION,\n                          *migration.REPAIR_SOURCE_PATHS,*migration.REPAIR_FAILURE_PATHS}\n            for name in migration.PATHS | migration.ASSETS | d30_paths | repair_paths | {migration.PREVIOUS_DEPENDENCIES,migration.RUNTIME}:"],["if __name__=='__main__':unittest.main()","\n    def test_v15_all_909_sources_and_failed_admission_are_retained(self):\n        restored=migration.retained_v15_bytes()\n        frozen=json.loads((migration.ROOT/migration.REPAIR_PREVIOUS_FREEZE).read_bytes())\n        self.assertEqual(len(restored),909)\n        self.assertEqual(set(restored),{row['path'] for row in frozen['files']})\n        for row in frozen['files']:\n            self.assertEqual({'path':row['path'],**migration.record(restored[row['path']])},row)\n        failures=migration.repair_failure_bytes()\n        record=json.loads(failures['evidence/computed_bridge_v1/a116_import_failures_v11/failure_record.json'])\n        self.assertEqual(record['status'],'FAILED')\n        self.assertEqual((record['passed'],record['skipped'],record['failures']),(663,5,1))\n        self.assertIs(record['release_approval'],False)\n        self.assertIs(record['whole_runtime_refinement'],False)\n\n    def test_a116_test_before_image_survives_all_previous_views(self):\n        name='tests/test_a116_unpack_refinement.py'\n        original=migration.repair_source_bytes()[name]\n        self.assertNotEqual(original,(migration.ROOT/name).read_bytes())\n        for loader,count in ((migration.checked_v10_bytes,815),\n                             (migration.retained_v11_bytes,821),\n                             (migration.retained_v12_bytes,827),\n                             (migration.retained_v13_bytes,840),\n                             (migration.retained_v14_bytes,881),\n                             (migration.retained_v15_bytes,909)):\n            with self.subTest(loader=loader.__name__):\n                restored=loader()\n                self.assertEqual(len(restored),count)\n                self.assertEqual(restored[name],original)\n\n    def test_repair_exact_inverse_rejects_rollbacks_and_unlisted_bytes(self):\n        previous=migration.repair_source_bytes()\n        for name in migration.REPAIR_SOURCE_PATHS-migration.REPAIR_SELF_PATHS:\n            current=(migration.ROOT/name).read_bytes()\n            self.assertEqual(migration.repair_predecessor_bytes(name,current),previous[name])\n            for bad in (previous[name],current+b' ',current[:-1]):\n                with self.subTest(path=name),self.assertRaisesRegex(ValueError,'rollback'):\n                    migration.repair_predecessor_bytes(name,bad)\n        self.assertEqual(migration.repair_predecessor_bytes('unowned.py',b'unchanged'),b'unchanged')\n        self.assertEqual(migration.d30_predecessor_bytes('unowned.py',b'unchanged'),b'unchanged')\n        with patch.object(migration,'repair_predecessor_bytes',side_effect=AssertionError('double inverse')):\n            for name in migration.PATHS:\n                self.assertEqual(migration.predecessor_bytes(name,(migration.ROOT/name).read_bytes()),\n                                 migration.historical_bytes()[name])\n        name='tests/test_computed_bridge_successor.py'\n        self.assertEqual(migration.d30_predecessor_bytes(name,(migration.ROOT/name).read_bytes()),\n                         migration.d30_source_bytes()[name])\n        name='tests/test_a116_unpack_refinement.py'\n        self.assertEqual(migration.d30_predecessor_bytes(name,(migration.ROOT/name).read_bytes()),\n                         previous[name])\n\n    def test_repair_oldest_archive_keeps_priority(self):\n        name='tools/interpretive_links_regression.py'\n        oldest=migration.d30_source_bytes()[name]\n        with patch.object(migration,'historical_v15_source',side_effect=AssertionError('older owner already selected')):\n            self.assertEqual(migration.historical_v14_source(migration.ROOT,name),oldest)\n\n    def test_repair_descriptor_archive_failures_and_pins_reject_tampering(self):\n        value=migration.validate_repair_current()\n        paths={migration.REPAIR_DESCRIPTOR,migration.REPAIR_ARCHIVE,\n               migration.REPAIR_PREVIOUS_FREEZE,migration.REPAIR_PREVIOUS_MIGRATION,\n               *migration.REPAIR_FAILURE_PATHS,*migration.REPAIR_SOURCE_PATHS}\n        with tempfile.TemporaryDirectory() as folder:\n            root=Path(folder)\n            for name in paths:\n                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)\n                shutil.copyfile(migration.ROOT/name,target)\n            migration.validate_repair_current(root)\n            for name in paths-migration.REPAIR_SELF_PATHS:\n                target=root/name;raw=target.read_bytes()\n                target.write_bytes(raw+b' ')\n                with self.subTest(path=name),self.assertRaises(ValueError):\n                    migration.validate_repair_current(root)\n                target.write_bytes(raw)\n            self.assertEqual(migration.repair_manifest(root),value)\n\n    def test_repair_lineage_and_self_source_cannot_promote_authority(self):\n        descriptor=migration.validate_repair_current()\n        self.assertEqual(descriptor['authority'],'SOURCE_IDENTITY_ONLY')\n        for field in ('release_approval','semantic_license','whole_runtime_refinement'):\n            self.assertIs(descriptor[field],False)\n        self.assertEqual(set(descriptor['current_files']),\n                         migration.REPAIR_SOURCE_PATHS-migration.REPAIR_SELF_PATHS)\n        self.assertEqual(descriptor['self_pinned_by_current_freeze'],sorted(migration.REPAIR_SELF_PATHS))\n        current=json.loads(oracle.DEPENDENCIES.read_bytes())\n        self.assertEqual(current['a116_import_repair'],migration.a116_import_lineage())\n        checked={row['path']:row for row in oracle.check_dependencies()['files']}\n        for name in migration.REPAIR_SELF_PATHS:\n            self.assertEqual(checked[name],{'path':name,**migration.record((migration.ROOT/name).read_bytes())})\n            with self.assertRaisesRegex(ValueError,'self-source'):\n                migration.repair_predecessor_bytes(name,(migration.ROOT/name).read_bytes())\n        for changed in (None,{**migration.a116_import_lineage(),'release_approval':True}):\n            forged=deepcopy(current)\n            if changed is None:del forged['a116_import_repair']\n            else:forged['a116_import_repair']=changed\n            with tempfile.TemporaryDirectory() as folder:\n                target=Path(folder)/'forged.json';target.write_text(json.dumps(forged))\n                with patch.object(oracle,'DEPENDENCIES',target),self.assertRaises((ValueError,KeyError)):\n                    oracle.check_dependencies()\n\nif __name__=='__main__':unittest.main()"],["test_v15_inventory_keeps_cli_regression_and_retained_failure_records","test_v16_inventory_keeps_cli_regression_and_retained_failure_records"],["            for name in paths-migration.REPAIR_SELF_PATHS:\n                target=root/name;raw=target.read_bytes()\n                target.write_bytes(raw+b' ')\n                with self.subTest(path=name),self.assertRaises(ValueError):\n                    migration.validate_repair_current(root)\n                target.write_bytes(raw)\n            self.assertEqual(migration.repair_manifest(root),value)","            for name in sorted(paths-migration.REPAIR_SELF_PATHS):\n                target=root/name;raw=target.read_bytes()\n                target.write_bytes(raw+b' ')\n                with self.subTest(path=name,mutation='bytes'),self.assertRaises(ValueError):\n                    migration.validate_repair_current(root)\n                target.write_bytes(raw)\n                target.unlink()\n                with self.subTest(path=name,mutation='missing'),self.assertRaisesRegex(ValueError,'Missing or symlink'):\n                    migration.validate_repair_current(root)\n                target.write_bytes(raw)\n                elsewhere=root/'same-bytes-outside-selected-path'\n                elsewhere.write_bytes(raw)\n                target.unlink();target.symlink_to(elsewhere)\n                with self.subTest(path=name,mutation='same-bytes-symlink'),self.assertRaisesRegex(ValueError,'Missing or symlink'):\n                    migration.validate_repair_current(root)\n                target.unlink();target.write_bytes(raw);elsewhere.unlink()\n            migration.validate_repair_current(root)\n            self.assertEqual(migration.repair_manifest(root),value)"]]}''')


def require(ok, message):
    if not ok:
        raise ValueError(message)

def record(raw):
    return {'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}

def git_blob(raw):
    return sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()

def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')

def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args],
                                   stderr=subprocess.PIPE, timeout=120)

def read_regular(root, name):
    path = root / name
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'Missing or symlink source: ' + name)
    return path.read_bytes()

def full_source_identity(root):
    require(git(root, 'rev-parse', 'HEAD').decode().strip() == HEAD, 'Wrong product HEAD')
    require(git(root, 'rev-parse', 'HEAD^{tree}').decode().strip() == TREE, 'Wrong product tree')
    require(not git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all'),
            'Product checkout is not clean')
    tree_raw = git(root, 'ls-tree', '-rz', '--full-tree', 'HEAD')
    rows = {}
    for entry in tree_raw.split(b'\0'):
        if not entry:
            continue
        metadata, name_raw = entry.split(b'\t', 1)
        mode, kind, oid = metadata.decode('ascii').split()
        name = os.fsdecode(name_raw)
        require(kind == 'blob' and mode in ('100644', '100755', '120000'),
                'Unsupported Git entry: ' + name)
        path = root / name
        before = path.lstat()
        if mode == '120000':
            require(stat.S_ISLNK(before.st_mode), 'Expected symlink: ' + name)
            raw = os.readlink(os.fsencode(path))
        else:
            require(stat.S_ISREG(before.st_mode) and not path.is_symlink(), 'Expected file: ' + name)
            require(bool(before.st_mode & 0o111) == (mode == '100755'), 'Git mode mismatch: ' + name)
            raw = path.read_bytes()
        after = path.lstat()
        require((before.st_size, before.st_mode, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mode, after.st_mtime_ns, after.st_ctime_ns),
                'Source changed during read: ' + name)
        require(git_blob(raw) == oid, 'Working bytes do not match exact HEAD blob: ' + name)
        rows[name] = {**record(raw), 'git_blob': oid, 'git_mode': mode,
                      'filesystem_mode': oct(stat.S_IMODE(before.st_mode))}
    require(git(root, 'ls-tree', '-rz', '--full-tree', 'HEAD') == tree_raw, 'Tree changed during read')
    require(not git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all'),
            'Source changed during preflight')
    return rows

def changed_paths(root):
    tracked = git(root, 'diff', '--name-only', '-z', 'HEAD').split(b'\0')
    added = git(root, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0')
    return {os.fsdecode(name) for name in tracked + added if name}

def apply_exact(original, replacements):
    text = original.decode('utf-8')
    for old, new in replacements:
        require(text.count(old) == 1, 'Nonunique patch anchor: ' + old[:100])
        text = text.replace(old, new, 1)
    return text.encode('utf-8')

def before_archive(before):
    uncompressed = io.BytesIO()
    with tarfile.open(fileobj=uncompressed, mode='w', format=tarfile.USTAR_FORMAT) as saved:
        for name in sorted(before):
            raw = before[name]
            member = tarfile.TarInfo(name)
            member.size, member.mode, member.mtime = len(raw), 0o644, 0
            member.uid = member.gid = 0
            member.uname = member.gname = ''
            saved.addfile(member, io.BytesIO(raw))
    return gzip.compress(uncompressed.getvalue(), compresslevel=9, mtime=0)

def create_only(root, name, raw):
    path = root / name
    require(not path.exists() and not path.is_symlink(), 'Refuse overwrite: ' + name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(raw)

def write_output(out, name, value):
    with (out / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    inputs = args.inputs.resolve(strict=True)
    out = args.output.resolve()
    require(root != inputs and root not in inputs.parents, 'Inputs must be outside product')
    require(root != out and root not in out.parents and out not in root.parents,
            'Output must be disjoint from product')
    require(not out.exists(), 'Fresh output directory required')
    require(sys.flags.optimize == 0, 'Preparation requires optimization disabled')
    state = {'schema': 'nabt.a116-import-preparation.v1', 'status': 'PREPARATION_INCOMPLETE',
             'base_head': HEAD, 'base_tree': TREE, 'root': str(root),
             'harness_github_sha': os.environ.get('GITHUB_SHA'),
             'product_github_sha_for_freeze_child': HEAD,
             'check_run_head_relabelled': False,
             'release_approval': False, 'tests_executed': False, 'native_executed': False,
             'product_writes_started': False}
    try:
        # No product or result writes precede complete exact-source and input verification.
        before_inventory = full_source_identity(root)
        before = {name: read_regular(root, name) for name in MODIFIED}
        old_freeze = read_regular(root, OLD_FREEZE)
        old_migration = read_regular(root, OLD_MIGRATION)
        require(sha256(old_freeze).hexdigest() == OLD_FREEZE_SHA, 'v15 freeze identity differs')
        require(sha256(old_migration).hexdigest() == OLD_MIGRATION_SHA, 'v10 migration identity differs')
        frozen = json.loads(old_freeze)
        old_rows = {r['path']: {'bytes': r['bytes'], 'sha256': r['sha256']} for r in frozen['files']}
        require(len(old_rows) == len(frozen['files']) == 909, 'v15 must contain exactly 909 unique rows')
        for name, expected in old_rows.items():
            require(record(read_regular(root, name)) == expected, 'v15 live byte identity differs: ' + name)
        for name in ADDED:
            require(not (root/name).exists() and not (root/name).is_symlink(),
                    'Successor output already exists: ' + name)
        incoming = {}
        for name, wanted in INPUT_BLOBS.items():
            raw = read_regular(inputs, name)
            require(git_blob(raw) == wanted, 'Input Git blob mismatch: ' + name)
            incoming[name] = raw
        failure = json.loads(incoming['failure_record.json'])
        require(failure['head'] == HEAD and failure['tree'] == TREE
                and failure['status'] == 'FAILED' and failure['platform_conclusion'] == 'failure'
                and failure['job_id'] == 164776387796 and failure['workflow_run'] == 53209880978
                and failure['make_exit_code'] == 2
                and failure['raw_log_git_blob'] == INPUT_BLOBS['native_gateway.log']
                and failure['release_approval'] is False
                and failure['semantic_authority_promoted'] is False,
                'Original failed-CI identity or authority differs')
        log = incoming['native_gateway.log'].decode('utf-8')
        require('FAILED (failures=1)' in log and failure['current_proof_sha256'] in log
                and failure['historical_proof_sha256'] in log, 'Raw assertion evidence missing')
        out.mkdir(parents=True)
        write_output(out, 'source_before.json',
                     {'head': HEAD, 'tree': TREE, 'files': before_inventory,
                      'file_count': len(before_inventory), 'v15_rows_checked': 909})
        write_output(out, 'inputs.json', {
            name: {**record(raw), 'git_blob': git_blob(raw)} for name, raw in incoming.items()})
        originals = out/'before'; originals.mkdir()
        for name, raw in before.items():
            path=originals/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)

        # Final non-self sources precede descriptor hashing.
        candidate = {
            ORACLE: apply_exact(before[ORACLE], PATCH_SPEC['oracle']),
            SUCCESSOR_TEST: apply_exact(before[SUCCESSOR_TEST], PATCH_SPEC['tests']),
            UNPACK_TEST: incoming['test_a116_unpack_refinement.py'],
        }
        archive = before_archive(before)
        failed_rows = {FAILURE_LOG: record(incoming['native_gateway.log']),
                       FAILURE_RECORD: record(incoming['failure_record.json'])}
        descriptor = {
            'schema': 'nabt.a116-import-identity-migration.v11',
            'authority': 'SOURCE_IDENTITY_ONLY', 'release_approval': False,
            'semantic_license': False, 'whole_runtime_refinement': False,
            'reason': 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES',
            'previous_status': 'CI_FAILED_IMPORT_IDENTITY_ASSERTION',
            'base_head': HEAD, 'base_tree': TREE,
            'previous_dependencies': {'path': OLD_FREEZE, **record(old_freeze)},
            'previous_migration': {'path': OLD_MIGRATION, **record(old_migration)},
            'source_archive': {'path': ARCHIVE, **record(archive),
                               'files': {name: record(before[name]) for name in sorted(before)}},
            'current_files': {name: record(candidate[name]) for name in sorted(candidate)},
            'self_pinned_by_current_freeze': [HELPER], 'failure_records': failed_rows,
        }
        descriptor_raw = json_bytes(descriptor)
        descriptor_sha = sha256(descriptor_raw).hexdigest()
        lineage = {
            'authority': 'SOURCE_IDENTITY_ONLY', 'release_approval': False,
            'reason': 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES',
            'previous_status': 'CI_FAILED_IMPORT_IDENTITY_ASSERTION',
            'base_head': HEAD, 'base_tree': TREE,
            'previous_freeze_sha256': OLD_FREEZE_SHA,
            'previous_migration_sha256': OLD_MIGRATION_SHA,
            'descriptor_sha256': descriptor_sha,
        }
        migration = json.loads(old_migration)
        require(migration['schema'] == 'nabt.computed-bridge-source-migration.v10',
                'Wrong predecessor migration schema')
        migration['schema'] = 'nabt.computed-bridge-source-migration.v11'
        oracle_rows = [row for row in migration['files'] if row['path'] == ORACLE]
        require(len(oracle_rows) == 1 and oracle_rows[0]['after'] == record(before[ORACLE]),
                'Predecessor direct-oracle identity differs')
        oracle_rows[0]['after'] = record(candidate[ORACLE])
        migration['a116_import_repair'] = lineage
        migration_raw = json_bytes(migration)
        helper = apply_exact(before[HELPER], PATCH_SPEC['helper']).decode('utf-8')
        helper += PATCH_SPEC['helper_extension']
        require(helper.count('@MIGRATION_SHA256@') == 1
                and helper.count('@REPAIR_DESCRIPTOR_SHA256@') == 1,
                'Materialization marker count differs')
        helper = helper.replace('@MIGRATION_SHA256@', sha256(migration_raw).hexdigest())
        helper = helper.replace('@REPAIR_DESCRIPTOR_SHA256@', descriptor_sha)
        candidate[HELPER] = helper.encode('utf-8')
        for name, raw in candidate.items():
            ast.parse(raw.decode('utf-8'), filename=name)
            require(raw != before[name], 'Candidate did not change its closed owned path: ' + name)
        write_output(out, 'planned_candidates.json',
                     {'modified': {p: {'before': record(before[p]), 'after': record(candidate[p])}
                                   for p in sorted(candidate)},
                      'descriptor': record(descriptor_raw), 'archive': record(archive),
                      'migration': record(migration_raw), 'syntax_checked_only': True})

        new_bytes = {ARCHIVE: archive, DESCRIPTOR: descriptor_raw, MIGRATION: migration_raw,
                     FAILURE_LOG: incoming['native_gateway.log'],
                     FAILURE_RECORD: incoming['failure_record.json']}
        require(not git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all'),
                'Product changed after preflight')
        for name in MODIFIED:
            require(read_regular(root,name) == before[name], 'Owned source changed before write: ' + name)
        state['product_writes_started'] = True
        for name, raw in new_bytes.items():
            create_only(root, name, raw)
        for name in sorted(candidate):
            (root/name).write_bytes(candidate[name])
        require(changed_paths(root) == MODIFIED | (ADDED-{FREEZE}),
                'Unexpected product diff before metadata freeze')
        # A fresh process avoids already-imported predecessor helper modules.
        env=os.environ.copy();env['GITHUB_SHA']=HEAD
        command=[sys.executable,'-B','tools/interpretive_links_regression.py','--freeze-dependencies']
        state['freeze_command']=command
        with (out/'freeze.stdout.log').open('xb') as stdout, (out/'freeze.stderr.log').open('xb') as stderr:
            done=subprocess.run(command,cwd=root,env=env,stdout=stdout,stderr=stderr,timeout=900)
        state['freeze_exit_code']=done.returncode
        require(done.returncode == 0, 'Actual freeze_dependencies failed; retained candidate is not qualified')
        require(changed_paths(root) == MODIFIED | ADDED, 'Unexpected final candidate diff')
        generated=json.loads(read_regular(root,FREEZE))
        require(generated['schema'] == 'nabt.interpretive-links-oracle-dependencies.v16'
                and generated['a116_import_repair'] == lineage, 'Generated freeze lineage differs')
        for name, wanted in old_rows.items():
            restored=before[name] if name in before else read_regular(root,name)
            require(record(restored) == wanted, 'Independent v15 reconstruction differs: ' + name)
        current_rows=generated['files']
        require(len({r['path'] for r in current_rows}) == len(current_rows), 'Duplicate current freeze rows')
        for row in current_rows:
            require(record(read_regular(root,row['path'])) ==
                    {'bytes':row['bytes'],'sha256':row['sha256']}, 'Generated current row differs')
        require(read_regular(root,OLD_FREEZE) == old_freeze
                and read_regular(root,OLD_MIGRATION) == old_migration, 'Historical records changed')
        state.update(status='METADATA_PREPARED_NOT_QUALIFIED', v15_rows_restored=909,
                     current_freeze_rows=len(current_rows), current_freeze=record(read_regular(root,FREEZE)),
                     candidate_paths=sorted(MODIFIED|ADDED),
                     candidate_files={p:record(read_regular(root,p)) for p in sorted(MODIFIED|ADDED)})
        write_output(out,'result.json',state)
        print(json.dumps(state,ensure_ascii=False))
        return 0
    except BaseException as exc:
        state.update(status='PREPARATION_FAILED', error=type(exc).__name__+': '+str(exc))
        print(json.dumps(state,ensure_ascii=False),file=sys.stderr)
        traceback.print_exc()
        try:
            out.mkdir(parents=True,exist_ok=True)
            if not (out/'result.json').exists():
                write_output(out,'result.json',state)
        except BaseException as saved_error:
            print('Cannot persist preparation failure: '+repr(saved_error),file=sys.stderr)
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
