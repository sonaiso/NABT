#!/usr/bin/env python3
"""Inspect one fixed aggregate artifact as data; no product imports or execution."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import resource
import shutil
import signal
import stat
import subprocess
import sys
import time
import zipfile

REPOSITORY = "sonaiso/NABT"
SOURCE_RUN = 53218659597
SOURCE_ATTEMPT = 1
SOURCE_JOB = 164803862033
HARNESS_HEAD = "61df5938e764e819073c5310f5b464f9dad76e28"
PRODUCT_HEAD = "ce65a337b333486db427ace3bef9a1866658c917"
PRODUCT_TREE = "411112c11f44a83dcf90c4cf64c4582664a0cfd5"
ARTIFACT_NAME = "aggregate-ce65a337-53218659597-1"
MONITOR_DIRECTORY = "nabt-aggregate-53218659597-1"
MAX_ZIP = 384 * 1024 * 1024
MAX_TOTAL = 1024 * 1024 * 1024
MAX_MEMBER = 512 * 1024 * 1024
MAX_MEMBERS = 20000
MAX_JSON = 64 * 1024 * 1024
MAX_JSONL_LINE = 8 * 1024 * 1024
MAX_LOG_LINE = 16 * 1024 * 1024
MAX_EVENTS = 100000
MAX_NODES = 2000000
MAX_NOTES = 20000
MAX_REPORT = 128 * 1024 * 1024
MAX_DISPLAY = 2 * 1024 * 1024
MIN_FREE = 1024 * 1024 * 1024
BLOCK = 64 * 1024
WALL_SECONDS = 600
SCHEMA = "nabt.aggregate-artifact-inspection.v1"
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


def limit(condition, message):
    if not condition:
        raise RuntimeError("RESOURCE_LIMIT: " + message)

def budget(out):
    limit(shutil.disk_usage(out).free >= MIN_FREE, "Inspection free-space reserve exhausted")

def alarm_handler(number, frame):
    raise TimeoutError("Inspection wall-time limit; no retry")

def projection(value, names):
    return {"present": [k for k in names if k in value],
            "missing": [k for k in names if k not in value],
            "values": {k: value[k] for k in names if k in value}}

def bounded_record(value):
    raw = encoded(value)
    if len(raw) <= 256 * 1024:
        return {"full": value}
    return {"omitted_from_display": True, "canonical_bytes": len(raw),
            "canonical_sha256": digest(raw), "note": "Full original is retained in source.zip."}

def read_member(archive, item, maximum):
    require(item.file_size <= maximum, "Selected member exceeds read limit")
    with archive.open(item) as stream:
        raw = stream.read(maximum + 1)
    require(len(raw) == item.file_size and len(raw) <= maximum, "Selected member length mismatch")
    return raw

def archive_inventory(archive, out):
    infos = archive.infolist()
    require(0 < len(infos) <= MAX_MEMBERS, "ZIP member count exceeds limit")
    seen, declared, actual, rows = set(), 0, 0, {}
    for item in infos:
        name = item.orig_filename
        require(name == item.filename and "\x00" not in name and name, "Invalid ZIP filename")
        require(not name.startswith("/") and "\\" not in name and ":" not in name, "Unsafe ZIP path")
        clean = name[:-1] if name.endswith("/") else name
        parts = clean.split("/")
        require(all(p not in ("", ".", "..") for p in parts), "Unsafe ZIP path component")
        require(str(PurePosixPath(clean)) == clean and clean not in seen, "Duplicate or noncanonical member")
        seen.add(clean)
        kind = stat.S_IFMT(item.external_attr >> 16)
        require(kind in (0, stat.S_IFREG, stat.S_IFDIR), "Symlink or nonregular ZIP member")
        require(not item.flag_bits & 1, "Encrypted ZIP is unsupported")
        require(item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "Unsupported compression")
        require(0 <= item.file_size <= MAX_MEMBER, "Member size exceeds limit")
        if item.is_dir():
            require(item.file_size == 0, "Nonempty directory")
        declared += item.file_size
        require(declared <= MAX_TOTAL, "Expanded ZIP size exceeds limit")
        budget(out)
        h, size = hashlib.sha256(), 0
        with archive.open(item) as stream:
            while True:
                block = stream.read(BLOCK)
                if not block:
                    break
                h.update(block); size += len(block); actual += len(block)
                require(size <= MAX_MEMBER and actual <= MAX_TOTAL, "Expanded byte budget exceeded")
        require(size == item.file_size, "Expanded member length mismatch")
        rows[name] = {"name": name, "bytes": size, "sha256": h.hexdigest(),
                      "compressed_bytes": item.compress_size,
                      "mode": oct((item.external_attr >> 16) & 0xffff), "directory": item.is_dir()}
    require(actual == declared, "ZIP total mismatch")
    return infos, rows, actual

HEADER = re.compile(r"^(?P<label>test_[^\s(]+|setUpClass|tearDownClass|setUpModule|tearDownModule) \((?P<id>[^()\r\n]+)\)(?P<rest>.*)$")
END = re.compile(r"\.\.\. (?P<status>ok|FAIL|ERROR|skipped(?: .*)?|expected failure|unexpected success)$")
SINGLE_END = re.compile(r"^(?P<status>ok|FAIL|ERROR|skipped(?: .*)?|expected failure|unexpected success)$")
RAN = re.compile(r"^Ran (?P<count>[0-9]+) tests? in (?P<seconds>[0-9.]+)s$")
BATCH_END = re.compile(r"^(OK(?: \(.+\))?|FAILED(?: \(.+\))?)$")
OUTCOMES = {"ok": "PASS", "FAIL": "FAIL", "ERROR": "ERROR",
            "expected failure": "EXPECTED_FAILURE", "unexpected success": "UNEXPECTED_SUCCESS"}

def scan_log(archive, item, out):
    events, batches, anomalies, raw_summaries = [], [], [], []
    pending, batch_events, batch_number, reported = None, [], 1, None
    lines = 0
    def emit(header, match, number, original):
        status_text = match.group("status")
        status = "SKIP" if status_text.startswith("skipped") else OUTCOMES[status_text]
        row = {"batch": batch_number, "kind": header["kind"], "id": header["id"],
               "canonical_id": header["id"].removeprefix("tests."),
               "header_line": header["line"], "terminal_line": number,
               "status": status, "reason": status_text[8:] if status == "SKIP" else None}
        if header["kind"] == "subtest":
            row["raw_header"] = header["raw"][:8000]
            row["raw_header_truncated"] = len(header["raw"]) > 8000
        events.append(row); batch_events.append(row)
        require(len(events) <= MAX_EVENTS, "Test-event budget exceeded")
    with archive.open(item) as stream:
        while True:
            raw = stream.readline(MAX_LOG_LINE + 1)
            if not raw:
                break
            lines += 1
            require(len(raw) <= MAX_LOG_LINE, "Raw log line exceeds limit")
            text = raw.decode("utf-8", "replace").rstrip("\r\n").lstrip("\ufeff")
            if lines % 2048 == 0:
                budget(out)
            stripped = text.strip()
            header = HEADER.match(stripped)
            terminal = END.search(stripped)
            if terminal is None and pending is not None:
                terminal = SINGLE_END.fullmatch(stripped)
            if header:
                identity = header.group("id")
                rest = header.group("rest").strip()
                kind = "fixture" if header.group("label").startswith(("setUp", "tearDown")) else "method"
                if kind == "method" and rest.startswith("("):
                    kind = "subtest"
                if pending is not None and kind != "subtest":
                    anomalies.append({"line": pending["line"], "kind": "HEADER_WITHOUT_TERMINAL",
                                      "id": pending["id"]})
                current = {"id": identity, "line": lines, "kind": kind, "raw": stripped}
                if terminal:
                    emit(current, terminal, lines, stripped)
                    if kind != "subtest":
                        pending = None
                elif kind != "subtest":
                    pending = current
                continue
            if terminal:
                if pending is not None:
                    emit(pending, terminal, lines, stripped); pending = None
                else:
                    anomalies.append({"line": lines, "kind": "UNASSIGNED_TERMINAL",
                                      "text": stripped[:8000]})
            ran = RAN.match(stripped)
            if ran:
                if reported is not None:
                    anomalies.append({"line": lines, "kind": "RAN_REPLACED_BEFORE_TERMINAL",
                                      "previous_reported": dict(reported),
                                      "replacement_raw": stripped})
                reported = {"line": lines, "tests": int(ran.group("count")),
                            "seconds": float(ran.group("seconds"))}
                raw_summaries.append({"line": lines, "text": stripped})
            ending = BATCH_END.match(stripped)
            if ending and reported is not None:
                counts = Counter((e["kind"], e["status"]) for e in batch_events)
                batches.append({"batch": batch_number, "reported": reported,
                                "terminal_line": lines, "raw_terminal": stripped,
                                "event_counts": {k + ":" + s: n for (k, s), n in sorted(counts.items())},
                                "observed_method_events": sum(n for (k, s), n in counts.items() if k == "method"),
                                "reported_count_is_not_adjusted_for_fixture_skips": True})
                raw_summaries.append({"line": lines, "text": stripped})
                batch_events = []; reported = None; batch_number += 1
            require(len(anomalies) <= MAX_NOTES, "Parser anomaly budget exceeded")
    if pending:
        anomalies.append({"line": pending["line"], "kind": "HEADER_WITHOUT_TERMINAL", "id": pending["id"]})
    if reported is not None:
        anomalies.append({"line": reported["line"], "kind": "TRAILING_RAN_WITHOUT_TERMINAL",
                          "reported": dict(reported)})
    counts = Counter((e["kind"], e["status"]) for e in events)
    unique = {}
    for e in events:
        if e["kind"] == "method":
            unique.setdefault(e["status"], set()).add(e["canonical_id"])
    return {"member": item.filename, "lines": lines, "events": events, "batches": batches,
            "event_counts": {k + ":" + s: n for (k, s), n in sorted(counts.items())},
            "unique_method_counts_by_status": {k: len(v) for k, v in sorted(unique.items())},
            "unique_method_ids_by_status": {k: sorted(v) for k, v in sorted(unique.items())},
            "parser_anomalies": anomalies, "complete_parse": not anomalies and not batch_events and reported is None and all(b["reported"]["tests"] == b["observed_method_events"] for b in batches),
            "trailing_events_without_batch_summary": len(batch_events),
            "raw_summaries": raw_summaries,
            "conservation_gaps": [b["batch"] for b in batches if b["reported"]["tests"] != b["observed_method_events"]],
            "scope": "Recorded unittest events; duplicate executions and fixtures remain separate. No hidden fixture methods are invented."}


def parser_self_test(out):
    """Only synthetic log text is parsed; no product code or test is loaded."""
    fixtures = [
        ("headers_warnings_fixture_and_json",
         "test_doc (tests.example.Case.test_doc)\n"
         "An explanatory docstring ... ok\n"
         "test_warn (tests.example.Case.test_warn) ... \n"
         "warning: a dependency emitted a diagnostic before unittest completed\n"
         "ok\n"
         "setUpClass (tests.example.OptionalCase) ... skipped 'native unavailable'\n"
         '{"outcome":"FAIL","message":"diagnostic ... ERROR"}\n'
         "Ran 2 tests in 0.123s\n"
         "OK (skipped=1)\n",
         {"method:PASS": 2, "fixture:SKIP": 1}, True),
        ("unresolved_identity_is_retained",
         "test_unresolved (tests.example.Case.test_unresolved) ... \n"
         "Ran 1 test in 0.100s\n"
         "OK\n",
         {}, False),
        ("trailing_ran_without_terminal",
         "Ran 1 test in 0.100s\n",
         {}, False),
        ("repeated_ran_without_terminal",
         "Ran 1 test in 0.100s\n"
         "Ran 2 tests in 0.200s\n"
         "OK\n",
         {}, False),
        ("explicit_error_is_not_json_failure",
         "test_error (tests.example.Case.test_error) ... ERROR\n"
         '{"outcome":"FAIL","expected":"negative control"}\n'
         "Ran 1 test in 0.100s\n"
         "FAILED (errors=1)\n",
         {"method:ERROR": 1}, True),
    ]
    evidence = []
    for label, text, expected_counts, expected_complete in fixtures:
        raw = text.encode("utf-8")
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, "w", compression=zipfile.ZIP_STORED) as fixture_zip:
            fixture_zip.writestr("fixture.log", raw)
        memory.seek(0)
        with zipfile.ZipFile(memory) as fixture_zip:
            result = scan_log(fixture_zip, fixture_zip.getinfo("fixture.log"), out)
        require(result["event_counts"] == expected_counts, "Parser self-test count mismatch: " + label)
        require(result["complete_parse"] is expected_complete, "Parser self-test completeness mismatch: " + label)
        if label == "headers_warnings_fixture_and_json":
            require([row["canonical_id"] for row in result["events"]] ==
                    ["example.Case.test_doc", "example.Case.test_warn", "example.OptionalCase"],
                    "Parser self-test identity mismatch")
            require(result["batches"][0]["reported"]["tests"] == 2, "Parser changed reported Ran denominator")
        if label == "unresolved_identity_is_retained":
            require(any(row.get("id") == "tests.example.Case.test_unresolved"
                        for row in result["parser_anomalies"]), "Unresolved identity was dropped")
            require(result["conservation_gaps"] == [1], "Conservation gap was dropped")
        if label == "trailing_ran_without_terminal":
            require(any(row["kind"] == "TRAILING_RAN_WITHOUT_TERMINAL" and
                        row["reported"]["tests"] == 1 and row["reported"]["line"] == 1
                        for row in result["parser_anomalies"]), "Trailing Ran receipt was dropped")
        if label == "repeated_ran_without_terminal":
            require(any(row["kind"] == "RAN_REPLACED_BEFORE_TERMINAL" and
                        row["previous_reported"]["tests"] == 1 and row["previous_reported"]["line"] == 1
                        for row in result["parser_anomalies"]), "Previous Ran receipt was overwritten")
            require(result["batches"][0]["reported"]["tests"] == 2 and
                    result["batches"][0]["reported"]["line"] == 2,
                    "Replacement Ran receipt was lost")
        evidence.append({"name": label, "fixture_text": text, "sha256": digest(raw),
                         "expected_counts": expected_counts, "expected_complete": expected_complete,
                         "observed": result})
    return {"status": "PARSER_SELF_TESTS_PASSED", "cases": evidence,
            "scope": "Five local synthetic parser fixtures only; no NABT suite, build or benchmark."}

NONPASSING_VALUES = ("FAIL", "FAILED", "ERROR", "UNMEASURED", "UNEXERCISED",
                     "RESOURCE_LIMIT", "RESOURCE_EXHAUSTED", "RETENTION_FAILED", "NOT_REACHED")

def receipt_summary(member, value, line=None):
    if not isinstance(value, dict):
        return {"member": member, "line": line, "json_type": type(value).__name__}
    fields = ("schema", "status", "qualification", "make_outcome", "make_exit_code",
              "summary", "contract_gate", "strict_pass", "regression_gate_pass",
              "authority", "world_truth_established", "all_arabic_complete",
              "semantic_rank_promoted", "source_unchanged", "native_checked",
              "execution_evidence", "scope")
    view = {"member": member, "line": line, "record": bounded_record(projection(value, fields)),
            "nonpassing_values": []}
    stack, nodes = [("", value)], 0
    while stack:
        pointer, node = stack.pop(); nodes += 1
        limit(nodes <= MAX_NODES, "Receipt node budget exceeded")
        if isinstance(node, dict):
            negative = (node.get("outcome") in NONPASSING_VALUES or
                        node.get("status") in NONPASSING_VALUES)
            if negative:
                view["nonpassing_values"].append({"json_pointer": pointer or "/",
                                                 "record": bounded_record(node)})
                require(len(view["nonpassing_values"]) <= MAX_NOTES, "Receipt exception budget exceeded")
                continue
            for key, child in reversed(list(node.items())):
                escaped = str(key).replace("~", "~0").replace("/", "~1")
                if isinstance(child, (dict, list)):
                    stack.append((pointer + "/" + escaped, child))
        elif isinstance(node, list):
            for i in range(len(node)-1, -1, -1):
                if isinstance(node[i], (dict, list)):
                    stack.append((pointer + "/" + str(i), node[i]))
    view["selected_nonpassing_values"] = list(NONPASSING_VALUES)
    view["scope"] = "Only the explicitly listed outcome/status values are selected; this is not exhaustive semantic failure classification. Expected negative controls may appear here. These values do not alter unittest or monitor conclusions."
    return view

def inspect(archive, infos, inventory, out):
    candidates = [i for i in infos if not i.is_dir() and PurePosixPath(i.filename).name == "result.json"
                  and PurePosixPath(i.filename).parent.name == MONITOR_DIRECTORY]
    require(len(candidates) == 1, "Monitor final receipt absent or ambiguous")
    result_item = candidates[0]
    root = str(PurePosixPath(result_item.filename).parent)
    by_name = {i.filename: i for i in infos}
    def monitor_file(name, maximum=MAX_JSON):
        path = root + "/" + name
        require(path in by_name, "Missing monitor member " + name)
        return load_json(read_member(archive, by_name[path], maximum))
    result = monitor_file("result.json", 2 * 1024 * 1024)
    require(result.get("schema") == "nabt.make-check-monitor.v4", "Unexpected monitor schema")
    require((result.get("expected_product_head"), result.get("expected_product_tree")) ==
            (PRODUCT_HEAD, PRODUCT_TREE), "Monitor product identity mismatch")
    require(result.get("harness_github_sha") == HARNESS_HEAD and
            result.get("harness_run_id") == str(SOURCE_RUN) and
            result.get("harness_run_attempt") == str(SOURCE_ATTEMPT), "Monitor harness identity mismatch")
    require(result.get("evidence_dir") == "artifacts/local/ci-aggregate-53218659597-1", "Evidence path mismatch")
    require(result.get("command", [])[:3] == ["make", "-j1", "check"], "Unexpected recorded command")
    manifest_checks = []
    require(isinstance(result.get("artifacts"), dict), "Missing monitor artifact manifest")
    for name, row in result["artifacts"].items():
        require(PurePosixPath(name).name == name and name not in (".", ".."), "Unsafe manifest name")
        path = root + "/" + name
        require(path in inventory, "Manifest member missing")
        actual = inventory[path]
        require(row.get("kind") == "file" and row.get("size") == actual["bytes"] and
                row.get("sha256") == actual["sha256"], "Monitor artifact digest mismatch")
        manifest_checks.append(name)
    required = {"source_before.json", "source_after.json", "source_changes.json",
                "tools_before.json", "tools_after.json", "tool_versions.json", "stdout.log", "stderr.log"}
    require(required <= set(manifest_checks), "Required final monitor artifacts absent")
    before, after = monitor_file("source_before.json"), monitor_file("source_after.json")
    for label, value in (("before", before), ("after", after)):
        require(isinstance(value.get("rows"), dict), "Missing source rows")
        require(value.get("identity_sha256") == digest(encoded(value["rows"])), "Source snapshot self-digest mismatch")
        require(value.get("file_count") == len(value["rows"]), "Source snapshot count mismatch")
        require(result.get("source_" + label + "_sha256") == value["identity_sha256"], "Monitor source digest mismatch")
    require((before.get("head"), before.get("tree")) == (PRODUCT_HEAD, PRODUCT_TREE), "Initial source identity mismatch")
    changed = [{"path": p, "before": before["rows"].get(p), "after": after["rows"].get(p)}
               for p in sorted(before["rows"].keys() | after["rows"].keys())
               if before["rows"].get(p) != after["rows"].get(p)]
    require(monitor_file("source_changes.json") == changed, "Source delta receipt mismatch")
    source_same = (not changed and (after.get("head"), after.get("tree")) == (PRODUCT_HEAD, PRODUCT_TREE)
                   and after.get("git_status_porcelain_z") == before.get("git_status_porcelain_z"))
    tools_same = monitor_file("tools_before.json") == monitor_file("tools_after.json")
    require(result.get("source_unchanged") == source_same and result.get("tools_unchanged") == tools_same,
            "Recorded endpoint invariant inconsistent with snapshots")
    calculated = ("INCOMPLETE" if result.get("stop_reason") or result.get("observer_errors") or
                  result.get("make_exit_code") is None else
                  "PASS" if result.get("make_exit_code") == 0 and source_same and tools_same else "FAIL")
    require(result.get("qualification") == calculated and result.get("status") == calculated,
            "Recorded qualification contradicts monitor rule")
    logs = [scan_log(archive, by_name[root + "/" + name], out) for name in ("stdout.log", "stderr.log")]
    receipts, unreadable = [], []
    for item in infos:
        if item.is_dir() or item.filename.startswith(root + "/"):
            continue
        suffix = PurePosixPath(item.filename).suffix.lower()
        if suffix not in (".json", ".jsonl"):
            continue
        budget(out)
        if suffix == ".json":
            limit(item.file_size <= MAX_JSON, "JSON member limit")
        try:
            if suffix == ".json":
                value = load_json(read_member(archive, item, MAX_JSON))
                receipts.append(receipt_summary(item.filename, value))
            else:
                with archive.open(item) as stream:
                    line = 0
                    while True:
                        raw = stream.readline(MAX_JSONL_LINE + 1)
                        if not raw:
                            break
                        line += 1
                        limit(len(raw) <= MAX_JSONL_LINE and line <= MAX_EVENTS, "JSONL budget exceeded")
                        if raw.strip():
                            receipts.append(receipt_summary(item.filename, load_json(raw), line))
                        limit(len(receipts) <= MAX_NOTES, "Receipt count budget exceeded")
        except (ValueError, UnicodeError) as error:
            unreadable.append({"member": item.filename, "error": str(error)})
        limit(len(receipts) <= MAX_NOTES, "Receipt count budget exceeded")
    return {"recorded_monitor": result, "calculated_monitor_rule": calculated,
            "monitor_manifest_verified_members": manifest_checks,
            "source_before_identity": before["identity_sha256"], "source_after_identity": after["identity_sha256"],
            "source_file_counts": [before["file_count"], after["file_count"]],
            "source_changes": changed, "tools_equal": tools_same, "logs": logs,
            "owner_and_other_json_receipts": receipts, "unreadable_json_members": unreadable,
            "complete_parse": all(v["complete_parse"] for v in logs) and not unreadable,
            "scope": "Monitor integrity and test events are separate from owner/capability rows. No new qualification is issued."}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    require(not out.exists(), "Output already exists")
    out.mkdir(parents=True)
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    signal.signal(signal.SIGALRM, alarm_handler); signal.alarm(WALL_SECONDS)
    report = {"schema": SCHEMA, "status": "INSPECTION_INCOMPLETE", "qualification_granted": False,
              "source_run": SOURCE_RUN, "source_attempt": SOURCE_ATTEMPT, "source_job": SOURCE_JOB,
              "source_harness_head": HARNESS_HEAD, "product_head": PRODUCT_HEAD, "product_tree": PRODUCT_TREE,
              "inspector_harness_head": os.environ.get("GITHUB_SHA"),
              "scope": "READ_ONLY recorded-artifact inspection. No make, tests, product import, archive-code execution, training, weights or authority promotion.",
              "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "operations": [],
              "limits": {"wall_seconds": WALL_SECONDS, "zip_bytes": MAX_ZIP, "uncompressed_bytes": MAX_TOTAL,
                         "members": MAX_MEMBERS, "json_bytes": MAX_JSON, "report_bytes": MAX_REPORT,
                         "minimum_free_bytes": MIN_FREE, "address_space_bytes": 2 * 1024**3}}
    exit_code = 1
    try:
        budget(out)
        report["parser_self_tests"] = parser_self_test(out)
        require(os.environ.get("GH_TOKEN"), "GH_TOKEN must be supplied via environment")
        gh = Path(shutil.which("gh") or "").resolve()
        require(gh.is_file(), "GitHub CLI unavailable")
        env = dict(os.environ)
        for key in ("GH_DEBUG", "DEBUG", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
            env.pop(key, None)
        env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1",
                   GH_NO_EXTENSION_UPDATE_NOTIFIER="1", GH_PAGER="cat")
        prefix = "repos/" + REPOSITORY + "/actions/"
        run_path, list_path, zip_path = out/"source_run.json", out/"artifact_list.json", out/"source.zip"
        gh_get(gh, prefix+"runs/"+str(SOURCE_RUN), run_path, 1024*1024, env, report["operations"])
        run = load_json(run_path.read_bytes())
        require(run.get("id") == SOURCE_RUN and run.get("run_attempt") == SOURCE_ATTEMPT and
                run.get("head_sha") == HARNESS_HEAD and run.get("event") == "push",
                "Fixed source run identity mismatch")
        require(run.get("status") == "completed", "Source aggregate is not terminal; no retry performed")
        report["source_run_conclusion"] = run.get("conclusion")
        jobs_path = out/"source_jobs.json"
        gh_get(gh, prefix+"runs/"+str(SOURCE_RUN)+"/jobs?filter=all&per_page=100&page=1",
               jobs_path, 2*1024*1024, env, report["operations"])
        jobs = load_json(jobs_path.read_bytes())
        require(jobs.get("total_count") == 1 and len(jobs.get("jobs", [])) == 1, "Unexpected aggregate job inventory")
        job = jobs["jobs"][0]
        require(job.get("id") == SOURCE_JOB and job.get("head_sha") == HARNESS_HEAD and
                job.get("status") == "completed", "Fixed aggregate job identity mismatch")
        report["source_job_metadata"] = job
        gh_get(gh, prefix+"runs/"+str(SOURCE_RUN)+"/artifacts?per_page=100&page=1",
               list_path, 2*1024*1024, env, report["operations"])
        listing = load_json(list_path.read_bytes())
        require(listing.get("total_count") == 1 and len(listing.get("artifacts", [])) == 1,
                "Expected exactly one aggregate artifact; no arbitrary selection")
        artifact = listing["artifacts"][0]
        require(artifact.get("name") == ARTIFACT_NAME and artifact.get("expired") is False, "Artifact name/expiry mismatch")
        require(artifact.get("workflow_run", {}).get("id") == SOURCE_RUN and
                artifact["workflow_run"].get("head_sha") == HARNESS_HEAD, "Artifact run/head mismatch")
        artifact_id, size, checksum = artifact.get("id"), artifact.get("size_in_bytes"), artifact.get("digest")
        require(type(artifact_id) is int and artifact_id > 0 and type(size) is int and 0 < size <= MAX_ZIP,
                "Artifact ID or byte size invalid")
        require(isinstance(checksum, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", checksum), "Missing digest")
        report["artifact_metadata"] = artifact
        gh_get(gh, prefix+"artifacts/"+str(artifact_id)+"/zip", zip_path, MAX_ZIP, env, report["operations"])
        require(file_identity(zip_path) == {"bytes": size, "sha256": checksum[7:]}, "Raw ZIP identity mismatch")
        report["zip_identity"] = file_identity(zip_path)
        with zipfile.ZipFile(zip_path) as archive:
            infos, inventory, total = archive_inventory(archive, out)
            save(out/"zip_inventory.json", {"members": inventory, "uncompressed_bytes": total})
            report["inventory"] = file_identity(out/"zip_inventory.json")
            report["member_count"], report["uncompressed_bytes"] = len(infos), total
            report["inspection"] = inspect(archive, infos, inventory, out)
        report["status"] = "INSPECTED_ONLY" if report["inspection"]["complete_parse"] else "INSPECTED_WITH_PARSE_GAPS"
        exit_code = 0 if report["status"] == "INSPECTED_ONLY" else 1
    except Exception as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        signal.alarm(0)
        report["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        report["exit_code"] = exit_code
        try:
            raw = encoded(report)
            if len(raw) > MAX_REPORT:
                minimal = {k: v for k, v in report.items() if k != "inspection"}
                minimal.update(status="INSPECTION_INCOMPLETE", error={"type":"ReportLimit",
                               "message":"Report limit exceeded; source ZIP and inventory retained"}, exit_code=1)
                report = minimal; raw = encoded(report); exit_code = 1
            with (out/"inspection_report.json").open("xb") as stream:
                stream.write(raw)
            summary = {"status":report["status"], "qualification_granted":False,
                       "source_run":SOURCE_RUN, "product_head":PRODUCT_HEAD,
                       "report":file_identity(out/"inspection_report.json"), "error":report.get("error")}
            if "inspection" in report:
                data = report["inspection"]
                summary.update(recorded_monitor_qualification=data["recorded_monitor"]["qualification"],
                               make_exit_code=data["recorded_monitor"]["make_exit_code"],
                               source_identity=data["source_before_identity"],
                               logs=[{k:v for k,v in row.items() if k not in ("events","unique_method_ids_by_status")}
                                     for row in data["logs"]],
                               json_receipt_count=len(data["owner_and_other_json_receipts"]),
                               nonpassing_json_record_count=sum(len(v.get("nonpassing_values",[]))
                                   for v in data["owner_and_other_json_receipts"]),
                               unreadable_json_members=data["unreadable_json_members"])
                sample = []
                for receipt in data["owner_and_other_json_receipts"]:
                    for value in receipt.get("nonpassing_values", []):
                        if len(sample) < 20:
                            original = value["record"].get("full", {})
                            sample.append({"member": receipt["member"], "line": receipt.get("line"),
                                           "json_pointer": value["json_pointer"],
                                           "fields": projection(original, ("id","family","outcome","status","reason")),
                                           "full_record_in_report": "full" in value["record"],
                                           "original_retained_in_source_zip": True,
                                           "omission": {k:v for k,v in value["record"].items() if k != "full"}})
                summary["selected_nonpassing_values"] = list(NONPASSING_VALUES)
                summary["nonpassing_json_samples"] = sample
                summary["nonpassing_json_sample_scope"] = "First twenty recorded nonpassing objects; may include expected negative controls. Complete list remains in report."
            shown = encoded(summary)
            if len(shown) <= MAX_DISPLAY:
                print("AGGREGATE_INSPECTION "+shown.decode("ascii").rstrip("\n"), flush=True)
            else:
                print(json.dumps({"status":report["status"],"qualification_granted":False,
                                  "summary_display_omitted":True,"report":summary["report"]}), flush=True)
        except Exception:
            print('{"status":"FINAL_REPORT_WRITE_FAILED","qualification_granted":false}', flush=True)
            return 2
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main())
