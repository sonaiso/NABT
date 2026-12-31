"""Break the goal proof in an isolated checkout and require the make gate to fail."""
import argparse, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def run(lake,output):
    original=ROOT/'formal/Nabt/ComputedGoalContract.lean'
    before=hashlib.sha256(original.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix='nabt-goal-proof-mutation-') as name:
        isolated=Path(name)
        for file in ['Makefile','GNUmakefile','tools/check_axioms.py']:
            dst=isolated/file;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/file,dst)
        for file in (ROOT/'integrations').rglob('*.mk'):
            dst=isolated/file.relative_to(ROOT);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(file,dst)
        shutil.copytree(ROOT/'formal',isolated/'formal',ignore=shutil.ignore_patterns('.lake','toolchain'))
        shutil.copytree(ROOT/'formal/.lake/build/lib',isolated/'formal/.lake/build/lib')
        mutant=isolated/'formal/Nabt/ComputedGoalContract.lean'
        text=mutant.read_text()
        valid='theorem joinInfo_idempotent (a : Value) : joinInfo a a = a := by'
        assert valid in text
        # A real registered law is made false, not replaced with a syntax error.
        mutant.write_text(text.replace(valid,'theorem joinInfo_idempotent (a : Value) : joinInfo a a = vnot a := by',1))
        command=['make','fde-goals-proof','LAKE='+lake,'EVIDENCE_DIR='+str(isolated/'checks')]
        result=subprocess.run(command,cwd=isolated,text=True,capture_output=True,timeout=120)
        log=result.stdout+result.stderr
        output.parent.mkdir(parents=True,exist_ok=True)
        output.with_suffix('.log').write_text(log)
        rejected=result.returncode!=0 and 'ComputedGoalContract.lean' in log and ('error:' in log or 'unsolved goals' in log)
        assert rejected and 'Unknown identifier' not in log and 'unknown identifier' not in log, 'The corrupted registered theorem was not rejected as a false law'
    assert hashlib.sha256(original.read_bytes()).hexdigest()==before
    report={'schema':'nabt.goal-proof-mutation.v1','status':'PASSED','mutant_rejected':True,
            'registered_law':'Nabt.ComputedGoalContract.joinInfo_idempotent',
            'mutation':'joinInfo a a = a changed to joinInfo a a = vnot a',
            'gate':'make fde-goals-proof','included_in_make_check':True,
            'real_source_unchanged':True,'source_sha256':before,'exit_code':result.returncode}
    output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--lake',required=True);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();run(args.lake,args.output)
