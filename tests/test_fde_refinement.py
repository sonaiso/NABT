"""Source-bound kernel checks; the Lean theorem supplies general semantics."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from itertools import product
import hashlib
import json
from tools import check_fde_refinement as binding
from nabt.cognitive_fde import verified_kernel as kernel

class FDERefinementTests(unittest.TestCase):
    def test_current_source_ast_matches_compiled_embedding(self):
        receipt=binding.verify_source_binding()
        self.assertEqual(receipt['status'],'SOURCE_AST_BOUND')
        self.assertFalse(receipt['full_python_plumbing_refinement'])

    def test_semantic_source_mutation_rejected_before_admission(self):
        source=binding.KERNEL.read_text().replace('return (value[1], value[0])','return (value[0], value[0])')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'kernel.py';path.write_text(source)
            with patch.object(binding,'KERNEL',path):
                with self.assertRaises(binding.BindingError): binding.verify_source_binding()

    def test_generic_parameters_outside_subset_rejected(self):
        source=binding.KERNEL.read_text().replace('def neg(value):','def neg[T](value):')
        with self.assertRaises(binding.BindingError): binding.extract(source)

    def test_parser_invalid_source_has_the_same_rejection_contract(self):
        source=binding.KERNEL.read_text()
        malformed=(source.replace('def neg(value):','def neg(value)',1),
                   source+'\n"unterminated\n', source+'\x00')
        for invalid in malformed:
            with self.subTest(source=repr(invalid[-40:])), self.assertRaises(binding.BindingError) as rejected:
                binding.extract(invalid)
            self.assertIsInstance(rejected.exception.__cause__,SyntaxError)

    def test_generic_parameters_rejected_under_python311_grammar(self):
        source=binding.KERNEL.read_text().replace('def neg(value):','def neg[T](value):')
        parse=binding.ast.parse
        with self.assertRaises(SyntaxError): parse(source,feature_version=(3,11))
        # Exercise the real older grammar, including on newer CI interpreters.
        with patch.object(binding.ast,'parse',side_effect=lambda text: parse(text,feature_version=(3,11))):
            with self.assertRaises(binding.BindingError) as rejected: binding.extract(source)
        self.assertIsInstance(rejected.exception.__cause__,SyntaxError)

    def test_top_level_effect_rejected(self):
        source=binding.KERNEL.read_text()+'\nprint("effect")\n'
        with self.assertRaises(binding.BindingError): binding.extract(source)

    def test_recursive_environment_substitution_rejected(self):
        source=binding.KERNEL.read_text().replace('fold(tree[1], environment, on_not','fold(tree[1], {}, on_not',1)
        with self.assertRaises(binding.BindingError): binding.extract(source)

    def test_changed_branch_is_extracted_as_changed_program(self):
        source=binding.KERNEL.read_text()
        changed=source.replace('return on_and(fold(tree[1]','return on_or(fold(tree[1]',1)
        self.assertNotEqual(binding.extract(source),binding.extract(changed))

    def test_parametric_fold_is_used_for_nonboolean_carrier(self):
        tree=('and',('not',('atom',0)),('or',('atom',1),('atom',2)))
        got=kernel.fold(tree,{0:'a',1:'b',2:'c'},lambda x:('N',x),lambda a,b:('A',a,b),lambda a,b:('O',a,b))
        self.assertEqual(got,('A',('N','a'),('O','b','c')))

    def test_one_environment_countermodel_to_explosion(self):
        environment={0:(True,True),1:(False,False)}
        self.assertEqual(kernel.evaluate(('atom',0),environment),(True,True))
        self.assertEqual(kernel.evaluate(('not',('atom',0)),environment),(True,True))
        self.assertEqual(kernel.evaluate(('atom',1),environment),(False,False))

    def test_goal_alternatives_against_independent_set_oracle(self):
        values=((False,False),(True,False),(False,True),(True,True))
        route_sets=(frozenset(),frozenset({0}),frozenset({1}),frozenset({0,1}))
        families=[()]+[(r,) for r in route_sets]+list(product(route_sets,repeat=2))
        for dependencies in product(values,repeat=2):
            clean_ids={i for i,value in enumerate(dependencies) if value==(True,False)}
            for family in families:
                plans=[[dependencies[i] for i in sorted(route)] for route in family]
                for value,current,verified in product(values,(False,True),(False,True)):
                    expected=(current and verified and value==(True,False) and
                              bool({route for route in family if route<=clean_ids}))
                    self.assertIs(kernel.goal_complete(value,plans,current,verified),expected)

    def test_goal_empty_family_differs_from_direct_empty_plan(self):
        self.assertFalse(kernel.goal_complete((True,False),[],True,True))
        self.assertTrue(kernel.goal_complete((True,False),[[]],True,True))

    def test_goal_alternatives_are_not_dependency_union(self):
        self.assertTrue(kernel.goal_complete((True,False),[[(True,False)],[(False,False)]],True,True))
        self.assertFalse(kernel.goal_complete((True,False),[[(True,False),(False,False)]],True,True))

    def test_goal_guard_and_plan_mutations_rejected_by_extractor(self):
        source=binding.KERNEL.read_text()
        mutations=(
            ('return current and verified and clean(value)','return current and clean(value)'),
            ('return all_clean(plans[0]) or alternatives_ready','return all_clean(plans[0]) and alternatives_ready'),
            ('if not values:\n        return True','if not values:\n        return False'),
            ('if not plans:\n        return False','if not plans:\n        return True'),
            ('all_clean(values[1:])','all_clean(values[2:])'),
        )
        for before,after in mutations:
            with self.subTest(mutation=after),self.assertRaises(binding.BindingError):
                binding.extract(source.replace(before,after,1))

    def test_goal_clean_mutation_is_extracted_as_different_program(self):
        source=binding.KERNEL.read_text()
        changed=source.replace('return value[0] and not value[1]','return value[0] or not value[1]')
        self.assertNotEqual(binding.extract(source)['goal_clean'],binding.extract(changed)['goal_clean'])

    def test_historical_binding_replays_with_its_exact_installed_extractor(self):
        from tools import check_fde_refinement_v0_3 as historical
        archive=binding.ROOT/'evidence/fde_method_v1/audit_v0_3'
        manifest=json.loads((archive/'manifest.json').read_text())
        def asset(key):
            record=manifest['files'][key]
            raw=(archive/record['path']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),record['sha256'])
            return raw
        installed=Path(historical.__file__).read_bytes()
        self.assertEqual(hashlib.sha256(installed).hexdigest(),manifest['files']['extractor']['sha256'])
        source=asset('python_kernel').decode()
        generated,receipt=historical.generated_source(source)
        self.assertEqual(generated,asset('source_lean').decode())
        recorded=json.loads(asset('source_binding'))
        self.assertTrue(all(recorded[key]==value for key,value in receipt.items()))
        with self.assertRaises(binding.BindingError):
            binding.extract(source)

    def test_changed_installed_historical_extractor_cannot_grant_binding(self):
        from tools.cognitive_fde import method_profile
        from tools import check_fde_refinement_v0_3 as historical
        manifest=method_profile._manifest()
        self.assertTrue(method_profile._check_source_binding(manifest))
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'tools').mkdir()
            (root/'tools/check_fde_refinement_v0_3.py').write_bytes(
                Path(historical.__file__).read_bytes()+b'\n# changed installed checker\n')
            with patch.object(method_profile,'ROOT',root):
                self.assertFalse(method_profile._check_source_binding(manifest))

if __name__=='__main__': unittest.main()
