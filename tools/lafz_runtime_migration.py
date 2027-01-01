"""Exact lafz successor; historical oracle grants and source bytes are immutable.

Only the code-owned finite before/after inventory can be inverted. This is a
runtime identity migration, not linguistic evidence or a release approval.
"""
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import tarfile
try:
    from tools import ci_budget_successor as budget_successor
except ModuleNotFoundError:
    import ci_budget_successor as budget_successor

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'evidence/lafz_binary_bridge_v2'
MIGRATION = DIRECTORY / 'runtime_migration_v2.json'
MIGRATION_SHA256 = '6be8cdcc7904319c83400a227825e4040a48be9cde592fd08bbb528b04cfeea1'
PREVIOUS_DEPENDENCIES = 'evidence/fde_sufficiency_v0_6/oracle_dependency_freeze_v6.json'
PREVIOUS_DEPENDENCIES_SHA256 = '53fc3f48cdf198c0952055d60c352005954d89671a3bcfda20d9bcb34ccf8ff6'
RUNTIME = 'evidence/lafz_binary_bridge_v2/code_freeze_v2.json'
RUNTIME_SHA256 = '7f22ae6480a14ed86719bea476851bd58a42200d31c312bf9244de30d467a8d3'
POLICY = 'evidence/lafz_binary_bridge_v2/regression_policy_v2.json'
POLICY_SHA256 = '29ac9ddb9676a8063cc598204414063e0e06fcdaf3a5382be8a9385c68b616b8'
PATHS = frozenset(('.github/workflows/ci.yml', 'GNUmakefile', 'integrations/current_proof_references.mk', 'integrations/current_runtime_freeze.mk', 'tests/test_arabic_coverage_package_verifier.py', 'tests/test_arabic_evaluation.py', 'tests/test_fde_runtime_migration.py', 'tests/test_rational_inquiry_freeze.py', 'tests/test_recursive_source_bridge.py', 'tools/arabic_completion_v6_gate.py', 'tools/arabic_coverage_postreview_v7.py', 'tools/arabic_syntax_evaluation.py', 'tools/ci_prerequisite_migration.py', 'tools/construction_evaluation.py', 'tools/discourse_evaluation.py', 'tools/governor_evaluation.py', 'tools/inflection_cli_evaluation.py', 'tools/inflection_evaluation.py', 'tools/interpretive_links_regression.py', 'tools/morphology_evaluation.py', 'tools/verify_construction_package.py', 'tools/word_evaluation.py'))
WORKFLOW = '.github/workflows/ci.yml'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def record(raw):
    return {'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}


def local(root, name):
    require(type(name) is str and bool(name) and '\\' not in name, 'Invalid successor path')
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name and '..' not in path.parts,
            'Invalid successor path')
    result = root / name
    require(result.resolve() == result and result.is_file(), 'Missing or symlink successor input: ' + name)
    return result


def manifest():
    raw = MIGRATION.read_bytes()
    require(sha256(raw).hexdigest() == MIGRATION_SHA256, 'Unapproved lafz migration')
    value = json.loads(raw)
    require(value['schema'] == 'nabt.lafz-runtime-source-migration.v2'
            and value['previous_dependency_freeze_sha256'] == PREVIOUS_DEPENDENCIES_SHA256
            and value['runtime_freeze_sha256'] == RUNTIME_SHA256
            and value['policy_sha256'] == POLICY_SHA256
            and value['phase'] == 'EXPOSED_REGRESSION_NOT_A_NEW_BLIND_EXPERIMENT',
            'Unapproved lafz migration lineage')
    require(len(value['files']) == len(PATHS) and {r['path'] for r in value['files']} == PATHS,
            'Lafz migration inventory differs')
    return value


@lru_cache(maxsize=4)
def _archive_rows(raw, manifest_raw):
    # Cache immutable bytes only, keyed by all checked inputs. The files are
    # freshly read and hashed before reaching this function on every call.
    value = json.loads(manifest_raw)
    wanted = {r['path']: r['before'] for r in value['files']}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as saved:
        members = saved.getmembers()
        require(len(members) == len(PATHS) and {m.name for m in members} == PATHS
                and all(m.isfile() for m in members), 'Lafz predecessor archive inventory differs')
        result = tuple((m.name, saved.extractfile(m).read()) for m in members)
    for name, content in result:
        require(record(content) == wanted[name], 'Lafz archived predecessor differs: ' + name)
    return result


def historical_bytes(value=None):
    value = manifest() if value is None else value
    # A supplied value is only a convenience, never an alternative authority.
    require(value == manifest(), 'Unapproved lafz archive descriptor')
    require(value['archive_filename'] == 'runtime_migration_before_v2.tar.gz',
            'Unexpected lafz predecessor archive')
    raw = local(DIRECTORY, value['archive_filename']).read_bytes()
    require(sha256(raw).hexdigest() == value['archive_sha256'], 'Lafz predecessor archive changed')
    return dict(_archive_rows(raw, json.dumps(value, sort_keys=True).encode()))


def predecessor_bytes(name, raw):
    """Invert a current source only after matching its exact successor bytes.

    Unknown paths are unchanged, not approved; their owning historical checker
    remains responsible for its own equality. Listed paths reject rollbacks.
    """
    require(type(raw) is bytes, 'Lafz predecessor input must be bytes')
    raw = budget_successor.predecessor_bytes(name, raw)
    if name not in PATHS:
        return raw
    value = manifest()
    row = next(r for r in value['files'] if r['path'] == name)
    require(record(raw) == row['after'], 'Unapproved lafz successor source or rollback: ' + name)
    return historical_bytes(value)[name]


def previous_file_row(path):
    path = Path(path)
    name = path.relative_to(ROOT).as_posix()
    return {'path': name, **record(predecessor_bytes(name, path.read_bytes()))}


def restore_workflow(raw):
    """Accept current workflow only; return the exact prior v6 workflow."""
    return predecessor_bytes(WORKFLOW, raw)


def validate(root=ROOT):
    root = Path(root).resolve()
    budget_successor.validate(root)
    value = manifest()
    historical_bytes(value)
    for row in value['files']:
        predecessor_bytes(row['path'], local(root, row['path']).read_bytes())
    for name, expected in value['assets'].items():
        require(record(local(root, name).read_bytes()) == expected, 'Lafz migration asset changed: ' + name)
    runtime = json.loads(local(root, RUNTIME).read_bytes())
    rows = runtime['files']
    require(len(rows) == 111 and len({r['path'] for r in rows}) == 111, 'Lafz runtime inventory count differs')
    actual = {'pyproject.toml'} | {p.relative_to(root).as_posix() for p in (root / 'src').rglob('*')
        if p.is_file() and p.suffix in {'.py', '.json', '.txt'} and '__pycache__' not in p.parts
        and not any(part.endswith(('.egg-info', '.dist-info')) for part in p.parts)}
    require(actual == {r['path'] for r in rows}, 'Lafz runtime inventory is not exact')
    for row in rows:
        require({'path': row['path'], **record(local(root, row['path']).read_bytes())} == row,
                'Lafz runtime source changed: ' + row['path'])
    return value


def dependency_paths():
    value = manifest()
    return PATHS | set(value['assets']) | {
        'tools/lafz_runtime_migration.py', 'tests/test_lafz_runtime_migration.py',
        'evidence/lafz_binary_bridge_v2/runtime_migration_v2.json',
        'evidence/lafz_binary_bridge_v2/runtime_migration_before_v2.tar.gz',
    }
