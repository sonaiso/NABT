"""Exact operational budget successor; no runtime or acceptance condition changes."""
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import tarfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "evidence/lafz_binary_bridge_v2"
MIGRATION = DIRECTORY / "ci_budget_migration_v3.json"
MIGRATION_SHA256 = "26ec21f3415bb4f5114afce0df3c8d0a54bf7d7b45e39672bbe039789adf7ce5"
PREVIOUS_DEPENDENCIES = "evidence/lafz_binary_bridge_v2/oracle_dependency_freeze_v7.json"
PREVIOUS_DEPENDENCIES_SHA256 = "4f4bd1b2139a9918ba8b169ce2c3c3231abb673597ce4ffa766de29c8182d548"
RUNTIME = "evidence/lafz_binary_bridge_v2/code_freeze_v2.json"
RUNTIME_SHA256 = "7f22ae6480a14ed86719bea476851bd58a42200d31c312bf9244de30d467a8d3"
PATHS = frozenset((
    ".github/workflows/ci.yml",
    ".github/workflows/io-gateway.yml",
    "tools/lafz_runtime_migration.py",
    "tools/interpretive_links_regression.py",
    "tests/test_lafz_runtime_migration.py",
    "tests/test_ci_runtime_extension.py",
    "tests/test_ci_prerequisite_migration.py",
    "tests/test_fde_runtime_migration.py",
))
WORKFLOW = ".github/workflows/ci.yml"
NATIVE_WORKFLOW = ".github/workflows/io-gateway.yml"
BEFORE_NATIVE = b"    timeout-minutes: 75\n"
AFTER_NATIVE = b"    # PR176 gateway exhausted 75m; the measured remaining tail was 5m38s.\n    timeout-minutes: ${{ matrix.suite == 'gateway' && 90 || 75 }}\n"
BEFORE_BUDGET = b"    # Full test discovery and the independent replays share this job budget.\n    timeout-minutes: 60\n"
AFTER_BUDGET = b"    # Full test discovery and the independent replays share this job budget.\n    # PR176 runtime exceeded 60m; retained full replay tails measured 401-453s.\n    timeout-minutes: 90\n"


def require(value, message):
    if not value:
        raise ValueError(message)


def record(raw):
    return {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def local(root, name):
    require(type(name) is str and bool(name) and "\\" not in name, "Invalid budget successor path")
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name and ".." not in path.parts,
            "Invalid budget successor path")
    result = root / name
    require(result.resolve() == result and result.is_file(),
            "Missing or symlink budget successor input: " + name)
    return result


def manifest():
    raw = MIGRATION.read_bytes()
    require(sha256(raw).hexdigest() == MIGRATION_SHA256, "Unapproved CI budget migration")
    value = json.loads(raw)
    require(value["schema"] == "nabt.ci-budget-source-migration.v3"
            and value["previous_dependency_freeze_sha256"] == PREVIOUS_DEPENDENCIES_SHA256
            and value["runtime_freeze_sha256"] == RUNTIME_SHA256
            and value["runtime_timeout_minutes"] == {"before": 60, "after": 90}
            and value["phase"] == "EXPOSED_REGRESSION_NOT_A_NEW_BLIND_EXPERIMENT",
            "Unapproved CI budget lineage")
    require(len(value["files"]) == len(PATHS) and {r["path"] for r in value["files"]} == PATHS,
            "Budget migration inventory differs")
    return value


@lru_cache(maxsize=4)
def _archive_rows(raw, manifest_raw):
    value = json.loads(manifest_raw)
    wanted = {r["path"]: r["before"] for r in value["files"]}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as saved:
        members = saved.getmembers()
        require(len(members) == len(PATHS) and {m.name for m in members} == PATHS
                and all(m.isfile() for m in members), "Budget predecessor archive inventory differs")
        rows = tuple((m.name, saved.extractfile(m).read()) for m in members)
    for name, content in rows:
        require(record(content) == wanted[name], "Budget archived predecessor differs: " + name)
    return rows


def historical_bytes(value=None):
    value = manifest() if value is None else value
    require(value == manifest(), "Unapproved budget archive descriptor")
    require(value["archive_filename"] == "ci_budget_before_v3.tar.gz", "Unexpected budget archive")
    raw = local(DIRECTORY, value["archive_filename"]).read_bytes()
    require(sha256(raw).hexdigest() == value["archive_sha256"], "Budget predecessor archive changed")
    return dict(_archive_rows(raw, json.dumps(value, sort_keys=True).encode()))


def predecessor_bytes(name, raw):
    require(type(raw) is bytes, "Budget predecessor input must be bytes")
    # Invert the exact current bridge before this owner's unchanged v3 inverse.
    # This must precede the PATHS test: its selector/helper changes are not all v3 paths.
    try:
        from tools import computed_bridge_successor
    except ModuleNotFoundError:
        import computed_bridge_successor
    raw = computed_bridge_successor.predecessor_bytes(name, raw)
    if name not in PATHS:
        return raw
    value = manifest()
    row = next(r for r in value["files"] if r["path"] == name)
    require(record(raw) == row["after"], "Unapproved budget successor source or rollback: " + name)
    previous = historical_bytes(value)[name]
    if name == WORKFLOW:
        require(previous.count(BEFORE_BUDGET) == 1
                and previous.replace(BEFORE_BUDGET, AFTER_BUDGET, 1) == raw,
                "Budget transition may only increase runtime timeout and document its measured cause")
    if name == NATIVE_WORKFLOW:
        require(previous.count(BEFORE_NATIVE) == 1
                and previous.replace(BEFORE_NATIVE, AFTER_NATIVE, 1) == raw,
                "Native transition may only increase gateway budget and document its measured cause")
    return previous


def previous_file_row(path):
    path = Path(path)
    name = path.relative_to(ROOT).as_posix()
    return {"path": name, **record(predecessor_bytes(name, path.read_bytes()))}


def validate(root=ROOT):
    root = Path(root).resolve()
    value = manifest()
    historical_bytes(value)
    require(sha256(local(root, PREVIOUS_DEPENDENCIES).read_bytes()).hexdigest()
            == PREVIOUS_DEPENDENCIES_SHA256, "Previous v7 dependency freeze changed")
    require(sha256(local(root, RUNTIME).read_bytes()).hexdigest()
            == RUNTIME_SHA256, "Runtime freeze changed during budget transition")
    for row in value["files"]:
        predecessor_bytes(row["path"], local(root, row["path"]).read_bytes())
    return value


def dependency_paths():
    return PATHS | {
        "tools/ci_budget_successor.py", "tests/test_ci_budget_successor.py",
        "evidence/lafz_binary_bridge_v2/ci_budget_migration_v3.json",
        "evidence/lafz_binary_bridge_v2/ci_budget_before_v3.tar.gz",
        PREVIOUS_DEPENDENCIES,
    }

