#!/usr/bin/env python3
"""Execute one closed, source-bound 71-test cohort. Not a release or sandbox."""
from __future__ import annotations
import argparse
import collections
import gzip
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time
import traceback
import unittest
import urllib.parse
import urllib.request
import zipfile

HEAD = "ce65a337b333486db427ace3bef9a1866658c917"
TREE = "411112c11f44a83dcf90c4cf64c4582664a0cfd5"
MANIFEST_BLOB = "1fbcf7e82e37935007b428a609a8eccc81066f31"
MATRIX_BLOB = "a4016ef9c8ec3ad1e470a5a5d3d5a92294077a52"
MATRIX_SHA = "1efdcdf672060aeb601aeffdbd863dec6d48c8a9b4fa23ea8fa75df4602264d1"
PACKAGES = {"numpy":"2.3.5","cryptography":"50.0.2","cffi":"2.1.1","pycparser":"3.12"}

def timestamp():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

def write_json(path, obj):
    path = Path(path)
    temp = path.with_name(path.name + ".writing")
    with temp.open("xb") as stream:
        stream.write(json_bytes(obj))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)

def digest_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()

def regular(path, executable=False):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or path.is_symlink():
        raise ValueError("Expected regular non-symlink file: " + str(path))
    if executable and not os.access(path, os.X_OK):
        raise ValueError("Executable missing execute permission: " + str(path))
    return {"path":str(path), "bytes":info.st_size,
            "mode":stat.S_IMODE(info.st_mode), "sha256":digest_file(path)}

def checked_inputs(manifest_path):
    manifest_path = Path(manifest_path).resolve()
    raw = manifest_path.read_bytes()
    if git_blob(raw) != MANIFEST_BLOB:
        raise ValueError("Selection manifest identity mismatch")
    m = json.loads(raw)
    matrix_path = manifest_path.with_name("source_matrix.json")
    matrix_raw = matrix_path.read_bytes()
    if git_blob(matrix_raw) != MATRIX_BLOB or sha(matrix_raw) != MATRIX_SHA:
        raise ValueError("Source selection matrix identity mismatch")
    matrix = json.loads(matrix_raw)
    if matrix["head"] != HEAD or len(matrix["remaining_methods"]) != 35 or len(matrix["remaining_fixture_methods"]) != 36:
        raise ValueError("Selection provenance counts or head mismatch")
    expected = sorted("tests." + x for x in
                      matrix["remaining_methods"] + matrix["remaining_fixture_methods"])
    if len(expected) != 71 or len(set(expected)) != 71 or m["test_ids"] != expected:
        raise ValueError("Closed 71-method selection mismatch")
    if m["product"]["head"] != HEAD or m["product"]["tree"] != TREE:
        raise ValueError("Product identity in selection mismatch")
    if m["python_packages"] != PACKAGES or not m["policy"]["no_torch"]:
        raise ValueError("Dependency policy mismatch")
    inputs = {"runner":regular(Path(__file__).resolve()),
              "manifest":regular(manifest_path), "source_matrix":regular(matrix_path)}
    return m, inputs

def git(product, *args):
    return subprocess.check_output(["git", "-C", str(product), *args],
                                   timeout=30).decode().strip()

def product_identity(product):
    if git(product, "rev-parse", "HEAD") != HEAD:
        raise ValueError("Unexpected actual product HEAD")
    if git(product, "rev-parse", "HEAD^{tree}") != TREE:
        raise ValueError("Unexpected actual product tree")
    status = git(product, "status", "--porcelain=v1", "--untracked-files=normal")
    if status:
        raise ValueError("Product checkout is not clean: " + status[:4000])
    return {"head":HEAD, "tree":TREE, "clean":True}

def source_snapshot(product):
    identity = product_identity(product)
    raw = subprocess.check_output(
        ["git","-C",str(product),"ls-files","--cached","--others",
         "--exclude-standard","-z"], timeout=30)
    names = sorted(set(os.fsdecode(x) for x in raw.split(b"\0") if x))
    rows = []
    for name in names:
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Unsafe Git path")
        path = product / name
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            target = os.fsencode(os.readlink(path))
            row = {"path":name,"kind":"symlink","mode":stat.S_IMODE(info.st_mode),
                   "bytes":len(target),"sha256":sha(target),"target":os.fsdecode(target)}
        elif stat.S_ISREG(info.st_mode):
            row = regular(path)
            row.update(path=name,kind="file")
        else:
            raise ValueError("Unsupported source file type: " + name)
        rows.append(row)
    return {"identity":identity, "files":rows, "count":len(rows),
            "sha256":sha(json_bytes(rows))}

def native_snapshot(product, m):
    return {name:regular(product / "formal/.lake/build/bin" / name, True)
            for name in m["native_executables"]}

def source_data(product, m):
    q = product / m["sources"]["qac"]["path"]
    with gzip.open(q, "rb") as stream:
        raw = stream.read(m["sources"]["qac"]["decoded_bytes"] + 1)
    if len(raw) != 6309503 or sha(raw) != m["sources"]["qac"]["decoded_sha256"]:
        raise ValueError("Pinned QAC decoded bytes mismatch")
    l = regular(product / m["sources"]["lisan"]["path"])
    if l["bytes"] != 30670791 or l["sha256"] != m["sources"]["lisan"]["sha256"]:
        raise ValueError("Pinned Lisan bytes mismatch")
    lr = (product / m["sources"]["lisan"]["path"]).read_bytes()
    if git_blob(lr) != m["sources"]["lisan"]["git_blob"]:
        raise ValueError("Pinned Lisan Git blob mismatch")
    return {"qac":regular(q),"qac_decoded_sha256":sha(raw),
            "qac_decoded_bytes":len(raw),"lisan":l}

def python_identity(expected):
    actual = ".".join(map(str, sys.version_info[:3]))
    if actual != expected or expected not in ("3.11.18","3.12.16","3.13.18"):
        raise ValueError("Unexpected exact Python patch: " + actual)
    if sys.flags.optimize != 0:
        raise ValueError("Optimized Python is not accepted")
    return {"version":actual,"full_version":sys.version,"optimize":sys.flags.optimize,
            "executable":regular(Path(sys.executable).resolve(), True)}

def tool_snapshot(lean, lake, expected):
    return {"python":python_identity(expected),
            "lean":regular(lean, True),"lake":regular(lake, True),
            "git":regular(Path(shutil.which("git")).resolve(), True)}

def packages():
    return {name:importlib.metadata.version(name) for name in PACKAGES}

def child_environment(product):
    env = os.environ.copy()
    # The genuine GitHub check-run belongs to the harness, not the product.
    original = env.get("GITHUB_SHA")
    product_identity(product)
    env["GITHUB_SHA"] = HEAD
    env["PYTHONPATH"] = str(product / "src") + os.pathsep + str(product)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["OMP_NUM_THREADS"] = "1"
    env["NABT_VERIFIED_READING"] = str(product / "formal/.lake/build/bin/verifiedReading")
    env["NABT_CLASSICAL_SEMANTIC_PROBE"] = str(product / "formal/.lake/build/bin/classicalSemanticProbe")
    return env, {"harness_github_sha":original,"child_github_sha":HEAD,
                 "reason":"ProofLab expects the actual product Git HEAD",
                 "check_run_is_product_head":False}

def interrupted(signum, frame):
    # A second polite signal must not interrupt preservation of the first one.
    # SIGKILL remains outside this program's ability to retain a final receipt.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise InterruptedError("INTERRUPTED:signal=" + str(signum))

def stop_owned(process, grace):
    # Only the process group created by this runner is signalled.
    # This is not a claim to contain descendants that leave that group.
    pgid = process.pid
    def group_exists():
        try:
            os.killpg(pgid, 0)
            return True
        except ProcessLookupError:
            return False
    if not group_exists():
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    until = time.monotonic() + grace
    while group_exists() and time.monotonic() < until:
        process.poll()  # Reap the leader, without confusing it with the group.
        time.sleep(.1)
    if group_exists():
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass

class Commands:
    def __init__(self, product, out, seconds, limits):
        self.product, self.out, self.limits = product, out, limits
        self.deadline = time.monotonic() + seconds
        self.log_bytes = sum(path.stat().st_size for path in out.rglob("*.log")
                             if path.is_file())
        self.records = []
        (out / "commands").mkdir(exist_ok=True)

    def check_resources(self):
        if time.monotonic() >= self.deadline:
            raise RuntimeError("RESOURCE_LIMIT:phase_wall")
        for path in (self.product,self.out):
            if shutil.disk_usage(path).free < self.limits["minimum_free_bytes"]:
                raise RuntimeError("RESOURCE_LIMIT:free_disk")
        if self.log_bytes > self.limits["maximum_log_bytes"]:
            raise RuntimeError("RESOURCE_LIMIT:combined_raw_logs")

    def run(self, label, argv, env):
        self.check_resources()
        directory = self.out / "commands" / label
        directory.mkdir()
        rec = {"label":label,"argv":[str(x) for x in argv],"cwd":str(self.product),
               "started":timestamp(),"status":"STARTED"}
        self.records.append(rec)
        write_json(directory / "started.json", rec)
        process = None
        started = time.monotonic()
        try:
            with (directory / "stdout.log").open("xb") as stdout, (directory / "stderr.log").open("xb") as stderr:
                process = subprocess.Popen([str(x) for x in argv], cwd=self.product, env=env,
                                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                           start_new_session=True)
                selector = selectors.DefaultSelector()
                selector.register(process.stdout,selectors.EVENT_READ,stdout)
                selector.register(process.stderr,selectors.EVENT_READ,stderr)
                last_heartbeat = 0
                while selector.get_map() or process.poll() is None:
                    self.check_resources()
                    if time.monotonic() - last_heartbeat >= 60:
                        print(json.dumps({"phase":label,"status":"RUNNING",
                                          "elapsed_seconds":round(time.monotonic()-started,1)}),flush=True)
                        last_heartbeat = time.monotonic()
                    for key, _ in selector.select(timeout=.5):
                        chunk = os.read(key.fileobj.fileno(),65536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                            continue
                        key.data.write(chunk)
                        key.data.flush()
                        self.log_bytes += len(chunk)
                rec["exit_code"] = process.wait()
                if rec["exit_code"] != 0:
                    raise RuntimeError("COMMAND_FAILED:" + label)
                rec["status"] = "EXIT_ZERO"
        except BaseException as exc:
            rec["error"] = type(exc).__name__ + ": " + str(exc)
            rec["status"] = "INCOMPLETE" if any(x in str(exc) for x in ("RESOURCE_LIMIT:","INTERRUPTED:")) else "FAILED"
            if process is not None:
                stop_owned(process,self.limits["termination_grace_seconds"])
                try:
                    rec["exit_code"] = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    rec["exit_code"] = None
            raise
        finally:
            rec["finished"] = timestamp()
            rec["seconds"] = round(time.monotonic()-started,6)
            rec["logs"] = [regular(directory / x) for x in ("stdout.log","stderr.log")
                           if (directory / x).is_file()]
            write_json(directory / "result.json",rec)
        return rec

def download_metadata(out, m):
    directory = out / "pypi_metadata"
    directory.mkdir()
    metadata = {}
    for name, version in PACKAGES.items():
        url = "https://pypi.org/pypi/" + name + "/" + version + "/json"
        with urllib.request.urlopen(url,timeout=30) as response:
            if urllib.parse.urlsplit(response.geturl()).hostname != "pypi.org":
                raise ValueError("Unexpected metadata redirect")
            raw = response.read(m["limits"]["metadata_bytes"]+1)
        if len(raw) > m["limits"]["metadata_bytes"]:
            raise ValueError("Metadata byte limit")
        doc = json.loads(raw)
        if doc["info"]["version"] != version or doc["info"]["name"].lower().replace("_","-") != name.replace("_","-"):
            raise ValueError("PyPI version mismatch")
        (directory / (name + ".json")).write_bytes(raw)
        metadata[name] = doc
    return metadata

def install_dependencies(product, out, work, m, commands, env, version):
    metadata = download_metadata(out,m)
    commands.check_resources()
    wheels = work / "wheels"
    wheels.mkdir()
    pip_env = env.copy()
    for name in list(pip_env):
        if name.startswith("PIP_"):
            del pip_env[name]
    pip_env.update(PIP_CONFIG_FILE=os.devnull,PIP_NO_INPUT="1")
    requirements = [name+"=="+version for name,version in PACKAGES.items()]
    commands.run("download_wheels", [sys.executable,"-m","pip","download",
        "--disable-pip-version-check","--no-cache-dir","--only-binary=:all:",
        "--no-deps","--index-url","https://pypi.org/simple","--dest",wheels,*requirements],pip_env)
    files = sorted(wheels.iterdir())
    if len(files) != 4 or sum(x.stat().st_size for x in files) > m["limits"]["wheels_bytes"]:
        raise ValueError("Unexpected wheel inventory or byte budget")
    matched = {}
    for path in files:
        record = regular(path)
        matches = [(name,row) for name,doc in metadata.items() for row in doc["urls"]
                   if row["filename"] == path.name]
        if len(matches) != 1:
            raise ValueError("Wheel not uniquely identified by pinned PyPI release")
        name,row = matches[0]
        if name in matched or row["packagetype"] != "bdist_wheel" or row.get("yanked"):
            raise ValueError("Unexpected/yanked/duplicate wheel")
        if row["digests"]["sha256"] != record["sha256"] or row["size"] != record["bytes"]:
            raise ValueError("Publisher wheel hash or size mismatch")
        if urllib.parse.urlsplit(row["url"]).hostname != "files.pythonhosted.org":
            raise ValueError("Unexpected publisher wheel host")
        with zipfile.ZipFile(path) as archive:
            members = [x for x in archive.infolist() if x.filename.endswith(".dist-info/WHEEL")]
            if len(members) != 1 or members[0].file_size > 65536:
                raise ValueError("Invalid wheel metadata")
            wheel_text = archive.read(members[0]).decode()
        matched[name] = dict(record,filename=path.name,publisher_url=row["url"],
                             publisher_sha256=row["digests"]["sha256"],
                             wheel_tags=[s[5:] for s in wheel_text.splitlines() if s.startswith("Tag: ")])
    if set(matched) != set(PACKAGES):
        raise ValueError("Incomplete package wheel set")
    lock = out / "resolved_requirements.txt"
    lock.write_text("--require-hashes\n--only-binary=:all:\n" + "".join(
        name+"=="+PACKAGES[name]+" --hash=sha256:"+matched[name]["sha256"]+"\n"
        for name in sorted(PACKAGES)),encoding="utf-8")
    write_json(out / "wheel_inventory.json",matched)
    original = product / m["cp312_original_lock"]
    if version == "3.12.16":
        # Preserve and use the product's original 3.12 crypto lock verbatim.
        (out / "original_cp312_requirements.txt").write_bytes(original.read_bytes())
        commands.run("install_original_cp312_crypto", [sys.executable,"-m","pip","install",
            "--disable-pip-version-check","--no-index","--no-deps","--force-reinstall","--find-links",wheels,
            "--require-hashes","-r",original],pip_env)
    commands.run("install_verified_wheel_bundle", [sys.executable,"-m","pip","install",
        "--disable-pip-version-check","--no-index","--no-deps","--force-reinstall","--find-links",wheels,
        "--require-hashes","-r",lock],pip_env)
    commands.run("verify_dependency_imports",[sys.executable,"-c",
        "import json,numpy,cffi,pycparser,cryptography; "
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM; "
        "print(json.dumps({'numpy':numpy.__version__,'cryptography':cryptography.__version__,"
        "'cffi':cffi.__version__,'pycparser':pycparser.__version__}))"],env)
    if packages() != PACKAGES:
        raise ValueError("Installed dependency versions mismatch")

def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item

def worker(args):
    out, product = Path(args.output).resolve(),Path(args.product).resolve()
    m, inputs = checked_inputs(args.manifest)
    expected = json.loads((out / "prepared.json").read_text())
    if inputs != expected["inputs"]:
        raise ValueError("Harness input bytes changed")
    python_identity(args.python_version)
    if os.environ.get("GITHUB_SHA") != HEAD:
        raise ValueError("Declared product SHA adapter missing")
    product_identity(product)
    if native_snapshot(product,m) != expected["native"] or source_data(product,m) != expected["data"]:
        raise ValueError("Prepared native/source inputs changed")
    if packages() != PACKAGES:
        raise ValueError("Prepared dependencies changed")
    report = {"status":"STARTED","qualification":"NOT_GRANTED",
              "product_head":HEAD,"python":args.python_version,"events":[]}
    state = {}
    event_path = out / "test_events.jsonl"
    def record(kind, test, status, **extra):
        event = {"time":timestamp(),"kind":kind,"id":test.id(),"status":status,**extra}
        report["events"].append(event)
        with event_path.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(event,ensure_ascii=False)+"\n")
            stream.flush()
    selected = set(m["test_ids"])
    class Result(unittest.TextTestResult):
        def startTest(self,t):
            super().startTest(t);state[t.id()]="STARTED";record("method",t,"STARTED")
        def addSuccess(self,t):
            super().addSuccess(t);state[t.id()]="PASS";record("method",t,"PASS")
        def addFailure(self,t,e):
            super().addFailure(t,e);state[t.id()]="FAIL";record("method",t,"FAIL")
        def addError(self,t,e):
            super().addError(t,e);state[t.id()]="ERROR"
            record("method" if t.id() in selected else "fixture_or_loader",t,"ERROR")
        def addSkip(self,t,reason):
            super().addSkip(t,reason);state[t.id()]="SKIP"
            record("method" if t.id() in selected else "fixture_or_loader",t,"SKIP",reason=reason)
        def addExpectedFailure(self,t,e):
            super().addExpectedFailure(t,e);state[t.id()]="EXPECTED_FAILURE";record("method",t,"EXPECTED_FAILURE")
        def addUnexpectedSuccess(self,t):
            super().addUnexpectedSuccess(t);state[t.id()]="UNEXPECTED_SUCCESS";record("method",t,"UNEXPECTED_SUCCESS")
        def addSubTest(self,t,sub,e):
            super().addSubTest(t,sub,e)
            outcome = "PASS" if e is None else ("FAIL" if issubclass(e[0],t.failureException) else "ERROR")
            record("subtest",sub,outcome,parent=t.id())
            if e is not None:state[t.id()]=outcome+"_FROM_SUBTEST"
        def stopTest(self,t):
            if state.get(t.id(),"").endswith("_FROM_SUBTEST"):
                record("method",t,state[t.id()])
            super().stopTest(t)
    try:
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromNames(m["test_ids"])
        found = [test.id() for test in flatten(suite)]
        report["loaded_ids"] = found
        if loader.errors or len(found) != 71 or sorted(found) != m["test_ids"]:
            raise ValueError("Loaded test identities differ from the closed selection")
        result = unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
        report.update(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                      skips=len(result.skipped),expected_failures=len(result.expectedFailures),
                      unexpected_successes=len(result.unexpectedSuccesses),terminal_states=state)
        ok = (result.wasSuccessful() and result.testsRun == 71 and len(state)==71
              and set(state)==selected and all(value=="PASS" for value in state.values())
              and not result.skipped and not result.expectedFailures and not result.unexpectedSuccesses)
        report["status"] = "TESTS_PASSED" if ok else "TESTS_FAILED"
        return 0 if ok else 1
    except BaseException as exc:
        report.update(status="WORKER_ERROR",error=type(exc).__name__+": "+str(exc),
                      traceback=traceback.format_exc(),terminal_states=state)
        traceback.print_exc()
        return 2
    finally:
        report["finished"] = timestamp()
        write_json(out / "worker_result.json",report)

def main():
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","run","worker","report"))
    parser.add_argument("--manifest",required=True)
    parser.add_argument("--product",required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--python-version",required=True)
    args = parser.parse_args()
    if args.action == "worker":
        return worker(args)
    out,product=Path(args.output).resolve(),Path(args.product).resolve()
    if out == product or product in out.parents:
        raise ValueError("Evidence directory must be outside product")
    if args.action == "report":
        found=False
        for name in ("prepare_result.json","worker_result.json","result.json"):
            path=out/name
            if path.is_file():
                raw=path.read_bytes()
                if len(raw)>2*1024*1024:raise ValueError("Report display limit")
                print("BEGIN "+name);print(raw.decode());print("END "+name);found=True
        for path in sorted((out/"commands").glob("*/*.log")):
            with path.open("rb") as stream:
                stream.seek(max(0,path.stat().st_size-12000))
                tail=stream.read().decode(errors="replace")
            print("BOUNDED_TAIL "+str(path.relative_to(out))+"\n"+tail)
        if not found or not (out/"result.json").is_file():
            raise ValueError("No final execution receipt; never PASS")
        return 0
    if args.action=="prepare":
        out.mkdir(parents=True,exist_ok=False)
    elif not (out/"prepared.json").is_file() or (out/"result.json").exists():
        raise ValueError("Missing prepared inputs or repeated execution attempt")
    result={"schema":"nabt.supplemental71.execution.v1","phase":args.action,
            "started":timestamp(),"product_head":HEAD,"product_tree":TREE,
            "harness_github_sha":os.environ.get("GITHUB_SHA"),
            "qualification":"NOT_GRANTED","status":"STARTED","no_production_promotion":True,
            "dependency_integrity_scope":"Publisher wheel hashes checked before force-installation; "
                "only dependency versions, not site-packages file bytes, compared after execution."}
    before=None;commands=None;exit_code=2
    try:
        m,inputs=checked_inputs(args.manifest)
        result["inputs"]=inputs
        result["python"]=python_identity(args.python_version)
        before=source_snapshot(product)
        write_json(out/(args.action+"_source_before.json"),before)
        env,adapter=child_environment(product);result["identity_adapter"]=adapter
        commands=Commands(product,out,m["limits"][args.action+"_seconds"] if args.action=="prepare"
                          else m["limits"]["tests_seconds"],m["limits"])
        if args.action=="prepare":
            work=out.parent/"work"
            work.mkdir(exist_ok=False)
            install_dependencies(product,out,work,m,commands,env,args.python_version)
            commands.run("bootstrap_lean",[sys.executable,product/"tools/bootstrap_lean.py",
                         "--destination",work/"lean"],env)
            lean=work/"lean/lean-4.34.1-linux/bin/lean"
            lake=work/"lean/lean-4.34.1-linux/bin/lake"
            commands.run("lean_version",[lean,"--version"],env)
            version_text=(out/"commands/lean_version/stdout.log").read_text().strip()
            if not version_text.startswith("Lean (version " + m["lean_version"] + ","):
                raise ValueError("Unexpected Lean version")
            commands.run("build_six_native",[lake,"--dir",product/"formal","build",
                         *m["native_executables"]],env)
            commands.run("fetch_qac",[sys.executable,product/m["sources"]["qac"]["fetcher"],
                         "--output",product/m["sources"]["qac"]["path"]],env)
            commands.run("fetch_lisan",[sys.executable,product/m["sources"]["lisan"]["fetcher"],
                         "--output",product/m["sources"]["lisan"]["path"]],env)
            prepared={"inputs":inputs,"manifest_blob":MANIFEST_BLOB,
                      "python_version":args.python_version,"tools":tool_snapshot(lean,lake,args.python_version),
                      "native":native_snapshot(product,m),"data":source_data(product,m),
                      "packages":packages(),"source_sha256":before["sha256"],
                      "lean":str(lean),"lake":str(lake)}
            write_json(out/"prepared.json",prepared)
            result["status"]="PREPARED_ONLY";exit_code=0
        else:
            preparation=json.loads((out/"prepare_result.json").read_text())
            if preparation["status"] != "PREPARED_ONLY" or preparation.get("source_unchanged") is not True or preparation.get("observer_error"):
                raise ValueError("Preparation has no accepted final identity receipt")
            prepared=json.loads((out/"prepared.json").read_text())
            if prepared["inputs"]!=inputs or prepared["source_sha256"]!=before["sha256"]:
                raise ValueError("Prepared source or harness identity changed")
            if prepared["python_version"]!=args.python_version:
                raise ValueError("Prepared interpreter mismatch")
            lean,lake=Path(prepared["lean"]),Path(prepared["lake"])
            for name,actual in (("tools",tool_snapshot(lean,lake,args.python_version)),
                                ("native",native_snapshot(product,m)),("data",source_data(product,m)),
                                ("packages",packages())):
                if actual!=prepared[name]:raise ValueError("Prepared "+name+" changed")
            write_json(out/"native_before.json",prepared["native"])
            write_json(out/"tools_before.json",prepared["tools"])
            commands.run("selected_71",[sys.executable,"-B",Path(__file__).resolve(),"worker",
                         "--manifest",Path(args.manifest).resolve(),"--product",product,
                         "--output",out,"--python-version",args.python_version],env)
            report=json.loads((out/"worker_result.json").read_text())
            if report["status"]!="TESTS_PASSED":raise ValueError("Worker did not pass all71")
            result["worker_result"]=regular(out/"worker_result.json")
            result["counts"]={key:report[key] for key in ("tests_run","failures","errors","skips","expected_failures","unexpected_successes")}
            result["test_outcome"]="71_PASS_NO_SKIP"
            result["status"]="PENDING_IDENTITY_CHECKS";exit_code=0
    except BaseException as exc:
        result.update(status="INCOMPLETE" if any(x in str(exc) for x in ("RESOURCE_LIMIT:","INTERRUPTED:")) else "FAILED",
                      error=type(exc).__name__+": "+str(exc),traceback=traceback.format_exc())
        traceback.print_exc();exit_code=2
    finally:
        result["commands"]=commands.records if commands else []
        result["finished"]=timestamp()
        try:
            after=source_snapshot(product)
            write_json(out/(args.action+"_source_after.json"),after)
            result["source_unchanged"]=before is not None and after==before
            if not result["source_unchanged"]:raise ValueError("Source identity changed")
            _,after_inputs=checked_inputs(args.manifest)
            if after_inputs!=result["inputs"]:raise ValueError("Harness inputs changed")
            if args.action=="run":
                tools_after=tool_snapshot(lean,lake,args.python_version)
                native_after=native_snapshot(product,m)
                write_json(out/"tools_after.json",tools_after)
                write_json(out/"native_after.json",native_after)
                result["tools_unchanged"]=tools_after==prepared["tools"]
                result["native_unchanged"]=native_after==prepared["native"]
                result["external_sources_unchanged"]=source_data(product,m)==prepared["data"]
                result["dependency_versions_unchanged"]=packages()==prepared["packages"]
                if not all(result[x] for x in ("tools_unchanged","native_unchanged",
                        "external_sources_unchanged","dependency_versions_unchanged")):
                    raise ValueError("Execution inputs changed")
            if exit_code==0 and args.action=="run":
                result["status"]="PASS_SELECTED_71"
                result["qualification"]="THIS_COHORT_ON_REPORTED_EXACT_PYTHON_ONLY"
        except BaseException as exc:
            result["observer_error"]=type(exc).__name__+": "+str(exc)
            result["status"]="INCOMPLETE"
            result["qualification"]="NOT_GRANTED"
            exit_code=2
        try:
            write_json(out/("prepare_result.json" if args.action=="prepare" else "result.json"),result)
        except BaseException:
            traceback.print_exc()
            print("FINAL_RECEIPT_WRITE_FAILED: no acceptance",file=sys.stderr,flush=True)
            exit_code=2
        print(json.dumps({"phase":args.action,"status":result["status"],
                          "qualification":result["qualification"],"exit":exit_code}),flush=True)
    return exit_code

if __name__=="__main__":
    raise SystemExit(main())
