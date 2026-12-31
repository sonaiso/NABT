"""Source-bound kernel checks; the Lean theorem supplies general semantics."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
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

if __name__=='__main__': unittest.main()
