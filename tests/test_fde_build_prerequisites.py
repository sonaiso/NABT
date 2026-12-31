"""Exercise Make scheduling from an empty build directory, including -j."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class FDEBuildPrerequisiteTests(unittest.TestCase):
    def test_both_targets_build_native_owners_before_any_unittest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'formal').mkdir()
            (root/'Makefile').write_text('include '+str(ROOT/'integrations/fde_goals.mk')+'\n')
            runner=root/'runner.py'
            runner.write_text('''import json,sys
from pathlib import Path
root=Path(__file__).parent
kind,*args=sys.argv[1:]
if kind=='lake':
    if args==['build','Nabt','ProofCatalogExport']:
        (root/'formal-built').touch()
    elif args==['env','lean','Nabt/ComputedGoalContract.lean']:
        assert (root/'formal-built').is_file(), 'imported formal modules were not built first'
    elif args==['build','linguisticTruth','licensedInference']:
        assert (root/'formal-built').is_file()
        (root/'native-built').touch()
    else:
        raise AssertionError(args)
elif args[:2]==['-m','unittest']:
    assert (root/'native-built').is_file(), 'unit tests ran before required native owners existed'
with (root/'commands.jsonl').open('a') as stream:
    stream.write(json.dumps([kind,*args])+'\\n')
''')
            execution=subprocess.run(['make','-j2','fde-sufficiency-test','fde-sufficiency-native',
                'LAKE='+sys.executable+' '+str(runner)+' lake',
                'PYTHON='+sys.executable+' '+str(runner)+' python',
                'EVIDENCE_DIR='+str(root/'evidence')],cwd=root,capture_output=True,text=True)
            self.assertEqual(execution.returncode,0,execution.stdout+execution.stderr)
            commands=[json.loads(line) for line in (root/'commands.jsonl').read_text().splitlines()]
            builds=[row for row in commands if row==['lake','build','linguisticTruth','licensedInference']]
            self.assertEqual(len(builds),1)
            self.assertEqual(sum(row[:3]==['python','-m','unittest'] for row in commands),3)


if __name__=='__main__':unittest.main()
