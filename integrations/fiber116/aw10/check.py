"""Self-contained replay. Work on a scratch copy; never rewrite supplied weights."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import numpy as np

D=Path(__file__).resolve().parent


def compare(a,b,where):
    if type(a)!=type(b):
        raise ValueError(where)
    if isinstance(a,dict) and a.keys()==b.keys():
        for key in a:
            compare(a[key],b[key],where+'/'+key)
    elif isinstance(a,list) and len(a)==len(b):
        for i,(x,y) in enumerate(zip(a,b)):
            compare(x,y,where+'/'+str(i))
    elif isinstance(a,float) and np.isclose(a,b,rtol=1.e-7,atol=1.e-9):
        return
    elif a!=b:
        raise ValueError(where)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--lean',action='store_true')
    cli.add_argument('--refit',action='store_true')
    cli.add_argument('--corpus',type=Path)
    args=cli.parse_args()
    if not __debug__:
        raise ValueError('Do not disable assertions')
    for name,digest in json.loads((D/'checksums.json').read_bytes()).items():
        if Path(name).name!=name or sha256((D/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Changed input: '+name)
    with TemporaryDirectory() as root:
        dst=Path(root)/'lab'
        shutil.copytree(D,dst,ignore=shutil.ignore_patterns('__pycache__','.git'))
        env=dict(os.environ,PYTHONPATH='',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
        def run(script,*argv):
            p=subprocess.run([sys.executable,'-B',script+'.py',*argv],env=env,cwd=dst,
                             capture_output=True,text=True)
            if p.returncode:
                raise RuntimeError(script+'\n'+p.stdout+p.stderr)
            print('OK',script)
            return p.stdout
        if args.refit:
            run('reader','--train')
            with np.load(D/'weights.npz') as original, np.load(dst/'weights.npz') as fit:
                for key in original.files:
                    if original[key].dtype.kind=='f':
                        np.testing.assert_allclose(original[key],fit[key],rtol=1.e-7)
                    else:
                        np.testing.assert_array_equal(original[key],fit[key])
        run('test_lab')
        run('gates')
        run('experiment')
        run('distill')
        run('joint','--fit')
        run('challenge')
        run('relative','--fit','--evaluate')
        if args.lean:
            proof=json.loads(run('proofcheck'))
            pin=json.loads((D/'proof.json').read_bytes())
            proof.pop('version')
            pin.pop('version')
            compare(proof,pin,'proof')
        if args.corpus:
            home=args.corpus.resolve()
            pud=home/'pud/ar_pud-ud-test.conllu'
            padt=home/'padt/ar_padt-ud-test.conllu'
            tr=home/'padt/ar_padt-ud-train.conllu'
            run('open_arabic','verify',tr,pud)
            run('pud_force',pud,padt)
            run('transfer_force','verify',tr,pud,padt)
        for path in D.glob('*.json'):
            compare(json.loads(path.read_bytes()),json.loads((dst/path.name).read_bytes()),path.name)
        print('Frozen results agree. Research only. No production authority.')


if __name__=='__main__':
    main()
