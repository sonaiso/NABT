#!/usr/bin/env python3
"""Wait for one fixed aggregate run and artifact; GET only, no product execution."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import time

REPOSITORY = "sonaiso/NABT"
RUN_ID = 53218659597
JOB_ID = 164803862033
ATTEMPT = 1
HEAD = "61df5938e764e819073c5310f5b464f9dad76e28"
ARTIFACT_NAME = "aggregate-ce65a337-53218659597-1"
ABSOLUTE_DEADLINE = dt.datetime(2027, 1, 2, 6, 12, tzinfo=dt.timezone.utc)
WAIT_SECONDS = 280 * 60
POLL_SECONDS = 45
ARTIFACT_GRACE_SECONDS = 180
ARTIFACT_POLL_SECONDS = 30
GET_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 384 * 1024 * 1024

def now():
    return dt.datetime.now(dt.timezone.utc)

def encoded(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")

def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("xb") as stream:
        stream.write(encoded(value)); stream.flush(); os.fsync(stream.fileno())
    os.replace(temporary, path)

class Stop(Exception):
    def __init__(self, code, detail):
        self.code, self.detail = code, detail
        super().__init__(code + ": " + detail)

def need(condition, code, detail):
    if not condition:
        raise Stop(code, detail)

def interrupted(number, frame):
    raise Stop("INTERRUPTED", "watch received signal " + str(number))

def remaining(deadline):
    return min(deadline - time.monotonic(), (ABSOLUTE_DEADLINE - now()).total_seconds())

def require_time(deadline):
    need(remaining(deadline) > 0, "DEADLINE", "fixed UTC or active-phase time limit reached")

def request(gh, endpoint, out, env, report, deadline):
    require_time(deadline)
    number = len(report["requests"]) + 1
    need(number <= 1000, "REQUEST_LIMIT", "watch request ceiling reached")
    path = out / ("response-%04d.json" % number)
    row = {"number": number, "endpoint": endpoint, "started_at": now().isoformat(),
           "response_file": path.name, "status": "STARTED"}
    report["requests"].append(row)
    timeout = min(GET_TIMEOUT_SECONDS, remaining(deadline))
    def capped():
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_RESPONSE_BYTES, MAX_RESPONSE_BYTES))
    try:
        with path.open("xb") as stream:
            result = subprocess.run([gh, "api", "--hostname", "github.com", "--method", "GET", endpoint],
                                    stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.DEVNULL,
                                    env=env, timeout=timeout, check=False, preexec_fn=capped)
        row["exit_code"] = result.returncode
        row["status"] = "RETURNED" if result.returncode == 0 else "API_ERROR"
        need(result.returncode == 0, "API_ERROR", "GitHub GET failed; no retry")
        raw = path.read_bytes()
        need(len(raw) <= MAX_RESPONSE_BYTES, "RESPONSE_LIMIT", "GitHub response exceeded byte limit")
        value = json.loads(raw.decode("utf-8"))
        row["status"] = "RETURNED"
        require_time(deadline)
        return value
    except subprocess.TimeoutExpired:
        row["status"] = "TIMEOUT"
        raise Stop("API_TIMEOUT", "GET exceeded its declared timeout; no retry") from None
    except (UnicodeError, ValueError):
        row["status"] = "INVALID_JSON"
        raise Stop("API_INVALID_JSON", "GitHub response is not valid JSON; no retry") from None
    finally:
        row["finished_at"] = now().isoformat()
        if path.exists():
            raw = path.read_bytes()
            row["bytes"], row["sha256"] = len(raw), hashlib.sha256(raw).hexdigest()
        save(out/"progress.json", report)

def validate_run(run):
    need(isinstance(run, dict) and run.get("id") == RUN_ID and run.get("run_attempt") == ATTEMPT
         and run.get("head_sha") == HEAD and run.get("event") == "push",
         "IDENTITY_DRIFT", "fixed source run/head/attempt/event mismatch")

def main():
    parent = Path(os.environ["INSPECTION_PARENT"]).resolve()
    out = parent/"watch"
    out.mkdir(exist_ok=False)
    report = {"schema": "nabt.fixed-aggregate-watch.v1", "status": "INCOMPLETE",
              "qualification_granted": False, "run_id": RUN_ID, "job_id": JOB_ID,
              "attempt": ATTEMPT, "head_sha": HEAD, "artifact_name": ARTIFACT_NAME,
              "absolute_deadline": ABSOLUTE_DEADLINE.isoformat(), "wait_seconds": WAIT_SECONDS,
              "poll_seconds": POLL_SECONDS, "get_timeout_seconds": GET_TIMEOUT_SECONDS,
              "artifact_grace_seconds": ARTIFACT_GRACE_SECONDS,
              "artifact_poll_seconds": ARTIFACT_POLL_SECONDS, "requests": [], "transitions": [],
              "started_at": now().isoformat(), "harness_sha": os.environ.get("GITHUB_SHA"),
              "scope": "GET-only readiness observation; no make, tests, retries, product edits, qualification or merge.",
              "limits": ["Hard runner cancellation may prevent finally; missing receipt is INCOMPLETE.",
                         "Expected nonterminal polling and empty-artifact polling are declared; API failures are not retried.",
                         "READY_FOR_INSPECTION is neither PASS nor release acceptance."]}
    signal.signal(signal.SIGTERM, interrupted); signal.signal(signal.SIGINT, interrupted)
    deadline = time.monotonic() + WAIT_SECONDS
    exit_code = 1
    try:
        preflight = json.loads((parent/"parser_preflight.json").read_text())
        need(preflight.get("status") == "PARSER_SELF_TESTS_PASSED" and len(preflight.get("cases", [])) == 5,
             "PREFLIGHT_FAILED", "five parser-only preflight cases did not pass")
        require_time(deadline)
        need(bool(os.environ.get("GH_TOKEN")), "TOKEN_MISSING", "GH_TOKEN environment required")
        gh = shutil.which("gh")
        need(bool(gh), "GH_UNAVAILABLE", "GitHub CLI not available")
        env = dict(os.environ)
        for key in ("GH_DEBUG", "DEBUG", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
            env.pop(key, None)
        env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1",
                   GH_NO_EXTENSION_UPDATE_NOTIFIER="1", GH_PAGER="cat")
        prefix = "repos/" + REPOSITORY + "/actions/"
        previous = None
        while True:
            run = request(gh, prefix+"runs/"+str(RUN_ID), out, env, report, deadline)
            validate_run(run)
            state = (run.get("status"), run.get("conclusion"))
            need(state[0] in ("queued", "in_progress", "completed", "waiting", "pending", "requested"),
                 "UNKNOWN_STATUS", "unsupported source workflow status")
            if state != previous:
                transition = {"at": now().isoformat(), "status": state[0], "conclusion": state[1],
                              "request_number": len(report["requests"])}
                report["transitions"].append(transition)
                print("WATCH_TRANSITION " + json.dumps(transition, sort_keys=True), flush=True)
                previous = state
            if state[0] == "completed":
                report["terminal_run"] = run
                save(out/"terminal_run.json", run)
                break
            delay = min(POLL_SECONDS, max(0, remaining(deadline)))
            time.sleep(delay)
        artifact_deadline = min(deadline, time.monotonic()+ARTIFACT_GRACE_SECONDS)
        while True:
            require_time(artifact_deadline)
            need(time.monotonic() < artifact_deadline, "ARTIFACT_NOT_READY",
                 "no unique artifact appeared within the declared grace")
            run = request(gh, prefix+"runs/"+str(RUN_ID), out, env, report, artifact_deadline)
            validate_run(run)
            need(run.get("status") == "completed", "TERMINAL_STATUS_DRIFT", "source stopped being terminal")
            jobs = request(gh, prefix+"runs/"+str(RUN_ID)+"/jobs?filter=all&per_page=100&page=1",
                           out, env, report, artifact_deadline)
            need(isinstance(jobs, dict) and jobs.get("total_count") == 1 and
                 len(jobs.get("jobs", [])) == 1, "JOB_IDENTITY_DRIFT", "unexpected job inventory")
            job = jobs["jobs"][0]
            need(job.get("id") == JOB_ID and job.get("head_sha") == HEAD and
                 job.get("status") == "completed", "JOB_IDENTITY_DRIFT", "fixed job identity or status mismatch")
            listing = request(gh, prefix+"runs/"+str(RUN_ID)+"/artifacts?per_page=100&page=1",
                              out, env, report, artifact_deadline)
            need(isinstance(listing, dict) and listing.get("total_count") in (0, 1) and
                 len(listing.get("artifacts", [])) == listing["total_count"],
                 "ARTIFACT_AMBIGUOUS", "artifact inventory is not empty or singular")
            if listing["total_count"] == 1:
                artifact = listing["artifacts"][0]
                source = artifact.get("workflow_run", {})
                need(artifact.get("name") == ARTIFACT_NAME and artifact.get("expired") is False and
                     source.get("id") == RUN_ID and source.get("head_sha") == HEAD,
                     "ARTIFACT_IDENTITY_DRIFT", "artifact identity differs from fixed source")
                need(type(artifact.get("id")) is int and artifact["id"] > 0 and
                     type(artifact.get("size_in_bytes")) is int and 0 < artifact["size_in_bytes"] <= MAX_ARTIFACT_BYTES and
                     isinstance(artifact.get("digest"), str) and
                     bool(re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"])),
                     "ARTIFACT_METADATA_INVALID", "artifact ID, size or digest invalid")
                require_time(artifact_deadline)
                need(time.monotonic() <= artifact_deadline, "ARTIFACT_NOT_READY", "artifact grace exhausted")
                report.update(status="READY_FOR_INSPECTION", terminal_run=run, terminal_job=job,
                              artifact=artifact, source_run_conclusion=run.get("conclusion"))
                save(out/"terminal_run.json", run); save(out/"terminal_job.json", job)
                save(out/"artifact.json", artifact)
                exit_code = 0
                break
            report["last_empty_artifact_observation"] = now().isoformat()
            delay = min(ARTIFACT_POLL_SECONDS, max(0, artifact_deadline-time.monotonic()),
                        max(0, remaining(deadline)))
            time.sleep(delay)
    except Stop as error:
        report["status"], exit_code = "INCOMPLETE", 1
        report["reason"] = {"code": error.code, "detail": error.detail}
    except BaseException as error:
        report["status"], exit_code = "INCOMPLETE", 1
        report["reason"] = {"code": "OBSERVER_ERROR", "type": type(error).__name__,
                            "detail": str(error)}
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN); signal.signal(signal.SIGINT, signal.SIG_IGN)
        report["finished_at"], report["exit_code"] = now().isoformat(), exit_code
        try:
            save(out/"result.json", report)
            raw = (out/"result.json").read_bytes()
            print("WATCH_FINAL " + json.dumps({"status": report["status"], "qualification_granted": False,
                  "reason": report.get("reason"), "run_id": RUN_ID, "head_sha": HEAD,
                  "result_sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                  "requests": len(report["requests"]), "artifact": report.get("artifact"),
                  "exit_code": exit_code}, sort_keys=True), flush=True)
        except BaseException:
            print('{"status":"INCOMPLETE","reason":"FINAL_WATCH_RECEIPT_WRITE_FAILED","qualification_granted":false}',
                  flush=True)
            return 2
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main())
