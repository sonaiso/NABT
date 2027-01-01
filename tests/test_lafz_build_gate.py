"""Lightweight build-contract regressions; no Lean/native process is executed."""
from copy import deepcopy
from pathlib import Path
import ast
import json
import os
import re
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

from tools import check_a116_packing_refinement as packing
from tools import check_lafz_raw_cells as raw_check

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / 'integrations/lafz_binary_bridge.mk'


def reachable_modules(root_module='Nabt'):
    pending=[root_module]; visited=set()
    while pending:
        module=pending.pop()
        if module in visited: continue
        visited.add(module)
        path=ROOT/'formal'/Path(*module.split('.')).with_suffix('.lean')
        if not path.is_file(): continue
        pending.extend(name for name in re.findall(r'^import (\S+)\s*$',path.read_text(),re.M)
                       if name=='Nabt' or name.startswith('Nabt.'))
    return visited


class LafzBuildContract(unittest.TestCase):
    def dry_recipe(self,target):
        # -n prints commands only. This file has no recursive make or shell expansion.
        result=subprocess.run(['make','--no-print-directory','-n','-f',str(GATE),target,
            'LAKE=LEAN_PLACEHOLDER','PYTHON=PYTHON_PLACEHOLDER','EVIDENCE_DIR=receipt_fixture'],
            cwd=ROOT,text=True,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        return result.stdout.splitlines()
    def test_public_root_includes_required_bridge_gate(self):
        self.assertIn('include integrations/lafz_binary_bridge.mk',(ROOT/'GNUmakefile').read_text().splitlines())
        for target in ('check','io-gateway-native'):
            lines=self.dry_recipe(target)
            self.assertTrue(any('--check-mutation' in line for line in lines))
            self.assertTrue(any('tools.check_lafz_raw_cells --lake' in line for line in lines))
            self.assertTrue(any('tools/check_axioms.py' in line for line in lines))
    def test_tests_cannot_precede_proof_refinement_and_axiom_audit(self):
        lines=self.dry_recipe('lafz-binary-test')
        position=lambda pattern:next(i for i,line in enumerate(lines) if pattern in line)
        self.assertLess(position('build Nabt'),position('--check-mutation'))
        self.assertLess(position('check_a116_packing_refinement.py'),position('check_a116_unpack_refinement.py'))
        self.assertLess(position('check_a116_unpack_refinement.py'),position('tools.check_lafz_raw_cells --lake'))
        self.assertIn('--check-comparison',lines[position('check_a116_unpack_refinement.py')])
        self.assertLess(position('--check-mutation'),position('tools.check_lafz_raw_cells --lake'))
        self.assertLess(position('tools.check_lafz_raw_cells --lake'),position('tools/check_axioms.py'))
        self.assertLess(position('tools/check_axioms.py'),position('-m unittest'))
        self.assertNotIn('--write-source','\n'.join(lines))
    def test_native_semantic_gate_builds_original_owners_and_requires_execution(self):
        for target in ('check', 'io-gateway-native', 'lafz-semantic-native'):
            lines = self.dry_recipe(target)
            build = next(i for i, line in enumerate(lines) if 'build linguisticTruth lexicalDenotation' in line)
            run = next(i for i, line in enumerate(lines) if 'NABT_RUN_RESIDUALS_NATIVE=1' in line)
            self.assertLess(build, run)
            self.assertIn('tests.test_semantic_projection_residuals.NativeSemanticResiduals', lines[run])
    def test_every_configured_test_module_exists(self):
        lines=self.dry_recipe('lafz-binary-test')
        modules=re.findall(r'\btests\.[A-Za-z_0-9]+','\n'.join(lines))
        self.assertTrue(modules)
        for module in modules:
            self.assertTrue((ROOT/Path(*module.split('.')).with_suffix('.py')).is_file(),module)
        self.assertIn('tests.test_orchestration_semantic_projection',modules)
    def test_required_proof_modules_are_reachable_from_default_library(self):
        required={'Nabt.A116Packing','Nabt.A116PackingPythonSemantics',
                  'Nabt.A116PackingPythonSource','Nabt.A116PackingPython',
                  'Nabt.A116UnpackSemantics','Nabt.A116UnpackSource','Nabt.A116UnpackProof',
                  'Nabt.A116UnpackCorrectness','Nabt.A116UnpackValue','Nabt.A116UnpackDeterminism',
                  'Nabt.A116UncheckedDecode','Nabt.A116DigitUnique','Nabt.A116PackedPayload','Nabt.A116Roundtrip',
                  'Nabt.LafzRawCells','Nabt.LafzSemanticBridge'}
        self.assertLessEqual(required,reachable_modules())
    def test_new_theorems_are_in_the_single_manifest_and_enforcing_audit(self):
        manifest=json.loads((ROOT/'formal/theorems.json').read_text())['theorems']
        audit=re.findall(r'``(Nabt\.[\w.\']+)',(ROOT/'formal/Audit.lean').read_text())
        self.assertEqual(audit,manifest);self.assertEqual(len(manifest),len(set(manifest)))
        for module in ('A116Packing','A116PackingPython','LafzRawCells','LafzSemanticBridge'):
            declared=re.findall(r'^theorem (\w+)',(ROOT/f'formal/Nabt/{module}.lean').read_text(),re.M)
            self.assertTrue(declared,module)
            for name in declared:self.assertIn('Nabt.'+module+'.'+name,manifest)
    def test_retained_exporter_and_model_match_reviewed_current_sources(self):
        self.assertEqual(raw_check.digest(ROOT/'formal/Nabt/LafzRawCells.lean'),raw_check.MODEL_SHA256)
        self.assertEqual(raw_check.digest(ROOT/'formal/ExportLafzRawCells.lean'),raw_check.EXPORTER_SHA256)
        self.assertEqual(packing.verify_source_binding()['status'],'SOURCE_AST_BOUND')


class ASTVersionNormalization(unittest.TestCase):
    def versions(self):
        old=ast.parse('def helper(x):\n    return x + 1\n')
        new=deepcopy(old)
        for node in ast.walk(old):
            if isinstance(node,ast.FunctionDef):
                node._fields=tuple(n for n in node._fields if n!='type_params')
                if hasattr(node,'type_params'):delattr(node,'type_params')
        for node in ast.walk(new):
            if isinstance(node,ast.FunctionDef):
                if 'type_params' not in node._fields:node._fields=(*node._fields,'type_params')
                node.type_params=[]
        return old,new
    def test_missing_and_empty_type_parameters_have_one_host_identity(self):
        old,new=self.versions()
        self.assertEqual(packing.stable_ast(old),packing.stable_ast(new))
        self.assertEqual(packing.host_digest(old),packing.host_digest(new))
    def test_nonempty_generic_parameters_are_never_erased(self):
        old,new=self.versions();new.body[0].type_params=[ast.Name(id='T',ctx=ast.Load())]
        self.assertNotEqual(packing.host_digest(old),packing.host_digest(new))
    def test_normalization_keeps_executable_changes(self):
        old,new=self.versions();new.body[0].body[0].value.right.value=2
        self.assertNotEqual(packing.host_digest(old),packing.host_digest(new))
    def test_bool_and_integer_constants_remain_distinct_in_digest(self):
        self.assertNotEqual(packing.host_digest(ast.parse('FLAG = True')),packing.host_digest(ast.parse('FLAG = 1')))
    def test_source_binding_stays_exact_despite_abstract_version_normalization(self):
        source=packing.SOURCE.read_text();generated,_=packing.generate(source)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'Source.lean';path.write_text(generated+'\n-- changed binding artifact\n')
            with patch.object(packing,'GENERATED',path),self.assertRaises(packing.BindingError):
                packing.verify_source_binding()

class CurrentComparisonFailureControls(unittest.TestCase):
    def fixture_root(self,tmp):
        root=Path(tmp)/'root'
        paths=[f'formal/Nabt/{name}.lean' for name in raw_check.MODULES]
        paths+=['formal/ExportLafzRawCells.lean','src/nabt/lafz_raw_cells.py','tools/check_lafz_raw_cells.py']
        for relative in paths:
            path=root/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((ROOT/relative).read_bytes())
        return root
    def run_stub(self,root,out,*,build_rc=0,export_rc=0,change_source=False,timeout=False,compare_ok=False):
        def subprocess_stub(argv,**kwargs):
            if timeout:raise subprocess.TimeoutExpired(argv,1)
            is_export='--run' in argv
            if is_export:
                kwargs['stdout'].write('invalid export\n');kwargs['stdout'].flush()
                if change_source:
                    path=root/'src/nabt/lafz_raw_cells.py';path.write_bytes(path.read_bytes()+b'\n# changed\n')
            return types.SimpleNamespace(returncode=export_rc if is_export else build_rc)
        with patch.object(raw_check,'ROOT',root),patch.object(raw_check,'__file__',str(root/'tools/check_lafz_raw_cells.py')):
            with patch.object(raw_check.subprocess,'run',side_effect=subprocess_stub) as process:
                if compare_ok:
                    with patch.object(raw_check,'compare_rows',return_value={'finite_cases':1241,'distinct_inputs':1237,'projected':1,'deferred':1240}):
                        result=raw_check.run_current('fake-lake',out)
                else: result=raw_check.run_current('fake-lake',out)
        return result,process
    def test_failed_build_blocks_export_and_cannot_leave_pass_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            with self.assertRaisesRegex(ValueError,'LEAN_COMMAND_FAILED:build'):
                self.run_stub(root,out,build_rc=9)
            receipt=json.loads((out/'result.json').read_text())
            self.assertEqual(receipt['status'],'FAILED');self.assertEqual(len(receipt['commands']),1)
            self.assertFalse((out/'export.stdout').exists())
    def test_failed_export_is_not_reinterpreted_as_a_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            with self.assertRaisesRegex(ValueError,'LEAN_COMMAND_FAILED:export'):
                self.run_stub(root,out,export_rc=8)
            receipt=json.loads((out/'result.json').read_text())
            self.assertEqual(receipt['status'],'FAILED');self.assertEqual(receipt['commands'][-1]['exit_code'],8)
    def test_zero_exit_with_bad_export_still_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            with self.assertRaisesRegex(ValueError,'FINITE_CASE_INVENTORY_CHANGED'):
                self.run_stub(root,out)
            self.assertEqual(json.loads((out/'result.json').read_text())['status'],'FAILED')
    def test_current_source_change_blocks_result_even_after_successful_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED_DURING_RUN'):
                self.run_stub(root,out,change_source=True,compare_ok=True)
            self.assertEqual(json.loads((out/'result.json').read_text())['status'],'FAILED')
    def test_timeout_does_not_become_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            with self.assertRaises(subprocess.TimeoutExpired):self.run_stub(root,out,timeout=True)
            self.assertEqual(json.loads((out/'result.json').read_text())['status'],'FAILED')
    def test_preexisting_receipt_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence';out.mkdir();sentinel=out/'result.json'
            sentinel.write_text('old immutable record\n')
            with self.assertRaises(FileExistsError):self.run_stub(root,out)
            self.assertEqual(sentinel.read_text(),'old immutable record\n')
    def test_success_has_narrow_claims_and_fresh_source_pair(self):
        # Command and row checker are explicit dependency stubs in this control test.
        with tempfile.TemporaryDirectory() as tmp:
            root=self.fixture_root(tmp);out=Path(tmp)/'evidence'
            receipt,process=self.run_stub(root,out,compare_ok=True)
            self.assertEqual(process.call_count,2)
            self.assertEqual(receipt['status'],'PASSED_FINITE_CURRENT_SOURCE')
            self.assertEqual(receipt['source_before'],receipt['source_after'])
            for flag in ('general_python_refinement','utf8_decoder_proved','axioms_audited_by_this_command','ntp_admission_granted'):
                self.assertIs(receipt[flag],False)
            self.assertEqual(receipt['semantic_authority'],'NONE')


class MakeFailurePropagation(unittest.TestCase):
    def test_any_required_proof_step_failure_prevents_test_stage(self):
        # Only this temporary command stub executes; no Lake/Lean/Python gate runs.
        script='''#!/usr/bin/env python3
import json,os,subprocess,sys
args=sys.argv[1:]
if args[0]=='env':sys.exit(subprocess.run(args[1:]).returncode)
if args[0]=='build':stage='build'
elif any(a.endswith('check_a116_unpack_refinement.py') for a in args):stage='unpack'
elif '--check-mutation' in args:stage='mutation'
elif 'tools.check_lafz_raw_cells' in args:stage='raw'
elif any(a.endswith('check_axioms.py') for a in args):stage='axioms'
elif 'unittest' in args:stage='tests'
else:raise SystemExit('unexpected command '+repr(args))
with open(os.environ['GATE_LOG'],'a') as f:f.write(stage+'\\n')
sys.exit(7 if stage==os.environ.get('FAIL_STAGE') else 0)
'''
        order=['build','mutation','unpack','raw','axioms','tests']
        for failed in order[:-1]:
            with self.subTest(failed=failed),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);(base/'formal').mkdir();command=base/'stub';command.write_text(script);command.chmod(0o700)
                log=base/'calls.log'
                result=subprocess.run(['make','--no-print-directory','-f',str(GATE),'lafz-binary-test',
                    'LAKE='+str(command),'PYTHON='+str(command),'EVIDENCE_DIR=fixture'],cwd=base,
                    env={**os.environ,'GATE_LOG':str(log),'FAIL_STAGE':failed},capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(log.read_text().splitlines(),order[:order.index(failed)+1])


class PackingMutationFailureControls(unittest.TestCase):
    def run_stub(self,tmp,responses):
        root=Path(tmp);build=root/'formal/.lake/build/lib/lean/Nabt';build.mkdir(parents=True)
        for name in ['A116Packing','A116PackingPythonSemantics','A116PackingPython']:
            (build/(name+'.olean')).write_bytes(b'fixture object, not Lean bytecode')
        proof=root/'formal/Nabt/A116PackingPython.lean';proof.parent.mkdir(parents=True)
        proof.write_bytes((ROOT/'formal/Nabt/A116PackingPython.lean').read_bytes())
        with patch.object(packing,'ROOT',root),patch.object(packing.shutil,'which',return_value='not-executed-lean'):
            with patch.object(packing.subprocess,'run',side_effect=responses) as process:
                result=packing.check_mutation()
        return result,process
    @staticmethod
    def response(code,output=''):
        return types.SimpleNamespace(returncode=code,stdout=output,stderr='')
    def test_mutant_must_compile_before_negative_proof_counts(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaisesRegex(packing.BindingError,'mutant source failed before proof'):
            self.run_stub(tmp,[self.response(1,'unrelated parser failure')])
    def test_missing_lean_is_not_a_skipped_success(self):
        with patch.object(packing.shutil,'which',return_value=None),self.assertRaisesRegex(packing.BindingError,'Lean must be available'):
            packing.check_mutation()
    def test_proof_success_cannot_count_as_mutation_rejection(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaisesRegex(packing.BindingError,'mutation was not rejected'):
            self.run_stub(tmp,[self.response(0),self.response(0)])
    def test_unrelated_proof_failure_cannot_count_as_refinement_counterexample(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaisesRegex(packing.BindingError,'mutation was not rejected'):
            self.run_stub(tmp,[self.response(0),self.response(1,'unknown module')])
    def test_expected_refinement_failure_shape_is_retained(self):
        diagnostic='error: Tactic `rfl` failed\nexecuteOnce extractedCode b w a\npythonStep b w a'
        with tempfile.TemporaryDirectory() as tmp:
            result,process=self.run_stub(tmp,[self.response(0),self.response(1,diagnostic)])
            self.assertEqual(process.call_count,2)
            self.assertEqual(result['status'],'REJECTED_BY_LEAN_REFINEMENT')
            self.assertEqual(result['proof_exit_code'],1)
            self.assertEqual(result['diagnostics'],diagnostic)

if __name__=='__main__':unittest.main()
