"""Exact successor for the native runtime prerequisite; no oracle is relaxed."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile
try:
    from tools import lafz_runtime_migration as successor
except ModuleNotFoundError:
    import lafz_runtime_migration as successor

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "evidence/fde_sufficiency_v0_6"
MIGRATION = DIRECTORY / "runtime_prerequisite_migration_v0_6_1.json"
MIGRATION_SHA256 = "90360e657756a396fa3313e75bff1fee06359cedd2c5cb35a19edbeb5bedc37f"
PREVIOUS_MIGRATION_SHA256 = "f66d6541576723dda590f477cb3b578535de4b7dca63801ed78a05a596496ae3"
PREVIOUS_DEPENDENCIES_SHA256 = "bccecb4681f61e7dfc4249793f9b98d2eb578e28e3e091d37a110254097a8789"
PREVIOUS_WORKFLOW_SHA256 = "e7e47e9d9b5d0652c6a5fd03b6a0d39ef3fa9eecf47750b303b6862c9d4ef9f5"
CURRENT_WORKFLOW_SHA256 = "62c0c9211d4763c8e99bb9084b3faae6f1b34c0513d2ef21e4f91ea81acf2108"
PATHS = frozenset((".github/workflows/ci.yml", "tools/fde_runtime_migration.py",
                   "tools/interpretive_links_regression.py"))
INSERTION = b'''      - name: Install decompressor for the native runtime prerequisite
        run: |
          sudo apt-get update
          sudo apt-get install --no-install-recommends -y zstd
      - name: Install hash-verified Lean 4.34.1
        env:
          GITHUB_TOKEN: ${{ github.token }}
        run: python tools/bootstrap_lean.py --destination "${{ runner.temp }}/nabt-tools"
      - name: Build the linguistic truth owner required by runtime discovery
        run: |
          "${{ runner.temp }}/nabt-tools/lean-4.34.1-linux/bin/lake" --dir formal build linguisticTruth
          test -x formal/.lake/build/bin/linguisticTruth
'''


def require(value, message):
    if not value:
        raise ValueError(message)


def record(raw):
    return {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def manifest():
    raw = MIGRATION.read_bytes()
    require(sha256(raw).hexdigest() == MIGRATION_SHA256, "Unapproved prerequisite migration")
    value = json.loads(raw)
    require(value["schema"] == "nabt.ci-native-prerequisite-migration.v1"
            and value["previous_migration_sha256"] == PREVIOUS_MIGRATION_SHA256
            and value["previous_dependency_freeze_sha256"] == PREVIOUS_DEPENDENCIES_SHA256
            and value["phase"] == "EXPOSED_REGRESSION_NOT_A_NEW_BLIND_EXPERIMENT",
            "Unapproved prerequisite migration lineage")
    require(len(value["files"]) == len(PATHS) and {r["path"] for r in value["files"]} == PATHS,
            "Prerequisite migration inventory differs")
    require(sha256((DIRECTORY / "runtime_migration_v0_6.json").read_bytes()).hexdigest()
            == PREVIOUS_MIGRATION_SHA256, "Previous source migration changed")
    require(sha256((DIRECTORY / "oracle_dependency_freeze_v5.json").read_bytes()).hexdigest()
            == PREVIOUS_DEPENDENCIES_SHA256, "Previous dependency freeze changed")
    return value


def historical_bytes(value=None):
    value = manifest() if value is None else value
    archive = DIRECTORY / value["archive_filename"]
    require(archive.name == "runtime_prerequisite_before_v0_6_1.tar.gz"
            and sha256(archive.read_bytes()).hexdigest() == value["archive_sha256"],
            "Prerequisite predecessor archive changed")
    with tarfile.open(archive, "r:gz") as saved:
        members = saved.getmembers()
        require(len(members) == len(PATHS) and {m.name for m in members} == PATHS
                and all(m.isfile() for m in members), "Prerequisite predecessor inventory differs")
        result = {m.name: saved.extractfile(m).read() for m in members}
    for row in value["files"]:
        require(record(result[row["path"]]) == row["before"], "Prerequisite predecessor source changed")
    return result


def _restore_predecessor_workflow(raw):
    """Invert an exact historical v6 workflow, never grant current admission."""
    require(sha256(raw).hexdigest() == CURRENT_WORKFLOW_SHA256,
            "Unapproved prerequisite workflow or rollback")
    require(raw.count(INSERTION) == 1, "Expected one exact native prerequisite insertion")
    previous = raw.replace(INSERTION, b"", 1)
    require(sha256(previous).hexdigest() == PREVIOUS_WORKFLOW_SHA256,
            "Native prerequisite changed historical workflow bytes")
    return previous


def restore_workflow(raw):
    """Accept only the installed successor, rejecting edits and rollback."""
    return _restore_predecessor_workflow(successor.restore_workflow(raw))


def normalize_workflow(raw):
    # Old budget/selector inverses feed archived, pre-FDE workflows back through
    # the original adapter. They remain historical inputs, never current grants.
    if b"NABT_FREEZE_VERSION: lafz_binary_bridge_v2" in raw:
        return restore_workflow(raw)
    if (b"NABT_FREEZE_VERSION: fde_sufficiency_v0_6" in raw
            or b"native runtime prerequisite" in raw):
        return _restore_predecessor_workflow(raw)
    return raw


def predecessor_bytes(name, raw):
    raw = successor.predecessor_bytes(name, raw)
    if name not in PATHS:
        return raw
    value = manifest()
    row = next(r for r in value["files"] if r["path"] == name)
    require(record(raw) == row["after"], "Unapproved prerequisite source or rollback: " + name)
    previous = historical_bytes(value)[name]
    if name == ".github/workflows/ci.yml":
        require(_restore_predecessor_workflow(raw) == previous, "Prerequisite workflow inverse differs")
    return previous


def previous_file_row(path):
    path = Path(path)
    name = path.relative_to(ROOT).as_posix()
    return {"path": name, **record(predecessor_bytes(name, path.read_bytes()))}


def validate(root=ROOT):
    root = Path(root).resolve()
    value = manifest()
    historical_bytes(value)
    for row in value["files"]:
        path = root / row["path"]
        require(not path.is_symlink() and path.resolve().is_relative_to(root),
                "Prerequisite source leaves repository")
        predecessor_bytes(row["path"], path.read_bytes())
    return value


def dependency_paths():
    value = manifest()
    return PATHS | {
        "tools/ci_prerequisite_migration.py", "tests/test_ci_prerequisite_migration.py",
        "docs/CI_NATIVE_PREREQUISITE_MIGRATION_AR.md",
        str(MIGRATION.relative_to(ROOT)),
        str((DIRECTORY / value["archive_filename"]).relative_to(ROOT)),
        "evidence/fde_sufficiency_v0_6/oracle_dependency_freeze_v5.json",
    }
