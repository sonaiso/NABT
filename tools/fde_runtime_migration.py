"""Exact, versioned source migration for the current FDE runtime freeze.

This is an exposed regression migration. It preserves earlier source bytes and
permits only the explicitly pinned edits, never caller-recomputed approval.
"""
from hashlib import sha256
import json
from pathlib import Path
import tarfile
try:
    from tools import ci_prerequisite_migration as prerequisite
except ModuleNotFoundError:
    import ci_prerequisite_migration as prerequisite

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "evidence/fde_sufficiency_v0_6/runtime_migration_v0_6.json"
MIGRATION_SHA256 = "f66d6541576723dda590f477cb3b578535de4b7dca63801ed78a05a596496ae3"
PREVIOUS_DEPENDENCIES_SHA256 = "882b10ae74aa5af0dd7fcaa62499521a783fbad9f72f07fae388e5ccd5a0cff7"
PREVIOUS_WORKFLOW_SHA256 = "8cd3b1ed114978beaf5e797269c430181418f3789d3876f716620254529f651d"
OLD_PATH = b"  NABT_CODE_FREEZE: evidence/interpretive_links_v1/code_freeze_v1.json\n"
NEW_PATH = b"  NABT_CODE_FREEZE: evidence/fde_sufficiency_v0_6/code_freeze_v0_6.json\n"
OLD_VERSION = b"  NABT_FREEZE_VERSION: interpretive_links_v1\n"
NEW_VERSION = b"  NABT_FREEZE_VERSION: fde_sufficiency_v0_6\n"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def restore_workflow(raw):
    """Undo only the two current selectors; then require all v4 bytes exactly."""
    raw = prerequisite.normalize_workflow(raw)
    if NEW_PATH not in raw and NEW_VERSION not in raw:
        return raw
    require(raw.count(NEW_PATH) == raw.count(NEW_VERSION) == 1,
            "Runtime selector migration requires both exact selectors once")
    restored = raw.replace(NEW_PATH, OLD_PATH, 1).replace(NEW_VERSION, OLD_VERSION, 1)
    require(sha256(restored).hexdigest() == PREVIOUS_WORKFLOW_SHA256,
            "Runtime selector migration changed historical workflow commands or guards")
    return restored


def _record(raw):
    return {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def _manifest():
    raw = MIGRATION.read_bytes()
    require(sha256(raw).hexdigest() == MIGRATION_SHA256, "Unapproved runtime source migration")
    value = json.loads(raw)
    require(value["schema"] == "nabt.fde-runtime-source-migration.v1"
            and value["previous_dependency_freeze_sha256"] == PREVIOUS_DEPENDENCIES_SHA256,
            "Unapproved runtime migration lineage")
    return value


def _historical_bytes(value):
    archive = MIGRATION.parent / value["archive_filename"]
    require(sha256(archive.read_bytes()).hexdigest() == value["archive_sha256"],
            "Historical migration source archive changed")
    wanted = {row["path"]: row for row in value["files"]}
    require(len(wanted) == len(value["files"]), "Repeated runtime migration path")
    with tarfile.open(archive, "r:gz") as saved:
        members = saved.getmembers()
        require(len(members) == len(wanted) and {m.name for m in members} == set(wanted)
                and all(m.isfile() for m in members), "Historical migration inventory differs")
        result = {member.name: saved.extractfile(member).read() for member in members}
    for name, raw in result.items():
        require(_record(raw) == wanted[name]["before"], "Historical migration source differs: " + name)
    return result


def validate_migration(root=ROOT):
    value = _manifest()
    prerequisite.validate(root)
    before = _historical_bytes(value)
    root = Path(root).resolve()
    for row in value["files"]:
        path = (root / row["path"]).resolve()
        require(path.is_relative_to(root) and not Path(row["path"]).is_absolute(),
                "Runtime migration path leaves repository")
        raw = prerequisite.predecessor_bytes(row["path"], path.read_bytes())
        require(_record(raw) == row["after"], "Unapproved migrated source: " + row["path"])
    require(restore_workflow((root / ".github/workflows/ci.yml").read_bytes())
            == before[".github/workflows/ci.yml"], "Workflow inverse differs from historical bytes")
    require((root / "Makefile").read_bytes() == before["Makefile"], "Historical Makefile changed")
    return value


def previous_file_row(path):
    """Recover a v4 row only after validating this exact current file revision."""
    path = Path(path)
    name = str(path.relative_to(ROOT))
    value = _manifest()
    row = next((r for r in value["files"] if r["path"] == name), None)
    raw = prerequisite.predecessor_bytes(name, path.read_bytes())
    if row is None:
        return {"path": name, **_record(raw)}
    require(_record(raw) == row["after"], "Unapproved migrated source: " + name)
    return {"path": name, **_record(_historical_bytes(value)[name])}


def dependency_paths():
    value = _manifest()
    return prerequisite.dependency_paths() | {row["path"] for row in value["files"]} | {
        "tools/fde_runtime_migration.py", "tests/test_fde_runtime_migration.py",
        "integrations/current_runtime_freeze.mk",
        str(MIGRATION.relative_to(ROOT)),
        str((MIGRATION.parent / value["archive_filename"]).relative_to(ROOT)),
        "evidence/fde_sufficiency_v0_6/regression_policy_v0_6.json",
    }
