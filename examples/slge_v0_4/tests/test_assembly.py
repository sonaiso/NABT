import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assembly import AssemblyError, SLGEAssembly
from process_runtime import Scope
from slge import ContractViolation

SCOPE = Scope("education", "fixture", "actual", "v0.3", "UTC", "amman", "classroom-1")


class AssemblyTests(unittest.TestCase):
    def run_assembled(self, source, inputs):
        return SLGEAssembly(SCOPE).compile_and_run(source, inputs)

    def test_compiler_and_runtime_are_assembled_end_to_end(self):
        source = "x: Input[int]\ny: Input[int]\nresult: int\nresult = x * x + y * y\n"
        result = self.run_assembled(source, {"x": 3, "y": 4})
        self.assertEqual(result.result, 25)
        self.assertIn(result.output_node, result.graph["nodes"])
        node = result.graph["nodes"][result.output_node]
        self.assertEqual(node["status"], "COMPUTED")
        self.assertEqual(node["value"], 25)
        self.assertTrue(node["trace"]["rule_id"].startswith("integer-"))

    def test_branch_and_bounded_loop_lower_into_process_graph(self):
        source = (
            "x: Input[int]\ntotal: int = 0\nresult: int\n"
            "for i in range(1, 4):\n    total = total + i\n"
            "if x > 2:\n    result = total + x\n"
            "else:\n    result = total - x\n"
        )
        result = self.run_assembled(source, {"x": 5})
        self.assertEqual(result.result, 11)
        self.assertEqual(result.control_trace[0]["iterations"], 3)
        self.assertEqual(result.control_trace[1]["branch"], "then")
        self.assertIn("phi:result", result.output_node)

    def test_false_branch_is_recorded_and_selected(self):
        source = "x: Input[int]\nresult: int\nif x > 2:\n    result = 1\nelse:\n    result = 9\n"
        result = self.run_assembled(source, {"x": 1})
        self.assertEqual(result.result, 9)
        self.assertEqual(result.control_trace[0]["branch"], "else")

    def test_boolean_gate_remains_typed(self):
        source = "x: Input[bool]\nresult: bool\nresult = not x\n"
        result = self.run_assembled(source, {"x": False})
        self.assertIs(result.result, True)

    def test_runtime_input_types_are_exact(self):
        source = "x: Input[int]\nresult: int\nresult = x + 1\n"
        with self.assertRaises(AssemblyError):
            self.run_assembled(source, {"x": True})

    def test_unsupported_operations_fail_closed(self):
        source = "x: Input[int]\nresult: int\nresult = x // 0\n"
        with self.assertRaises(ContractViolation):
            self.run_assembled(source, {"x": 1})


if __name__ == "__main__":
    unittest.main()
