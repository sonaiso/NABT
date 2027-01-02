#!/usr/bin/env python3
"""Inspect one pinned GitHub artifact as data; never execute its contents."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import resource
import shutil
import stat
import subprocess
import sys
import zipfile

REPOSITORY = "sonaiso/NABT"
ARTIFACT_ID = 18433049764
RUN_ID = 53218252857
PRODUCT_HEAD = "ce65a337b333486db427ace3bef9a1866658c917"
PRODUCT_TREE = "411112c11f44a83dcf90c4cf64c4582664a0cfd5"
ZIP_BYTES = 3534919
ZIP_SHA256 = "2649dc613998f12e3218b2a87bf7259fa7a16663127b5956a5912cff8ac4a5cf"
MAX_MEMBERS = 128
MAX_TOTAL = 256 * 1024 * 1024
MAX_MEMBER = 64 * 1024 * 1024
MAX_JSON = 32 * 1024 * 1024
MAX_DISPLAY = 8 * 1024 * 1024
BLOCK = 64 * 1024
SPECS = {
    "licensed-inference-benchmark.json": {
        "schema": "nabt.licensed-inference.independent-result.v1",
        "gold": "4aae6aa0054d42820626f72fa5194d16902544e86629d1a57f69b52a971707af",
        "ids": ["L%02d" % n for n in range(1, 33)] + ["A%02d" % n for n in range(1, 7)],
        "required": ["L26"],
        "observed_key": "observed",
        "summary_count": "cases",
    },
    "linguistic-truth-benchmark.json": {
        "schema": "nabt.linguistic-truth.benchmark-result.v1",
        "gold": "8d980b7ae2611e9a8157db17a8218c7a9305d4ec6c59b06a85f84c9ede6bf86a",
        "ids": (["M%02d" % n for n in range(1, 11)] +
                ["H%02d" % n for n in range(1, 7)] +
                ["N%02d" % n for n in range(1, 7)] +
                ["A%02d" % n for n in range(1, 7)] +
                ["B%02d" % n for n in range(1, 7)] +
                ["S403", "S446", "S447", "S482", "S491", "S902"] +
                ["T%02d" % n for n in range(1, 5)]),
        "required": ["M07", "M08", "M10", "H06", "N01", "N02", "N03", "N04", "N05", "N06"],
        "observed_key": "observation",
        "summary_count": "total_cases",
    },
}
RAW_FIELDS = (
    "status", "reason", "parse_status", "parse_reason", "verified", "native_checked",
    "closures_checked", "all_readings_complete", "readings", "closure_records",
    "authority", "world_truth_established", "all_arabic_complete", "native_result",
    "intended_sense_acquired", "unclassified_spans", "acquired_premises", "context",
    "source", "query", "binding", "authority_origin", "boundary_rejection",
)
OCCURRENCE_FIELDS = (
    "occurrence_id", "frame", "expression", "span", "selected_sense_ids",
    "excluded_sense_ids", "certified_sense_ids", "signed_conflict",
    "classification_status", "formal_guard_decided", "native_checked", "reason",
    "native_request", "native_result",
)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def encoded(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")

def file_identity(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(BLOCK), b""):
            h.update(block)
    return {"bytes": path.stat().st_size, "sha256": h.hexdigest()}

def save(path, value):
    with path.open("xb") as stream:
        stream.write(encoded(value))

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON object key")
        result[key] = value
    return result

def load_json(raw):
    def invalid_constant(value):
        raise ValueError("Nonfinite JSON constant")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=invalid_constant)

def gh_get(gh, endpoint, path, maximum, env, operations):
    command = [str(gh), "api", "--hostname", "github.com", "--method", "GET", endpoint]
    row = {"endpoint": endpoint, "maximum_bytes": maximum, "status": "STARTED"}
    operations.append(row)
    def cap_file():
        resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, maximum))
    with path.open("xb") as stream:
        try:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.DEVNULL,
                                    env=env, timeout=180, check=False, preexec_fn=cap_file)
            row["exit_code"] = result.returncode
            row["status"] = "RETURNED"
        except subprocess.TimeoutExpired:
            row["status"] = "TIMEOUT"
            raise ValueError("GitHub read timed out; no retry performed") from None
        finally:
            stream.flush()
            row["downloaded"] = file_identity(path)
    require(row["exit_code"] == 0, "GitHub read failed; stderr suppressed to protect redirect URLs")
    require(path.stat().st_size <= maximum, "GitHub response exceeded byte limit")

def present_fields(value, keys):
    require(isinstance(value, dict), "Expected a JSON object for field projection")
    return {"present": [k for k in keys if k in value],
            "missing": [k for k in keys if k not in value],
            "values": {k: value[k] for k in keys if k in value},
            "other_keys": sorted(set(value) - set(keys))}

def project_row(row, observed_key):
    view = {"row_keys": sorted(row), "full_row_sha256": digest(encoded(row)),
            "full_row_canonical_bytes": len(encoded(row)),
            "fields": present_fields(row, ("id", "family", "mode", "executed", "outcome",
                                           "checks", "input_unchanged", "error"))}
    if observed_key in row:
        observation = row[observed_key]
        require(isinstance(observation, dict), "Observation is not an object")
        view[observed_key] = {k: v for k, v in observation.items() if k != "occurrences"}
        if "occurrences" in observation:
            require(isinstance(observation["occurrences"], list), "Occurrences is not a list")
            view[observed_key]["occurrences"] = [
                {k: v for k, v in occurrence.items() if k != "raw"}
                for occurrence in observation["occurrences"]
            ]
            view["observation_raw_omission"] = "Duplicate raw occurrence omitted from display only; full row retained."
    else:
        view["missing_observation"] = observed_key
    if "raw_result" in row:
        raw = row["raw_result"]
        view["raw_result"] = present_fields(raw, RAW_FIELDS)
        if "occurrences" in raw:
            require(isinstance(raw["occurrences"], list), "Raw occurrences is not a list")
            view["raw_occurrences"] = [present_fields(v, OCCURRENCE_FIELDS) for v in raw["occurrences"]]
        else:
            view["raw_occurrences_missing"] = True
    else:
        view["raw_result_missing"] = True
    if "scenario" in row:
        view["scenario"] = row["scenario"]
    return view

def inspect_report(name, raw, spec):
    value = load_json(raw)
    require(isinstance(value, dict), "Benchmark report is not an object")
    require(value.get("schema") == spec["schema"], "Unexpected benchmark schema")
    require(value.get("gold_sha256") == spec["gold"], "Unexpected frozen gold identity")
    rows = value.get("rows")
    require(isinstance(rows, list) and len(rows) == len(spec["ids"]), "Wrong benchmark denominator")
    ids = [row.get("id") if isinstance(row, dict) else None for row in rows]
    require(all(isinstance(i, str) for i in ids), "Invalid row identity")
    require(len(set(ids)) == len(ids) and set(ids) == set(spec["ids"]), "Missing or duplicate benchmark rows")
    for row in rows:
        require(type(row.get("executed")) is bool, "Executed flag must be Boolean")
        require(row.get("outcome") in ("PASS", "FAIL", "UNMEASURED"), "Unknown row outcome")
        checks = row.get("checks")
        require(isinstance(checks, list) and checks, "Missing case checks")
        for check in checks:
            require(isinstance(check, dict) and {"name", "outcome", "actual", "expected"} <= set(check),
                    "Incomplete actual/expected check")
            require(check["outcome"] in ("PASS", "FAIL", "UNMEASURED"), "Unknown check outcome")
        statuses = {c["outcome"] for c in checks}
        computed = "FAIL" if "FAIL" in statuses else "UNMEASURED" if "UNMEASURED" in statuses else "PASS"
        require(row["outcome"] == computed, "Row outcome disagrees with its recorded checks")
    counts = Counter(row["outcome"] for row in rows)
    summary = value.get("summary")
    require(isinstance(summary, dict), "Missing recorded summary")
    require(summary.get(spec["summary_count"]) == len(rows), "Summary denominator mismatch")
    for status, key in (("PASS", "pass"), ("FAIL", "fail"), ("UNMEASURED", "unmeasured")):
        require(summary.get(key) == counts[status], "Summary outcome count mismatch")
    require(summary.get("executed") == sum(row["executed"] for row in rows), "Execution count mismatch")
    selected = [row for row in rows if row["id"] in spec["required"] or row["outcome"] != "PASS"]
    report = {"basename": name, "schema": value["schema"], "gold_sha256": value["gold_sha256"],
              "source_json": {"bytes": len(raw), "sha256": digest(raw)},
              "recorded_scope": value.get("scope"), "summary": summary,
              "contract_gate": value.get("contract_gate"),
              "execution_integrity": value.get("execution_evidence", {}).get("integrity"),
              "all_rows": [{"id": r["id"], "family": r.get("family"), "executed": r["executed"],
                            "outcome": r["outcome"], "sha256": digest(encoded(r))} for r in rows],
              "selected_ids": [r["id"] for r in selected], "required_ids": spec["required"],
              "selected_full_rows": selected,
              "selected_display": [project_row(r, spec["observed_key"]) for r in selected],
              "recorded_counts_verified": {s: counts[s] for s in ("PASS", "FAIL", "UNMEASURED")},
              "interpretation": "Inspection of recorded measurements only; FAIL and UNMEASURED remain so."}
    return report

def inspect_archive(path, out):
    require(file_identity(path) == {"bytes": ZIP_BYTES, "sha256": ZIP_SHA256}, "Raw ZIP identity mismatch")
    entries, targets, seen = [], {}, set()
    declared_total = actual_total = 0
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        require(0 < len(infos) <= MAX_MEMBERS, "ZIP member count limit")
        for item in infos:
            name = item.orig_filename
            require(name == item.filename and "\x00" not in name, "NUL or altered ZIP name")
            require(name and not name.startswith("/") and "\\" not in name and ":" not in name,
                    "Unsafe ZIP member name")
            stripped = name[:-1] if name.endswith("/") else name
            parts = stripped.split("/")
            require(all(p not in ("", ".", "..") for p in parts), "Unsafe ZIP path component")
            require(str(PurePosixPath(stripped)) == stripped and stripped not in seen,
                    "Duplicate or noncanonical ZIP member")
            seen.add(stripped)
            kind = stat.S_IFMT(item.external_attr >> 16)
            require(kind in (0, stat.S_IFREG, stat.S_IFDIR), "Symlink or nonregular ZIP member")
            require(not (item.flag_bits & 1), "Encrypted ZIP member")
            require(item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "Unsupported ZIP compression")
            require(0 <= item.file_size <= MAX_MEMBER, "ZIP member size limit")
            declared_total += item.file_size
            require(declared_total <= MAX_TOTAL, "ZIP total size limit")
            if item.is_dir():
                require(item.file_size == 0, "Nonempty ZIP directory")
            basename = PurePosixPath(name).name
            if not item.is_dir() and basename in SPECS:
                require(basename not in targets, "Ambiguous benchmark basename")
                require(item.file_size <= MAX_JSON, "Benchmark JSON size limit")
                targets[basename] = item
        require(set(targets) == set(SPECS), "Required benchmark JSON is absent")
        raw_reports = {}
        for item in infos:
            h, read, blocks = hashlib.sha256(), 0, []
            wanted = not item.is_dir() and PurePosixPath(item.filename).name in SPECS
            with archive.open(item) as stream:
                while True:
                    block = stream.read(BLOCK)
                    if not block:
                        break
                    read += len(block)
                    actual_total += len(block)
                    require(read <= MAX_MEMBER and actual_total <= MAX_TOTAL, "Expanded ZIP size limit")
                    h.update(block)
                    if wanted:
                        require(read <= MAX_JSON, "Expanded benchmark size limit")
                        blocks.append(block)
            require(read == item.file_size, "ZIP expanded length mismatch")
            entries.append({"name": item.filename, "bytes": read, "compressed_bytes": item.compress_size,
                            "sha256": h.hexdigest(), "mode": oct((item.external_attr >> 16) & 0xffff)})
            if wanted:
                raw_reports[PurePosixPath(item.filename).name] = b"".join(blocks)
        require(actual_total == declared_total, "ZIP total length mismatch")
    save(out / "zip_inventory.json", {"members": entries, "total_uncompressed_bytes": actual_total})
    results = []
    for basename, spec in SPECS.items():
        raw = raw_reports[basename]
        with (out / basename).open("xb") as stream:
            stream.write(raw)
        results.append(inspect_report(basename, raw, spec))
    return entries, actual_total, results

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    require(not out.exists(), "Inspection output must not already exist")
    out.mkdir(parents=True)
    report = {"schema": "nabt.recorded-artifact-inspection.v1", "status": "INCOMPLETE",
              "scope": "Read-only inspection; no benchmark, product code, model training or qualification run.",
              "qualification_granted": False, "repository": REPOSITORY,
              "artifact_id": ARTIFACT_ID, "source_run_id": RUN_ID, "source_event": "push",
              "source_head": PRODUCT_HEAD, "expected_checkout": PRODUCT_HEAD, "source_tree": PRODUCT_TREE,
              "harness_github_sha": os.environ.get("GITHUB_SHA"),
              "harness_run_id": os.environ.get("GITHUB_RUN_ID"),
              "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "operations": []}
    exit_code = 1
    try:
        require(os.environ.get("GH_TOKEN"), "GH_TOKEN must be supplied only through the environment")
        gh = Path(shutil.which("gh") or "").resolve()
        require(gh.is_file(), "GitHub CLI is unavailable")
        env = dict(os.environ)
        for key in ("GH_DEBUG", "DEBUG", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
            env.pop(key, None)
        env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1",
                   GH_NO_EXTENSION_UPDATE_NOTIFIER="1", GH_PAGER="cat")
        report["tools"] = {"python": {"version": sys.version, "path": sys.executable},
                           "gh": {"path": str(gh), **file_identity(gh)},
                           "inspector": file_identity(Path(__file__).resolve())}
        prefix = "repos/" + REPOSITORY + "/actions/"
        meta_path, run_path, zip_path = out / "metadata.json", out / "source_run.json", out / "source.zip"
        gh_get(gh, prefix + "artifacts/" + str(ARTIFACT_ID), meta_path, 1024 * 1024, env, report["operations"])
        metadata = load_json(meta_path.read_bytes())
        require(metadata.get("id") == ARTIFACT_ID and metadata.get("name") == "aligned-acquisition-evidence",
                "Artifact metadata identity mismatch")
        require(metadata.get("size_in_bytes") == ZIP_BYTES and metadata.get("digest") == "sha256:" + ZIP_SHA256,
                "Artifact metadata size or digest mismatch")
        require(metadata.get("expired") is False, "Artifact is expired")
        workflow_run = metadata.get("workflow_run", {})
        require(workflow_run.get("id") == RUN_ID and workflow_run.get("head_sha") == PRODUCT_HEAD,
                "Artifact source run/head mismatch")
        gh_get(gh, prefix + "runs/" + str(RUN_ID), run_path, 1024 * 1024, env, report["operations"])
        run = load_json(run_path.read_bytes())
        require(run.get("id") == RUN_ID and run.get("event") == "push" and run.get("head_sha") == PRODUCT_HEAD,
                "Source workflow run identity mismatch")
        require(run.get("head_commit", {}).get("tree_id") == PRODUCT_TREE, "Source workflow tree mismatch")
        require(run.get("status") == "completed" and run.get("conclusion") == "success",
                "Source workflow terminal metadata changed")
        gh_get(gh, prefix + "artifacts/" + str(ARTIFACT_ID) + "/zip", zip_path, 8 * 1024 * 1024,
               env, report["operations"])
        entries, uncompressed, reports = inspect_archive(zip_path, out)
        report.update(status="INSPECTED_ONLY", zip_identity=file_identity(zip_path),
                      member_count=len(entries), uncompressed_bytes=uncompressed, benchmarks=reports)
        display = []
        for item in reports:
            display.append({"kind": "BENCHMARK_SUMMARY", **{k: item[k] for k in (
                "basename", "schema", "gold_sha256", "source_json", "recorded_scope", "summary",
                "contract_gate", "execution_integrity", "all_rows", "selected_ids",
                "required_ids", "recorded_counts_verified", "interpretation")}})
            for row in item["selected_display"]:
                display.append({"kind": "RECORDED_CASE", "benchmark": item["basename"], "row": row})
        display_bytes = sum(len(encoded(v)) for v in display)
        require(display_bytes <= MAX_DISPLAY, "Complete selected display exceeds limit; full report retained")
        report["display_bytes"] = display_bytes
        for value in display:
            print("INSPECTION_DATA " + encoded(value).decode("ascii").rstrip("\n"), flush=True)
        exit_code = 0
    except Exception as error:
        report["status"] = "INSPECTION_INCOMPLETE"
        report["error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        report["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        report["exit_code"] = exit_code
        try:
            save(out / "inspection_report.json", report)
            identity = file_identity(out / "inspection_report.json")
            print(json.dumps({"inspection_status": report["status"], "qualification_granted": False,
                              "report": identity, "artifact_id": ARTIFACT_ID, "source_run": RUN_ID,
                              "source_head": PRODUCT_HEAD, "exit_code": exit_code,
                              "error": report.get("error")}, sort_keys=True), flush=True)
        except Exception:
            print('{"inspection_status":"FINAL_REPORT_WRITE_FAILED","qualification_granted":false}', flush=True)
            return 2
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main())
