import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from slge import (
    ContractViolation,
    ParseError,
    TypeCheckError,
    compile_source,
    execute,
    run_source,
)


SAMPLE = """
a: Input[int]
b: Input[int]
total: int = 0
result: int
for i in range(1, 4):
    total = total + i
if a > b:
    result = total + a
else:
    result = total + b
"""


class AlgebraicLanguageTests(unittest.TestCase):
    def test_compile_to_graph_and_execute_branch_loop(self):
        out = run_source(SAMPLE, {"a": 5, "b": 3})
        self.assertEqual(out["result"], 11)
        graph = out["graph"]
        self.assertEqual(graph["output"], {"name": "result", "type": "int"})
        self.assertIn("for_range", [s["op"] for s in graph["statements"]])

    def test_other_branch_executes(self):
        out = run_source(SAMPLE, {"a": 1, "b": 9})
        self.assertEqual(out["result"], 15)

    def test_boolean_is_not_integer(self):
        source = "x: Input[bool]\nresult: int\nresult = x + 1\n"
        with self.assertRaises(TypeCheckError):
            compile_source(source)

    def test_static_division_by_zero_rejected(self):
        source = "result: int\nresult = 4 // 0\n"
        with self.assertRaises(ContractViolation):
            compile_source(source)

    def test_dynamic_division_guard(self):
        source = "x: Input[int]\nresult: int\nresult = 4 // x\n"
        p = compile_source(source)
        with self.assertRaises(ContractViolation):
            execute(p, {"x": 0})

    def test_uninitialized_read_rejected(self):
        source = "x: int\nresult: int\nresult = x + 1\n"
        with self.assertRaises(TypeCheckError):
            compile_source(source)

    def test_result_must_be_assigned_on_both_branches(self):
        source = (
            "x: Input[bool]\nresult: int\n"
            "if x:\n    result = 1\n"
            "else:\n    pass\n"
        )
        with self.assertRaises(TypeCheckError):
            compile_source(source)

    def test_unbounded_or_dynamic_range_rejected(self):
        source = "n: Input[int]\nresult: int\nresult = 0\nfor i in range(n):\n    result = result + 1\n"
        with self.assertRaises(TypeCheckError):
            compile_source(source)

    def test_loop_bound_limit(self):
        source = "result: int\nresult = 0\nfor i in range(20):\n    result = result + 1\n"
        with self.assertRaises(ContractViolation):
            compile_source(source, max_loop_iterations=10)

    def test_import_is_not_in_language(self):
        with self.assertRaises(ParseError):
            compile_source("import os\n")

    def test_input_contract_is_exact_and_typed(self):
        p = compile_source("x: Input[int]\nresult: int\nresult = x * 2\n")
        with self.assertRaises(ContractViolation):
            execute(p, {"x": True})
        with self.assertRaises(ContractViolation):
            execute(p, {"x": 3, "other": 8})


if __name__ == "__main__":
    unittest.main()
