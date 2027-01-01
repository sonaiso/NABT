"""Exact identity migration to the computed bridge; no release or truth grant.

The closed before/after inventory maps current bytes back to PR176's 03fb
tree once. Older successor owners then apply their own unchanged inverses.
The v16 inventory repairs historical A116 import comparison without changing its provenance.
The immutable v15 inventory retains source-only D30 registration and its failed native admission.
The immutable v14 inventory retains the bounded cognitive.lesson budget repair.
The exact v13 identities, successful CI and failed local make remain separate observations.
The exact v12 inputs, CLI import failure and interrupted make remain retained;
restoring their source identities does not promote them to successful qualification.
"""
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import tarfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'evidence/computed_bridge_v1'
MIGRATION = DIRECTORY / 'runtime_migration_v11.json'
MIGRATION_SHA256 = '8851c43bf6efd964108be3ce495735f2b6543d3f98af99359b93d94f0ad3dae5'  # Materialized only after the closed final source inventory is stable.
ARCHIVE_SHA256 = '06d54d5ea05e2a646f52eca72c931b7db4145122aedcbe2e51c4f42c2f4a381d'
FAILED_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v9.json'
FAILED_FREEZE_SHA256 = 'a80bcff9700802f9521e15b19dfc03b33fcfa2d1cd3665a8dff40aa50ea4aac0'
FAILED_DESCRIPTOR = 'evidence/computed_bridge_v1/failed_candidate_v9.json'
FAILED_DESCRIPTOR_SHA256 = '0aa4042a6c4299b1ec65a58ae5310afa44f005a29450612c4789f8010190eb48'
FAILED_ARCHIVE = 'evidence/computed_bridge_v1/failed_candidate_v9_before.tar.gz'
FAILED_ARCHIVE_SHA256 = '60c0c8c830a0ba43b4bba4070f19aad6e07446ecc2b3d8dc086ca37c62f34b1e'
STORAGE_DESCRIPTOR = 'evidence/computed_bridge_v1/storage_repack_v6.json'
STORAGE_DESCRIPTOR_SHA256 = 'a7bc0d9084ad93f0f117da04ed695840e0f6b157e18c5e08270ae9db1850b147'
CHECKED_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v10.json'
CHECKED_FREEZE_SHA256 = 'c32664f1d9a42d947dbd8b4b3c8d302dba7d748ce67a09a4b1b1d16c4494f613'
STORAGE_PARTS = tuple(FAILED_ARCHIVE + '.part%02d' % index for index in (1, 2))
STORAGE_SOURCE_PATHS = frozenset((
    'tools/computed_bridge_successor.py', 'tools/interpretive_links_regression.py',
    'tests/test_computed_bridge_successor.py', 'docs/COMPUTED_KNOWLEDGE_INTEGRATION_AR.md'))
LAYER_DESCRIPTOR = 'evidence/computed_bridge_v1/layer_indices_v7.json'
LAYER_DESCRIPTOR_SHA256 = '9d6e82a073195a2b9b6be61a4c8c758ea335316b72926dc72762ebfb02a31b31'
LAYER_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v11.json'
LAYER_PREVIOUS_FREEZE_SHA256 = '11be377833a2a7400fe94e1f95bbc06252342d6dbf0921b737f02af76e661ce2'
DIRECT_DESCRIPTOR = 'evidence/computed_bridge_v1/direct_entry_v8.json'
DIRECT_DESCRIPTOR_SHA256 = '6f5e7b1ff028a4a150e72ba41134a0b01c0713a888ab21af0b8052ecc963149d'
DIRECT_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v12.json'
DIRECT_PREVIOUS_FREEZE_SHA256 = '4b4cd91cb8c8177be951addd32542b4359ea98e39012dff5153fb99d1295b41b'
DIRECT_TEST = 'tests/test_computed_bridge_direct_entry.py'
DIRECT_FAILURE_RECORDS = frozenset('evidence/computed_bridge_v1/direct_entry_failures_v8/' + name for name in (
    'ci_failure.json', 'ci_runtime_311.log', 'make3_final.json', 'make3_command_result.json',
    'make3_stop_request.json', 'make3_stop_delivery.json', 'make3_supervisor_result.json',
    'make3_partial_events.json'))
BUDGET_DESCRIPTOR = 'evidence/computed_bridge_v1/cognitive_budget_v9.json'
BUDGET_DESCRIPTOR_SHA256 = 'f692b34c7975de1e371c2840ca37379770a9028728228c550557516e00c01801'
BUDGET_ARCHIVE = 'evidence/computed_bridge_v1/cognitive_budget_before_v9.tar.gz'
BUDGET_ARCHIVE_SHA256 = '286e527b987c895eeba247001a6ede1142f02a493269f2e8712a881dff6d8058'
BUDGET_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v13.json'
BUDGET_PREVIOUS_FREEZE_SHA256 = '81f286e4454ca40b7586773f4bb319e128828ff0286548f7b67346fd8267387b'
BUDGET_PREVIOUS_MIGRATION = 'evidence/computed_bridge_v1/runtime_migration_v8.json'
BUDGET_PREVIOUS_MIGRATION_SHA256 = '887109c8ebc3fa3b1d4157eaaf5b46e4c9d1aa357d45e3aabc89a7121230dc7a'
BUDGET_PREVIOUS_HEAD = '49574abcf05693ddffa9de627c35bb31deca77a0'
BUDGET_PREVIOUS_TREE = '6892d702a9bce39530c6ed71d6a7b974ac401e64'
BUDGET_RUNTIME = 'tools/grammar_catalog/operation_rag.py'
BUDGET_SOURCE_PATHS = frozenset((
    'docs/COMPUTED_KNOWLEDGE_INTEGRATION_AR.md',
    'tests/test_cognitive_graph.py',
    'tests/test_computed_bridge_successor.py',
    'tests/test_io_gateway_replay_resources.py',
    'tools/computed_bridge_successor.py',
    'tools/grammar_catalog/operation_rag.py',
    'tools/interpretive_links_regression.py',
))
BUDGET_ADDED_PATHS = frozenset((
    'tests/test_cognitive_lesson_budget.py',
    'docs/COGNITIVE_LESSON_BUDGET_AR.md',
))
BUDGET_FAILURE_RECORDS = frozenset((
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/ci_terminal_summary.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/communicate_1.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/contract.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/diagnose_once.py',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/environment.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/final.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/gateway_snapshot_after.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/gateway_snapshot_before.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/native_after.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/native_before.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/source_after.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/source_before.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/started.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/transport_result.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/worker_observations.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/worker_payload.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/worker_stderr_1.bin',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/diagnostic/worker_stdout_1.bin',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/command_result.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/command_stderr.log',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/command_stdout.log',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/final.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/source_after.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/source_before.json',
    'evidence/computed_bridge_v1/cognitive_budget_failures_v9/make4/terminal_events.json',
))

UPSTREAM_DESCRIPTOR = 'evidence/computed_bridge_v1/upstream_merge_v9.json'
UPSTREAM_DESCRIPTOR_SHA256 = '44fa341e8cf8f0683e0c51c75d9140d2d6cc4683027b55811fab6995d21a0dd0'
UPSTREAM_HEAD = 'e01b61d648161e93c92fb3e821dc55acd3235000'
UPSTREAM_TREE = '02dffbac8af61bcf8efcac77feb3ad705d3a1e0b'
UPSTREAM_PATHS = frozenset((
    'docs/KIMI_C1_C107_FDE_INTAKE_AR.md',
    'evidence/research/kimi_c86_c107/archive_inventory.json',
    'evidence/research/kimi_c86_c107/c103_dependency_repair.patch',
    'evidence/research/kimi_c86_c107/c103_dependency_repair_tests.py',
    'evidence/research/kimi_c86_c107/replay_receipt.json',
    'tests/test_research_kimi_intake.py',
    'tools/research_kimi_intake.py',
))

BASE_HEAD = '03fb7faa14a46d7ec9ef3591f60e43c1deaf1193'
BASE_TREE = 'c06a2976146005f23879374a7e38eb6ffe26927b'
PREVIOUS_DEPENDENCIES = 'evidence/lafz_binary_bridge_v2/oracle_dependency_freeze_v8.json'
PREVIOUS_DEPENDENCIES_SHA256 = '78effbd4055d7965f7be6f2acd15313f337943fe6e65a02fef219992f597b5f6'
RUNTIME = 'evidence/lafz_binary_bridge_v2/code_freeze_v2.json'
RUNTIME_SHA256 = '7f22ae6480a14ed86719bea476851bd58a42200d31c312bf9244de30d467a8d3'
PATHS = frozenset((
    'integrations/current_proof_references.mk',
    'tools/ci_budget_successor.py',
    'tools/interpretive_links_regression.py',
))
PREVIOUS_ASSETS = frozenset('evidence/computed_bridge_v1/integration/' + name for name in (
    'proof_catalog.json', 'grammar_link_summary.json', 'mantuq_proof_links.json',
    'linguistic_proof_links.json', 'licensed_proof_links.json',
    'article_proof_links.json', 'sourced_proof_links.json'))

ASSETS = frozenset('evidence/d30_patterns_v1/integration/' + Path(name).name for name in PREVIOUS_ASSETS)
D30_DESCRIPTOR = 'evidence/computed_bridge_v1/d30_registration_v10.json'
D30_DESCRIPTOR_SHA256 = 'e21c116f29bb3e479f1328b2953843231755624dd3ae7590d400e82b4192d0e8'  # Not an invented future hash; unmaterialized staging fails closed.
D30_ARCHIVE = 'evidence/computed_bridge_v1/d30_registration_before_v10.tar.gz'
D30_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v14.json'
D30_PREVIOUS_FREEZE_SHA256 = '57752e3cded88bfff03827056e61705ac59f84ae5e81c5c67be4974b3818526d'
D30_PREVIOUS_MIGRATION = 'evidence/computed_bridge_v1/runtime_migration_v9.json'
D30_PREVIOUS_MIGRATION_SHA256 = '7abb803c80a02731319075cbb7b2a33c384c6b68fc19b4a8dbfa78cbe7ad6e72'
D30_BASE_HEAD = 'e5a4fc4e3fbfd97c01da53f18b6dcd00f3bb00ac'
D30_BASE_TREE = '837a8756d22b6042efaa2a342851db835148d4cc'
D30_SELF_PATHS = frozenset(('tools/computed_bridge_successor.py',))
D30_SOURCE_PATHS = frozenset((
    'formal/Audit.lean', 'formal/Nabt.lean', 'formal/lakefile.lean', 'formal/theorems.json',
    'formal/Nabt/A116UnpackProof.lean',
    'tools/entropy_framework/registry.json', 'integrations/current_proof_references.mk',
    'tools/computed_bridge_successor.py', 'tools/interpretive_links_regression.py',
    'tests/test_computed_bridge_successor.py', 'docs/COMPUTED_KNOWLEDGE_INTEGRATION_AR.md',
    'GNUmakefile', 'tools/grammar_catalog/gateway_routes.py', 'tools/grammar_catalog/ntp.py',
    'tools/grammar_catalog/gateway.py',
))
D30_ADDED_PATHS = frozenset((
    'formal/Nabt/D30WitnessLedgerDraft.lean', 'formal/Nabt/PatternCompletion.lean',
    'formal/Nabt/CompletionMask.lean', 'formal/Nabt/D30CompletionRefinement.lean',
    'formal/Nabt/PatternDictionary.lean', 'formal/Nabt/CanonicalLegacy.lean',
    'formal/Nabt/PatternMinimalCover.lean', 'formal/Nabt/CertifiedPatternBoundary.lean',
    'formal/D30CompletionMain.lean', 'tools/grammar_catalog/d30_completion.py',
    'tests/test_ntp_d30_completion.py', 'integrations/d30_completion.mk',
    'docs/D30_COMPLETION_NTP_AR.md', 'examples/io_gateway/d30_completion.json',
    '.github/workflows/d30-completion.yml',
)) | ASSETS


REPAIR_DESCRIPTOR = 'evidence/computed_bridge_v1/a116_import_v11.json'
REPAIR_DESCRIPTOR_SHA256 = '70646e7755363df8113245f33162562dffe4e5d3492531c193ad326d4b0d3792'
REPAIR_ARCHIVE = 'evidence/computed_bridge_v1/a116_import_before_v11.tar.gz'
REPAIR_PREVIOUS_FREEZE = 'evidence/computed_bridge_v1/oracle_dependency_freeze_v15.json'
REPAIR_PREVIOUS_FREEZE_SHA256 = 'cce169aa5665fb65bacd1280de0f2761f94490755efc5342a7e88fbc5307ef43'
REPAIR_PREVIOUS_MIGRATION = 'evidence/computed_bridge_v1/runtime_migration_v10.json'
REPAIR_PREVIOUS_MIGRATION_SHA256 = 'a52d12cae56da46b7ca8b57e9d0f82f0545e83b0dced345911d497577b32a6ac'
REPAIR_BASE_HEAD = '3c269706fd8e51a63a2e2cfdd549b654db337b00'
REPAIR_BASE_TREE = '2691caf44afe50bbb01d044dd34703fcdb2dcdc9'
REPAIR_SOURCE_PATHS = frozenset((
    'tools/computed_bridge_successor.py', 'tools/interpretive_links_regression.py',
    'tests/test_computed_bridge_successor.py', 'tests/test_a116_unpack_refinement.py',
))
REPAIR_SELF_PATHS = frozenset(('tools/computed_bridge_successor.py',))
REPAIR_FAILURE_PATHS = frozenset((
    'evidence/computed_bridge_v1/a116_import_failures_v11/native_gateway.log',
    'evidence/computed_bridge_v1/a116_import_failures_v11/failure_record.json',
))

def require(condition, message):
    if not condition:
        raise ValueError(message)

def record(raw):
    return {'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}

def local(root, name):
    require(type(name) is str and bool(name) and '\\' not in name, 'Invalid computed successor path')
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name and '..' not in path.parts,
            'Invalid computed successor path')
    result = root / name
    require(result.resolve() == result and result.is_file(),
            'Missing or symlink computed successor input: ' + name)
    return result

def manifest():
    raw = MIGRATION.read_bytes()
    require(sha256(raw).hexdigest() == MIGRATION_SHA256, 'Unapproved computed bridge migration')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.computed-bridge-source-migration.v11'
            and value['base_head'] == BASE_HEAD and value['base_tree'] == BASE_TREE
            and value['previous_dependency_freeze_sha256'] == PREVIOUS_DEPENDENCIES_SHA256
            and value['runtime_freeze_sha256'] == RUNTIME_SHA256
            and value['phase'] == 'EXPOSED_REGRESSION_NOT_A_NEW_BLIND_EXPERIMENT'
            and value['archive_sha256'] == ARCHIVE_SHA256,
            'Unapproved computed bridge lineage')
    require(len(value['files']) == len(PATHS) and {r['path'] for r in value['files']} == PATHS
            and all(r['before'] != r['after'] for r in value['files']),
            'Computed bridge migration inventory differs')
    require(set(value['assets']) == ASSETS, 'Computed bridge asset inventory differs')
    require(value['supersedes_failed_candidate_v9'] == {
        'status':'FAILED_NTP_JSON_SHAPE', 'freeze_sha256':FAILED_FREEZE_SHA256,
        'descriptor_sha256':FAILED_DESCRIPTOR_SHA256, 'archive_sha256':FAILED_ARCHIVE_SHA256},
        'Computed failed-candidate identity differs')
    require(value['storage_repack'] == {
        'status': 'LOCAL_CHECKED_STORAGE_REPACK', 'release_approval': False,
        'checked_freeze_sha256': CHECKED_FREEZE_SHA256,
        'descriptor_sha256': STORAGE_DESCRIPTOR_SHA256}, 'Computed storage lineage differs')
    require(value['layer_indices_repair'] == {
        'reason': 'MISSING_CURRENT_LAYER_INDICES', 'previous_status': 'CI_FAILED_MISSING_LAYER_INDICES',
        'release_approval': False, 'previous_freeze_sha256': LAYER_PREVIOUS_FREEZE_SHA256,
        'descriptor_sha256': LAYER_DESCRIPTOR_SHA256}, 'Computed layer-index lineage differs')
    require(value['direct_entry_repair'] == {
        'reason': 'DIRECT_SCRIPT_IMPORT_PACKAGE_ROOT_MISSING',
        'previous_status': 'CI_FAILED_DIRECT_SCRIPT_IMPORT', 'release_approval': False,
        'previous_freeze_sha256': DIRECT_PREVIOUS_FREEZE_SHA256,
        'descriptor_sha256': DIRECT_DESCRIPTOR_SHA256}, 'Computed direct-entry lineage differs')
    require(value.get('d30_registration') == d30_lineage(), 'D30 identity lineage differs')
    require(value.get('a116_import_repair') == a116_import_lineage(), 'A116 import repair lineage differs')
    return value

@lru_cache(maxsize=4)
def _archive_rows(raw, manifest_raw):
    value = json.loads(manifest_raw)
    wanted = {r['path']: r['before'] for r in value['files']}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(PATHS) and {m.name for m in members} == PATHS
                and all(m.isfile() for m in members), 'Computed predecessor archive inventory differs')
        rows = tuple((m.name, saved.extractfile(m).read()) for m in members)
    for name, content in rows:
        require(record(content) == wanted[name], 'Computed archived predecessor differs: ' + name)
    return rows

def historical_bytes(value=None):
    value = manifest() if value is None else value
    require(value == manifest(), 'Unapproved computed bridge archive descriptor')
    require(value['archive_filename'] == 'runtime_migration_before_v5.tar.gz',
            'Unexpected computed predecessor archive')
    raw = local(DIRECTORY, value['archive_filename']).read_bytes()
    require(sha256(raw).hexdigest() == ARCHIVE_SHA256, 'Computed predecessor archive changed')
    return dict(_archive_rows(raw, json.dumps(value, sort_keys=True).encode()))

def predecessor_bytes(name, raw):
    """One inverse only. Unlisted bytes remain their historical owner's duty."""
    require(type(raw) is bytes, 'Computed predecessor input must be bytes')
    if name not in PATHS:
        # A closed later delta (notably GNUmakefile) precedes the older owners.
        # The three PATHS go directly current -> 03fb below, never via e5.
        return d30_predecessor_bytes(name, raw)
    value = manifest()
    row = next(r for r in value['files'] if r['path'] == name)
    require(record(raw) == row['after'], 'Unapproved computed successor source or rollback: ' + name)
    return historical_bytes(value)[name]

def previous_file_row(path):
    path = Path(path)
    name = path.relative_to(ROOT).as_posix()
    return {'path': name, **record(predecessor_bytes(name, local(ROOT, name).read_bytes()))}

def validate(root=ROOT):
    root = Path(root).resolve()
    value = manifest()
    historical_bytes(value)
    require(sha256(local(root, PREVIOUS_DEPENDENCIES).read_bytes()).hexdigest()
            == PREVIOUS_DEPENDENCIES_SHA256, 'Previous v8 dependency freeze changed')
    require(sha256(local(root, RUNTIME).read_bytes()).hexdigest()
            == RUNTIME_SHA256, 'Runtime freeze changed during computed bridge transition')
    for row in value['files']:
        predecessor_bytes(row['path'], local(root, row['path']).read_bytes())
    for name, expected in value['assets'].items():
        require(record(local(root, name).read_bytes()) == expected,
                'Computed bridge asset changed: ' + name)
    validate_d30_current(root)
    return value

@lru_cache(maxsize=2)
def _failed_rows(archive_raw, freeze_raw):
    frozen = json.loads(freeze_raw)
    expected = {r['path']: {'bytes':r['bytes'],'sha256':r['sha256']} for r in frozen['files']}
    require(len(expected) == len(frozen['files']) == 810, 'Failed candidate inventory differs')
    with tarfile.open(fileobj=io.BytesIO(archive_raw), mode='r:gz') as archive:
        members = archive.getmembers()
        require(len(members) == len(expected) and {m.name for m in members} == set(expected)
                and all(m.isfile() for m in members), 'Failed candidate archive inventory differs')
        rows = tuple((m.name, archive.extractfile(m).read()) for m in members)
    for name, raw in rows:
        require(record(raw) == expected[name], 'Failed candidate archived source differs: ' + name)
    return rows

def storage_manifest(root=ROOT):
    raw = local(Path(root).resolve(), STORAGE_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == STORAGE_DESCRIPTOR_SHA256,
            'Storage descriptor changed')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.computed-bridge-storage-repack.v6'
            and value['status'] == 'LOCAL_CHECKED_STORAGE_REPACK'
            and value['release_approval'] is False and value['semantic_change'] is False,
            'Storage repack cannot become a semantic or release approval')
    require(tuple(part['path'] for part in value['parts']) == STORAGE_PARTS
            and all(0 < part['bytes'] < 8_000_000 for part in value['parts'])
            and value['original']['path'] == FAILED_ARCHIVE
            and value['original']['sha256'] == FAILED_ARCHIVE_SHA256,
            'Storage part order or original identity differs')
    return value

def failed_archive_bytes(root=ROOT):
    """Reassemble exact retained bytes; check both parts before any tar decoding."""
    root = Path(root).resolve()
    value = storage_manifest(root)
    cached = root / FAILED_ARCHIVE
    require(not cached.exists() and not cached.is_symlink(),
            'Unapproved assembled archive cache')
    chunks = []
    for part in value['parts']:
        raw = local(root, part['path']).read_bytes()
        require(record(raw) == {'bytes': part['bytes'], 'sha256': part['sha256']},
                'Storage part changed: ' + part['path'])
        chunks.append(raw)
    raw = b''.join(chunks)
    require(record(raw) == {'bytes': value['original']['bytes'], 'sha256': FAILED_ARCHIVE_SHA256},
            'Reassembled failed candidate archive changed')
    return raw

def storage_source_bytes(root=ROOT):
    root = Path(root).resolve()
    value = storage_manifest(root)['source_archive']
    raw = local(root, value['path']).read_bytes()
    require(record(raw) == {'bytes': value['bytes'], 'sha256': value['sha256']},
            'Storage predecessor source archive changed')
    require(set(value['files']) == STORAGE_SOURCE_PATHS, 'Storage source inventory differs')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(STORAGE_SOURCE_PATHS)
                and {m.name for m in members} == STORAGE_SOURCE_PATHS
                and all(m.isfile() for m in members), 'Storage source archive inventory differs')
        rows = {m.name: saved.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == value['files'][name], 'Storage predecessor source differs: ' + name)
    return rows

def checked_v10_bytes(root=ROOT):
    """Restore all 815 checkpoint inputs without changing their historical status."""
    root = Path(root).resolve()
    descriptor = storage_manifest(root)
    freeze = local(root, CHECKED_FREEZE).read_bytes()
    require(sha256(freeze).hexdigest() == CHECKED_FREEZE_SHA256,
            'Checked v10 dependency freeze changed')
    previous = descriptor['previous_migration']
    require(record(local(root, previous['path']).read_bytes()) ==
            {'bytes': previous['bytes'], 'sha256': previous['sha256']}, 'Checked v5 migration changed')
    frozen = json.loads(freeze)
    expected = {row['path']: {'bytes': row['bytes'], 'sha256': row['sha256']} for row in frozen['files']}
    require(len(expected) == len(frozen['files']) == 815, 'Checked v10 inventory differs')
    before = storage_source_bytes(root)
    rows = {}
    for name, wanted in expected.items():
        raw = (failed_archive_bytes(root) if name == FAILED_ARCHIVE else
               historical_v13_source(root, name, before))
        require(record(raw) == wanted, 'Checked v10 source differs: ' + name)
        rows[name] = raw
    return rows

def layer_manifest(root=ROOT):
    raw = local(Path(root).resolve(), LAYER_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == LAYER_DESCRIPTOR_SHA256, 'Layer-index descriptor changed')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.computed-bridge-layer-indices.v7'
            and value['reason'] == 'MISSING_CURRENT_LAYER_INDICES'
            and value['previous_status'] == 'CI_FAILED_MISSING_LAYER_INDICES'
            and value['proof_failure'] is False and value['semantic_change'] is False
            and value['release_approval'] is False, 'Layer-index repair authority changed')
    require(len(value['required_assets']) == 7
            and set(value['required_assets']) == {Path(name).name for name in ASSETS},
            'Layer-index closed inventory differs')
    return value

def layer_source_bytes(root=ROOT):
    root = Path(root).resolve()
    value = layer_manifest(root)['source_archive']
    raw = local(root, value['path']).read_bytes()
    require(record(raw) == {'bytes': value['bytes'], 'sha256': value['sha256']},
            'Layer-index predecessor source archive changed')
    require(set(value['files']) == STORAGE_SOURCE_PATHS, 'Layer-index predecessor inventory differs')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(STORAGE_SOURCE_PATHS)
                and {m.name for m in members} == STORAGE_SOURCE_PATHS
                and all(m.isfile() for m in members), 'Layer-index source archive inventory differs')
        rows = {m.name: saved.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == value['files'][name], 'Layer-index predecessor source differs: ' + name)
    return rows

def retained_v11_bytes(root=ROOT):
    """Reconstruct 821 exact inputs; preserve local PASS separately from failed CI."""
    root = Path(root).resolve()
    descriptor = layer_manifest(root)
    freeze = local(root, LAYER_PREVIOUS_FREEZE).read_bytes()
    require(sha256(freeze).hexdigest() == LAYER_PREVIOUS_FREEZE_SHA256,
            'Retained v11 dependency freeze changed')
    previous = descriptor['previous_migration']
    require(record(local(root, previous['path']).read_bytes()) ==
            {'bytes': previous['bytes'], 'sha256': previous['sha256']}, 'Retained v6 migration changed')
    frozen = json.loads(freeze)
    expected = {row['path']: {'bytes': row['bytes'], 'sha256': row['sha256']} for row in frozen['files']}
    require(len(expected) == len(frozen['files']) == 821, 'Retained v11 inventory differs')
    before = layer_source_bytes(root)
    rows = {}
    for name, wanted in expected.items():
        raw = historical_v13_source(root, name, before)
        require(record(raw) == wanted, 'Retained v11 source differs: ' + name)
        rows[name] = raw
    return rows

def direct_entry_manifest(root=ROOT):
    raw = local(Path(root).resolve(), DIRECT_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == DIRECT_DESCRIPTOR_SHA256, 'Direct-entry descriptor changed')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.computed-bridge-direct-entry.v8'
            and value['reason'] == 'DIRECT_SCRIPT_IMPORT_PACKAGE_ROOT_MISSING'
            and value['previous_status'] == 'CI_FAILED_DIRECT_SCRIPT_IMPORT'
            and value['proof_failure'] is False and value['semantic_change'] is False
            and value['release_approval'] is False and value['added_regression_test'] == DIRECT_TEST,
            'Direct-entry repair authority changed')
    require(set(value['failure_records']) == DIRECT_FAILURE_RECORDS,
            'Direct-entry failure-record inventory differs')
    return value

def direct_entry_source_bytes(root=ROOT):
    root = Path(root).resolve()
    value = direct_entry_manifest(root)['source_archive']
    raw = local(root, value['path']).read_bytes()
    require(record(raw) == {'bytes': value['bytes'], 'sha256': value['sha256']},
            'Direct-entry predecessor source archive changed')
    require(set(value['files']) == STORAGE_SOURCE_PATHS, 'Direct-entry predecessor inventory differs')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(STORAGE_SOURCE_PATHS)
                and {m.name for m in members} == STORAGE_SOURCE_PATHS
                and all(m.isfile() for m in members), 'Direct-entry source archive inventory differs')
        rows = {m.name: saved.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == value['files'][name], 'Direct-entry predecessor source differs: ' + name)
    return rows

def direct_entry_failure_bytes(root=ROOT):
    root = Path(root).resolve()
    descriptor = direct_entry_manifest(root)
    rows = {}
    for name, wanted in descriptor['failure_records'].items():
        raw = local(root, name).read_bytes()
        require(record(raw) == wanted, 'Retained direct-entry failure record changed: ' + name)
        rows[name] = raw
    prefix = 'evidence/computed_bridge_v1/direct_entry_failures_v8/'
    ci = json.loads(rows[prefix + 'ci_failure.json'])
    stopped = json.loads(rows[prefix + 'make3_final.json'])
    delivery = json.loads(rows[prefix + 'make3_stop_delivery.json'])
    require(ci['head'] == descriptor['previous_head'] and ci['exit_code'] == 1
            and ci['unit_test_failure_observed'] is False
            and stopped['status'] == 'INTERRUPTED' and stopped['signal'] == 15
            and stopped['source_unchanged'] is True and stopped['release_qualified'] is False
            and delivery['signal'] == 15 and delivery['delivered'] is True,
            'Failed CI or interrupted make cannot become qualification')
    return rows

def retained_v12_bytes(root=ROOT):
    """Restore 827 exact inputs without relabeling failed CI or interrupted make."""
    root = Path(root).resolve()
    descriptor = direct_entry_manifest(root)
    freeze = local(root, DIRECT_PREVIOUS_FREEZE).read_bytes()
    require(sha256(freeze).hexdigest() == DIRECT_PREVIOUS_FREEZE_SHA256,
            'Retained v12 dependency freeze changed')
    previous = descriptor['previous_migration']
    require(record(local(root, previous['path']).read_bytes()) ==
            {'bytes': previous['bytes'], 'sha256': previous['sha256']}, 'Retained v7 migration changed')
    frozen = json.loads(freeze)
    expected = {row['path']: {'bytes': row['bytes'], 'sha256': row['sha256']} for row in frozen['files']}
    require(len(expected) == len(frozen['files']) == 827, 'Retained v12 inventory differs')
    before = direct_entry_source_bytes(root)
    rows = {}
    for name, wanted in expected.items():
        raw = historical_v13_source(root, name, before)
        require(record(raw) == wanted, 'Retained v12 source differs: ' + name)
        rows[name] = raw
    return rows

def failed_candidate_bytes(root=ROOT):
    """Reconstruct the complete failed candidate without declaring it accepted."""
    root = Path(root).resolve()
    descriptor = local(root,FAILED_DESCRIPTOR).read_bytes()
    freeze = local(root,FAILED_FREEZE).read_bytes()
    archive = failed_archive_bytes(root)
    require(sha256(descriptor).hexdigest() == FAILED_DESCRIPTOR_SHA256,
            'Failed candidate descriptor changed')
    require(sha256(freeze).hexdigest() == FAILED_FREEZE_SHA256,
            'Failed candidate freeze changed')
    require(sha256(archive).hexdigest() == FAILED_ARCHIVE_SHA256,
            'Failed candidate archive changed')
    value = json.loads(descriptor)
    require(value['status'] == 'FAILED_NTP_JSON_SHAPE' and value['release_approval'] is False,
            'Failed candidate must not become approval')
    return dict(_failed_rows(archive,freeze))

def budget_repair_lineage():
    return {'reason': 'COGNITIVE_LESSON_WORKER_CPU_CLASS_MISMATCH',
            'previous_status': 'LOCAL_MAKE_FAILED_WORKER_BUDGET_WITH_SAME_HEAD_CI_PASSED',
            'release_approval': False, 'previous_freeze_sha256': BUDGET_PREVIOUS_FREEZE_SHA256,
            'descriptor_sha256': BUDGET_DESCRIPTOR_SHA256}

def budget_manifest(root=ROOT):
    raw = local(Path(root).resolve(), BUDGET_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == BUDGET_DESCRIPTOR_SHA256, 'Cognitive-budget descriptor changed')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.computed-bridge-cognitive-budget.v9'
            and value['reason'] == budget_repair_lineage()['reason']
            and value['previous_status'] == budget_repair_lineage()['previous_status']
            and value['previous_head'] == BUDGET_PREVIOUS_HEAD and value['previous_tree'] == BUDGET_PREVIOUS_TREE
            and value['release_approval'] is False and value['proof_failure'] is False
            and value['semantic_acceptance_change'] is False and value['resource_policy_change'] is True,
            'Cognitive-budget repair authority changed')
    require(value['previous_dependencies']['path'] == BUDGET_PREVIOUS_FREEZE
            and value['previous_dependencies']['sha256'] == BUDGET_PREVIOUS_FREEZE_SHA256
            and value['previous_dependencies']['entries'] == 840
            and value['previous_migration']['path'] == BUDGET_PREVIOUS_MIGRATION
            and value['previous_migration']['sha256'] == BUDGET_PREVIOUS_MIGRATION_SHA256,
            'Cognitive-budget previous identity changed')
    require(set(value['source_archive']['files']) == BUDGET_SOURCE_PATHS
            and value['source_archive']['path'] == BUDGET_ARCHIVE
            and value['source_archive']['sha256'] == BUDGET_ARCHIVE_SHA256
            and set(value['added_paths']) == BUDGET_ADDED_PATHS
            and set(value['failure_records']) == BUDGET_FAILURE_RECORDS,
            'Cognitive-budget closed inventory differs')
    change = value['budget_change']
    require(change['path'] == BUDGET_RUNTIME and change['route'] == 'cognitive.lesson'
            and change['before_cpu_wall_seconds'] == [20, 30] and change['after_cpu_wall_seconds'] == [120, 180],
            'Cognitive-budget route or bounded class differs')
    return value

def budget_source_bytes(root=ROOT):
    root = Path(root).resolve(); value = budget_manifest(root)['source_archive']
    raw = local(root, BUDGET_ARCHIVE).read_bytes()
    require(record(raw) == {'bytes': value['bytes'], 'sha256': BUDGET_ARCHIVE_SHA256},
            'Cognitive-budget predecessor archive changed')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
        members = archive.getmembers()
        require(len(members) == len(BUDGET_SOURCE_PATHS) and {m.name for m in members} == BUDGET_SOURCE_PATHS
                and all(m.isfile() for m in members), 'Cognitive-budget predecessor inventory differs')
        rows = {m.name: archive.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == value['files'][name], 'Cognitive-budget archived source differs: ' + name)
    return rows

def historical_v13_source(root, name, layer_before):
    """Historical view only; layer archives win and no inverse is applied twice."""
    if name in layer_before:
        return layer_before[name]
    if name in BUDGET_SOURCE_PATHS:
        return budget_source_bytes(root)[name]
    return historical_v14_source(root, name)

def retained_v13_bytes(root=ROOT):
    """Restore all 840 inputs without erasing the failed local make4 observation."""
    root = Path(root).resolve(); descriptor = budget_manifest(root)
    freeze = local(root, BUDGET_PREVIOUS_FREEZE).read_bytes()
    require(record(freeze) == {key: descriptor['previous_dependencies'][key] for key in ('bytes', 'sha256')},
            'Retained v13 dependency freeze changed')
    previous = descriptor['previous_migration']
    require(record(local(root, previous['path']).read_bytes()) == {key: previous[key] for key in ('bytes', 'sha256')},
            'Retained v8 migration changed')
    frozen = json.loads(freeze)
    expected = {r['path']: {'bytes': r['bytes'], 'sha256': r['sha256']} for r in frozen['files']}
    require(len(expected) == len(frozen['files']) == 840, 'Retained v13 inventory differs')
    before = budget_source_bytes(root); rows = {}
    for name, wanted in expected.items():
        raw = before[name] if name in before else historical_v14_source(root, name)
        require(record(raw) == wanted, 'Retained v13 source differs: ' + name); rows[name] = raw
    return rows

def validate_budget_change(root=ROOT):
    root = Path(root).resolve(); value = budget_manifest(root)['budget_change']
    require(record(budget_source_bytes(root)[BUDGET_RUNTIME]) == value['before'], 'Cognitive-budget prior policy differs')
    require(record(local(root, BUDGET_RUNTIME).read_bytes()) == value['after'],
            'Unapproved cognitive-budget source or rollback')
    return value

def budget_failure_bytes(root=ROOT):
    root = Path(root).resolve(); descriptor = budget_manifest(root); rows = {}
    for name, expected in descriptor['failure_records'].items():
        raw = local(root, name).read_bytes()
        require(record(raw) == expected, 'Retained cognitive-budget failure record changed: ' + name)
        rows[name] = raw
    prefix = 'evidence/computed_bridge_v1/cognitive_budget_failures_v9/'
    def parsed(name):
        return json.loads(rows[prefix + name])
    make = parsed('make4/final.json'); diagnostic = parsed('diagnostic/final.json')
    communication = parsed('diagnostic/communicate_1.json'); contract = parsed('diagnostic/contract.json')
    transport = parsed('diagnostic/transport_result.json'); ci = parsed('ci_terminal_summary.json')
    require(make['status'] == 'FAILED' and make['make_exit_code'] == 2 and make['final_record_complete'] is True
            and make['source_unchanged'] is True and make['tools_unchanged'] is True
            and make['drivers_unchanged'] is True and make['release_qualified'] is False,
            'Failed make4 cannot become qualification')
    require(diagnostic['status'] == 'DIAGNOSTIC_COMPLETE' and diagnostic['qualification'] is False
            and diagnostic['release_qualified'] is False and diagnostic['NTP_started'] is False
            and diagnostic['head'] == BUDGET_PREVIOUS_HEAD and diagnostic['tree'] == BUDGET_PREVIOUS_TREE
            and diagnostic['source_identity'] == make['source_identity']
            and diagnostic['source_unchanged'] is True and diagnostic['native_unchanged'] is True
            and diagnostic['gateway_snapshot_unchanged'] is True and diagnostic['worker_invocations'] == 1,
            'CPU diagnostic cannot become source or release approval')
    require(communication['returncode'] == -24
            and communication['termination_signal'] == {'number': 24, 'name': 'SIGXCPU'}
            and communication['timeout'] == 30 and communication['completed'] is True
            and contract['cpu_soft_seconds'] == 20 and contract['cpu_hard_seconds'] == 21
            and contract['wall_seconds'] == 30 and contract['limits_from_installed_route'] == [20, 30]
            and transport == {'execution_status': 'RESOURCE_LIMIT', 'code': 'WORKER_BUDGET', 'semantic_rank_promoted': False},
            'Retained CPU failure differs from the measured installed policy')
    require(ci['head'] == BUDGET_PREVIOUS_HEAD and ci['tree'] == BUDGET_PREVIOUS_TREE
            and ci['all_required_workflows_success'] is True and ci['all_required_jobs_success'] is True
            and ci['required_workflows'] == 38 and ci['required_jobs'] == 59,
            'Successful historical CI must remain distinct from failed local make')
    for name, expected in diagnostic['files'].items():
        require(record(rows[prefix + 'diagnostic/' + name]) == expected,
                'CPU diagnostic receipt binding changed: ' + name)
    return rows


def upstream_lineage():
    return {'status': 'IDENTITY_ONLY_PENDING_COMBINED_TREE_QUALIFICATION',
            'head': UPSTREAM_HEAD, 'tree': UPSTREAM_TREE,
            'descriptor_sha256': UPSTREAM_DESCRIPTOR_SHA256, 'release_approval': False}

def validate_upstream(root=ROOT):
    root = Path(root).resolve()
    raw = local(root, UPSTREAM_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == UPSTREAM_DESCRIPTOR_SHA256, 'Upstream descriptor changed')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.upstream-merge-review.v1'
            and value['main'] == UPSTREAM_HEAD and value['merge_head'] == UPSTREAM_HEAD
            and value['tree'] == UPSTREAM_TREE and value['only_added'] is True
            and value['overlap_with_v13_840'] == [] and value['release_approval'] is False
            and len(value['files']) == len(UPSTREAM_PATHS)
            and {row['path'] for row in value['files']} == UPSTREAM_PATHS,
            'Upstream merge identity or closed inventory differs')
    for row in value['files']:
        require(row['status'] == 'A' and record(local(root, row['path']).read_bytes()) ==
                {key: row[key] for key in ('bytes', 'sha256')},
                'Upstream source differs: ' + row['path'])
    return value

def dependency_paths():
    """Dynamic current source inventory; compiled native bytes are environment-specific."""
    from tools.entropy_framework.reuse import current_catalog
    _, selected, _, inputs = current_catalog(ROOT)
    require(selected == 'evidence/d30_patterns_v1/integration/proof_catalog.json',
            'Computed bridge proof selector differs')
    paths = set(PATHS) | ASSETS | PREVIOUS_ASSETS | set(inputs) | {
        REPAIR_DESCRIPTOR, REPAIR_ARCHIVE, REPAIR_PREVIOUS_FREEZE, REPAIR_PREVIOUS_MIGRATION,
        *REPAIR_SOURCE_PATHS, *REPAIR_FAILURE_PATHS,
        'evidence/computed_bridge_v1/runtime_migration_v11.json',
        D30_DESCRIPTOR, D30_ARCHIVE, D30_PREVIOUS_FREEZE, D30_PREVIOUS_MIGRATION,
        *D30_SOURCE_PATHS, *D30_ADDED_PATHS,
        'tools/entropy_framework/registry.json', 'tests/test_current_proof_references.py',
        'evidence/computed_bridge_v1/runtime_migration_v10.json',
        'tools/computed_bridge_successor.py', 'tests/test_computed_bridge_successor.py',
        'evidence/computed_bridge_v1/runtime_migration_v5.json',
        'evidence/computed_bridge_v1/runtime_migration_v6.json',
        'evidence/computed_bridge_v1/runtime_migration_v7.json',
        'evidence/computed_bridge_v1/runtime_migration_v8.json',
        'evidence/computed_bridge_v1/runtime_migration_v9.json',
        'evidence/computed_bridge_v1/runtime_migration_before_v5.tar.gz',
        'evidence/computed_bridge_v1/storage_repack_before_v6.tar.gz',
        'evidence/computed_bridge_v1/layer_indices_before_v7.tar.gz',
        'evidence/computed_bridge_v1/direct_entry_before_v8.tar.gz',
        DIRECT_DESCRIPTOR, DIRECT_PREVIOUS_FREEZE, DIRECT_TEST, *DIRECT_FAILURE_RECORDS,
        LAYER_DESCRIPTOR, LAYER_PREVIOUS_FREEZE,
        PREVIOUS_DEPENDENCIES, FAILED_FREEZE, FAILED_DESCRIPTOR, STORAGE_DESCRIPTOR, CHECKED_FREEZE,
        *STORAGE_PARTS, *STORAGE_SOURCE_PATHS,
        BUDGET_DESCRIPTOR, BUDGET_ARCHIVE, BUDGET_PREVIOUS_FREEZE,
        *BUDGET_SOURCE_PATHS, *BUDGET_ADDED_PATHS, *BUDGET_FAILURE_RECORDS,
        UPSTREAM_DESCRIPTOR, *UPSTREAM_PATHS,
    }
    retained_v15_bytes()
    validate_repair_current()
    retained_v14_bytes()
    validate_d30_current()
    checked_v10_bytes()
    retained_v11_bytes()
    retained_v12_bytes()
    direct_entry_failure_bytes()
    retained_v13_bytes()
    budget_failure_bytes()
    validate_budget_change()
    validate_upstream()
    paths.update(failed_candidate_bytes())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'tools').rglob('*.py')
                 if '__pycache__' not in p.parts)
    for pattern in ('test_a116*.py', 'test_signed_support*.py', 'test_fde_typed_support.py'):
        paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'tests').glob(pattern))
    return paths


def d30_lineage():
    return {'authority': 'SOURCE_IDENTITY_ONLY', 'release_approval': False,
            'base_head': D30_BASE_HEAD, 'base_tree': D30_BASE_TREE,
            'previous_freeze_sha256': D30_PREVIOUS_FREEZE_SHA256,
            'previous_migration_sha256': D30_PREVIOUS_MIGRATION_SHA256,
            'descriptor_sha256': D30_DESCRIPTOR_SHA256}


def d30_manifest(root=ROOT):
    root = Path(root).resolve()
    raw = local(root, D30_DESCRIPTOR).read_bytes()
    require(type(D30_DESCRIPTOR_SHA256) is str and len(D30_DESCRIPTOR_SHA256) == 64
            and sha256(raw).hexdigest() == D30_DESCRIPTOR_SHA256,
            'Unapproved or unmaterialized D30 descriptor')
    value = json.loads(raw)
    fields = {'schema', 'authority', 'release_approval', 'semantic_license', 'base_head', 'base_tree',
              'previous_dependencies', 'previous_migration', 'source_archive', 'current_files',
              'added_files', 'self_pinned_by_current_freeze'}
    require(type(value) is dict and set(value) == fields
            and value['schema'] == 'nabt.d30-source-registration-migration.v10'
            and value['authority'] == 'SOURCE_IDENTITY_ONLY'
            and value['release_approval'] is False and value['semantic_license'] is False
            and value['base_head'] == D30_BASE_HEAD and value['base_tree'] == D30_BASE_TREE,
            'D30 descriptor authority or lineage differs')
    require(set(value['source_archive']) == {'path', 'bytes', 'sha256', 'files'}
            and value['source_archive']['path'] == D30_ARCHIVE
            and set(value['source_archive']['files']) == D30_SOURCE_PATHS
            and set(value['current_files']) == D30_SOURCE_PATHS - D30_SELF_PATHS
            and set(value['added_files']) == D30_ADDED_PATHS
            and value['self_pinned_by_current_freeze'] == sorted(D30_SELF_PATHS),
            'D30 closed source inventory differs')
    for name, digest, key in ((D30_PREVIOUS_FREEZE, D30_PREVIOUS_FREEZE_SHA256, 'previous_dependencies'),
                              (D30_PREVIOUS_MIGRATION, D30_PREVIOUS_MIGRATION_SHA256, 'previous_migration')):
        expected = value[key]
        require(set(expected) == {'path', 'bytes', 'sha256'} and expected['path'] == name
                and expected['sha256'] == digest
                and record(local(root, name).read_bytes()) == {k: expected[k] for k in ('bytes', 'sha256')},
                'D30 historical freeze or migration changed')
    return value


def _d30_archive_rows(raw, expected):
    """Closed regular-file archive parser; no extraction, execution, or mutable cache."""
    require(type(expected) is dict and set(expected) == D30_SOURCE_PATHS,
            'D30 predecessor expected inventory differs')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
        members = archive.getmembers()
        require(len(members) == len(expected) and {m.name for m in members} == set(expected)
                and all(m.isfile() and not m.linkname for m in members),
                'D30 predecessor archive inventory differs')
        rows = {m.name: archive.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == expected[name], 'D30 archived source changed: ' + name)
    return rows


def d30_source_bytes(root=ROOT):
    root = Path(root).resolve(); value = d30_manifest(root)['source_archive']
    raw = local(root, D30_ARCHIVE).read_bytes()
    require(record(raw) == {k: value[k] for k in ('bytes', 'sha256')}, 'D30 predecessor archive changed')
    return _d30_archive_rows(raw, value['files'])


def d30_predecessor_bytes(name, raw, root=ROOT):
    require(type(raw) is bytes, 'D30 predecessor input must be bytes')
    if name in PATHS:
        return raw
    # The helper has no older runtime inverse. Its current bytes are bound by v16,
    # avoiding a descriptor-hash cycle; its before-image is available only via
    # the explicitly historical APIs, never this current-source admission API.
    require(name not in D30_SELF_PATHS, 'D30 self-source requires current dependency freeze')
    raw = repair_predecessor_bytes(name, raw, root)
    if name not in D30_SOURCE_PATHS:
        return raw
    value = d30_manifest(root)
    require(record(raw) == value['current_files'][name], 'Unapproved D30 source or rollback: ' + name)
    return d30_source_bytes(root)[name]


def historical_v14_source(root, name):
    if name in D30_SOURCE_PATHS:
        return d30_source_bytes(root)[name]
    return historical_v15_source(root, name)


def retained_v14_bytes(root=ROOT):
    """Rebuild exactly 881 historical rows; identity does not imply qualification."""
    root = Path(root).resolve(); d30_manifest(root)
    freeze = local(root, D30_PREVIOUS_FREEZE).read_bytes()
    frozen = json.loads(freeze)
    expected = {r['path']: {'bytes': r['bytes'], 'sha256': r['sha256']} for r in frozen['files']}
    require(len(expected) == len(frozen['files']) == 881, 'Retained v14 inventory differs')
    before = d30_source_bytes(root); rows = {}
    for name, wanted in expected.items():
        raw = before[name] if name in before else historical_v15_source(root, name)
        require(record(raw) == wanted, 'Retained v14 source differs: ' + name)
        rows[name] = raw
    return rows


def validate_d30_current(root=ROOT):
    root = Path(root).resolve(); value = d30_manifest(root)
    validate_repair_current(root)
    d30_source_bytes(root)
    for section in ('current_files', 'added_files'):
        for name, expected in value[section].items():
            require(record(historical_v15_source(root, name)) == expected,
                    'Unapproved D30 source, addition or rollback: ' + name)
    return value


def a116_import_lineage():
    return {'authority': 'SOURCE_IDENTITY_ONLY', 'release_approval': False,
            'reason': 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES',
            'previous_status': 'CI_FAILED_IMPORT_IDENTITY_ASSERTION',
            'base_head': REPAIR_BASE_HEAD, 'base_tree': REPAIR_BASE_TREE,
            'previous_freeze_sha256': REPAIR_PREVIOUS_FREEZE_SHA256,
            'previous_migration_sha256': REPAIR_PREVIOUS_MIGRATION_SHA256,
            'descriptor_sha256': REPAIR_DESCRIPTOR_SHA256}


def repair_manifest(root=ROOT):
    root = Path(root).resolve()
    raw = local(root, REPAIR_DESCRIPTOR).read_bytes()
    require(sha256(raw).hexdigest() == REPAIR_DESCRIPTOR_SHA256,
            'Unapproved A116 import repair descriptor')
    value = json.loads(raw)
    require(set(value) == {
        'schema', 'authority', 'release_approval', 'semantic_license', 'whole_runtime_refinement',
        'reason', 'previous_status', 'base_head', 'base_tree', 'previous_dependencies',
        'previous_migration', 'source_archive', 'current_files',
        'self_pinned_by_current_freeze', 'failure_records'},
        'A116 import repair descriptor fields differ')
    require(value['schema'] == 'nabt.a116-import-identity-migration.v11'
            and value['authority'] == 'SOURCE_IDENTITY_ONLY'
            and value['release_approval'] is False and value['semantic_license'] is False
            and value['whole_runtime_refinement'] is False
            and value['reason'] == 'IMMUTABLE_IMPORT_COMPARED_TO_SUCCESSOR_BYTES'
            and value['previous_status'] == 'CI_FAILED_IMPORT_IDENTITY_ASSERTION'
            and value['base_head'] == REPAIR_BASE_HEAD and value['base_tree'] == REPAIR_BASE_TREE,
            'A116 import repair authority or lineage differs')
    require(set(value['source_archive']) == {'path', 'bytes', 'sha256', 'files'}
            and value['source_archive']['path'] == REPAIR_ARCHIVE
            and set(value['source_archive']['files']) == REPAIR_SOURCE_PATHS
            and set(value['current_files']) == REPAIR_SOURCE_PATHS - REPAIR_SELF_PATHS
            and value['self_pinned_by_current_freeze'] == sorted(REPAIR_SELF_PATHS)
            and set(value['failure_records']) == REPAIR_FAILURE_PATHS,
            'A116 import repair closed inventory differs')
    for name, digest, field in (
        (REPAIR_PREVIOUS_FREEZE, REPAIR_PREVIOUS_FREEZE_SHA256, 'previous_dependencies'),
        (REPAIR_PREVIOUS_MIGRATION, REPAIR_PREVIOUS_MIGRATION_SHA256, 'previous_migration'),
    ):
        row = value[field]
        require(set(row) == {'path', 'bytes', 'sha256'} and row['path'] == name
                and row['sha256'] == digest
                and record(local(root, name).read_bytes()) == {k: row[k] for k in ('bytes', 'sha256')},
                'A116 import repair historical identity changed')
    return value


def repair_source_bytes(root=ROOT):
    root = Path(root).resolve()
    row = repair_manifest(root)['source_archive']
    raw = local(root, REPAIR_ARCHIVE).read_bytes()
    require(record(raw) == {k: row[k] for k in ('bytes', 'sha256')},
            'A116 import repair before archive changed')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(REPAIR_SOURCE_PATHS)
                and {m.name for m in members} == REPAIR_SOURCE_PATHS
                and all(m.isfile() for m in members),
                'A116 import repair before inventory differs')
        rows = {m.name: saved.extractfile(m).read() for m in members}
    for name, content in rows.items():
        require(record(content) == row['files'][name],
                'A116 import repair archived source changed: ' + name)
    return rows


def repair_predecessor_bytes(name, raw, root=ROOT):
    require(type(raw) is bytes, 'A116 import repair input must be bytes')
    if name not in REPAIR_SOURCE_PATHS:
        return raw
    require(name not in REPAIR_SELF_PATHS, 'A116 repair self-source requires current dependency freeze')
    value = repair_manifest(root)
    require(record(raw) == value['current_files'][name],
            'Unapproved A116 import repair source or rollback: ' + name)
    return repair_source_bytes(root)[name]


def historical_v15_source(root, name):
    """Explicit historical view; not current-source admission."""
    if name in REPAIR_SOURCE_PATHS:
        return repair_source_bytes(root)[name]
    return local(Path(root).resolve(), name).read_bytes()


def retained_v15_bytes(root=ROOT):
    """Restore 909 prior inputs; the failed native-gateway remains failed."""
    root = Path(root).resolve()
    repair_manifest(root)
    frozen = json.loads(local(root, REPAIR_PREVIOUS_FREEZE).read_bytes())
    expected = {r['path']: {'bytes': r['bytes'], 'sha256': r['sha256']} for r in frozen['files']}
    require(len(expected) == len(frozen['files']) == 909, 'Retained v15 inventory differs')
    before = repair_source_bytes(root)
    rows = {}
    for name, wanted in expected.items():
        raw = before[name] if name in before else local(root, name).read_bytes()
        require(record(raw) == wanted, 'Retained v15 source differs: ' + name)
        rows[name] = raw
    return rows


def repair_failure_bytes(root=ROOT):
    root = Path(root).resolve()
    value = repair_manifest(root)
    rows = {}
    for name, wanted in value['failure_records'].items():
        raw = local(root, name).read_bytes()
        require(record(raw) == wanted, 'Retained A116 failure changed: ' + name)
        rows[name] = raw
    prefix = 'evidence/computed_bridge_v1/a116_import_failures_v11/'
    failure = json.loads(rows[prefix + 'failure_record.json'])
    require(failure['schema'] == 'nabt.a116-import-identity-ci-failure.v1'
            and failure['head'] == REPAIR_BASE_HEAD and failure['tree'] == REPAIR_BASE_TREE
            and failure['workflow_run'] == 53209880978 and failure['job_id'] == 164776387796
            and failure['status'] == 'FAILED' and failure['platform_conclusion'] == 'failure'
            and failure['make_exit_code'] == 2
            and failure['release_approval'] is False
            and failure['semantic_authority_promoted'] is False
            and failure['whole_runtime_refinement'] is False
            and (failure['test_invocations'], failure['passed'], failure['skipped'], failure['failures'])
                == (669, 663, 5, 1)
            and failure['raw_log_git_blob'] == 'fd29178db8e882aa63f32c8bf70ff154a296adcd',
            'Historical A116 CI failure cannot become qualification')
    log = rows[prefix + 'native_gateway.log'].decode('utf-8')
    require('FAILED (failures=1)' in log and failure['current_proof_sha256'] in log
            and failure['historical_proof_sha256'] in log,
            'Retained A116 failure log lacks its original assertion')
    return rows


def validate_repair_current(root=ROOT):
    root = Path(root).resolve()
    value = repair_manifest(root)
    repair_source_bytes(root)
    repair_failure_bytes(root)
    for name, expected in value['current_files'].items():
        require(record(local(root, name).read_bytes()) == expected,
                'Unapproved A116 import repair source or rollback: ' + name)
    return value
