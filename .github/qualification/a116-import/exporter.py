#!/usr/bin/env python3
"""Export only the reviewed repair candidate; never issue release authority."""
import argparse, base64, hashlib, json, os, stat, subprocess, sys
from pathlib import Path

HEAD = "3c269706fd8e51a63a2e2cfdd549b654db337b00"
TREE = "2691caf44afe50bbb01d044dd34703fcdb2dcdc9"
MODIFIED = {
    "tests/test_a116_unpack_refinement.py",
    "tests/test_computed_bridge_successor.py",
    "tools/computed_bridge_successor.py",
    "tools/interpretive_links_regression.py",
}
ADDED = {
    "evidence/computed_bridge_v1/a116_import_before_v11.tar.gz",
    "evidence/computed_bridge_v1/a116_import_v11.json",
    "evidence/computed_bridge_v1/runtime_migration_v11.json",
    "evidence/computed_bridge_v1/oracle_dependency_freeze_v16.json",
    "evidence/computed_bridge_v1/a116_import_failures_v11/native_gateway.log",
    "evidence/computed_bridge_v1/a116_import_failures_v11/failure_record.json",
}
def git(*args):
    return subprocess.check_output(["git", *args], timeout=60)
def names(raw):
    return {os.fsdecode(x) for x in raw.split(b"\0") if x}
def row(name):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(Path.cwd().resolve()):
        raise ValueError("Not a regular candidate file: " + name)
    data = p.read_bytes()
    return {"path": name, "bytes": len(data), "mode": oct(stat.S_IMODE(p.stat().st_mode)),
            "sha256": hashlib.sha256(data).hexdigest(),
            "git_blob": hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest(),
            "encoding": "base64", "content": base64.b64encode(data).decode("ascii")}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--snapshot-only", action="store_true")
    args=ap.parse_args()
    out=args.output.resolve()
    root=Path.cwd().resolve()
    if root in out.parents or root==out:
        raise ValueError("Export must stay outside the product")
    out.mkdir(parents=True, exist_ok=True)
    if args.snapshot_only:
        if git("rev-parse","HEAD").decode().strip()!=HEAD or git("rev-parse","HEAD^{tree}").decode().strip()!=TREE:
            raise ValueError("Base identity changed before tests")
        if names(git("diff","--name-only","-z","HEAD","--"))!=MODIFIED or names(git("ls-files","--others","--exclude-standard","-z"))!=ADDED:
            raise ValueError("Unexpected candidate paths before tests")
        rows=[{k:v for k,v in row(p).items() if k!="content"} for p in sorted(MODIFIED|ADDED)]
        if any(r["mode"]!="0o644" for r in rows):
            raise ValueError("Unexpected candidate mode before tests")
        with (out/"candidate_before_tests.json").open("x",encoding="utf-8") as stream:
            stream.write(json.dumps(rows,sort_keys=True,indent=2)+"\n")
        print(json.dumps({"scope":"PRETEST_SOURCE_IDENTITY_ONLY","files":len(rows)}),flush=True)
        return 0
    result={"schema":"nabt.a116-import-repair-candidate.v1", "status":"UNQUALIFIED",
            "base_head":HEAD,"base_tree":TREE,"harness_head":os.environ.get("GITHUB_SHA"),
            "run_id":os.environ.get("GITHUB_RUN_ID"),"run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),
            "release_approval":False,"semantic_authority_promoted":False,
            "scope":"Reviewed uncommitted candidate on pinned base; not release qualification or a GitHub check on a new product commit",
            "errors":[],"files":[]}
    try:
        if git("rev-parse","HEAD").decode().strip()!=HEAD or git("rev-parse","HEAD^{tree}").decode().strip()!=TREE:
            raise ValueError("Base identity changed")
        changed=names(git("diff","--name-only","-z","HEAD","--"))
        added=names(git("ls-files","--others","--exclude-standard","-z"))
        result["changed_tracked"]=sorted(changed)
        result["added_untracked"]=sorted(added)
        if changed!=MODIFIED or added!=ADDED:
            raise ValueError("Candidate changes differ from the closed reviewed inventory")
        original="evidence/a116_unpack_roundtrip_v1/source_imports.json"
        if Path(original).read_bytes()!=git("show",HEAD+":"+original):
            raise ValueError("Historical source imports changed")
        pipeline=json.loads((out/"tests.pipeline.json").read_text())
        result["test_pipeline"]=pipeline
        if set(pipeline)!={"python","tee"} or any(type(v) is not int or v!=0 for v in pipeline.values()):
            raise ValueError("Test execution or raw-log retention failed")
        test_code=int((out/"tests.exit_code").read_text().strip())
        result["selected_tests_exit_code"]=test_code
        if test_code!=0:
            raise ValueError("Selected candidate tests did not pass")
        from tools import interpretive_links_regression as oracle
        deps=oracle.check_dependencies()
        result["dependency_freeze_sha256"]=deps["sha256"]
        result["dependency_count"]=len(deps["files"])
        result["files"]=[row(p) for p in sorted(MODIFIED|ADDED)]
        tested=json.loads((out/"candidate_before_tests.json").read_text())
        observed=[{k:v for k,v in r.items() if k!="content"} for r in result["files"]]
        if tested!=observed:
            raise ValueError("Candidate bytes or modes changed during selected tests")
        if git("rev-parse","HEAD").decode().strip()!=HEAD or git("rev-parse","HEAD^{tree}").decode().strip()!=TREE:
            raise ValueError("Base identity changed after tests")
        result["candidate_identity_sha256"]=hashlib.sha256(
            json.dumps([{k:r[k] for k in ("path","mode","bytes","sha256","git_blob")} for r in result["files"]],
                       sort_keys=True,separators=(",",":")).encode()).hexdigest()
        result["status"]="CANDIDATE_SELECTED_CHECKS_PASS"
    except Exception as exc:
        result["errors"].append(type(exc).__name__+": "+str(exc))
        result["files"]=[]
        result["missing_files"]=[]
        for name in sorted(MODIFIED|ADDED):
            if not Path(name).exists():
                result["missing_files"].append(name)
                continue
            try:
                result["files"].append(row(name))
            except Exception as retention_error:
                result["errors"].append("retain "+name+": "+repr(retention_error))
    path=out/"candidate_bundle.json"
    with path.open("x",encoding="utf-8") as stream:
        stream.write(json.dumps(result,sort_keys=True,ensure_ascii=True,indent=2)+"\n")
    summary={k:v for k,v in result.items() if k!="files"}
    summary["file_count"]=len(result["files"])
    print("NABT_CANDIDATE_SUMMARY "+json.dumps(summary,sort_keys=True),flush=True)
    for item in result["files"]:
        print("NABT_CANDIDATE_FILE "+json.dumps(item,sort_keys=True),flush=True)
    return 0 if result["status"]=="CANDIDATE_SELECTED_CHECKS_PASS" else 1
if __name__=="__main__":
    sys.path.insert(0,str(Path.cwd().resolve()))
    raise SystemExit(main())
