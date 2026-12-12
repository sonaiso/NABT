"""Run every installed operation adapter through NTP's public replay gate.

This finite application-conformance gate checks the executable boundary and
its obligations. It deliberately does not claim a universal Python-to-Lean
refinement proof.
"""
from copy import deepcopy
import unittest

from tools.grammar_catalog import gateway
from tools.grammar_catalog.operation_runtime import specifications
from tools.grammar_catalog import composition_application_contracts as contracts


class InstalledApplicationContracts(unittest.TestCase):
    def test_every_installed_operation_satisfies_gateway_contract_and_replays(self):
        installed = specifications()
        contracts.validate_case_coverage()
        self.assertEqual(set(installed), contracts.installed_operation_ids())

        lesson_report = None
        for operation in sorted(installed):
            with self.subTest(operation=operation):
                inputs = contracts.APPLICATION_CASES[operation]
                request = contracts.io_request(operation, inputs)
                report = gateway.run(request)
                self.assertEqual(report["status"], "EXECUTED")
                self.assertFalse(report["limits"]["python_lean_refinement_proved"])
                self.assertFalse(report["limits"]["world_truth_established"])

                rag = report["execution"]["owner_result"]
                self.assertEqual(rag["status"], "EXECUTED")
                self.assertEqual(rag["binding"]["operation"], operation)
                self.assertEqual(rag["selected_operation"]["operation_id"], operation)
                spec = installed[operation]
                self.assertEqual(rag["selected_operation"]["source"]["path"], spec["owner"][0])
                self.assertEqual(rag["selected_operation"]["source"]["symbol"], spec["owner"][1])

                execution = rag["execution"]
                self.assertEqual(execution["execution_status"], "EXECUTED")
                self.assertEqual(execution["effective_inputs"], spec["defaults"] | inputs)
                self.assertFalse(execution["semantic_rank_promoted"])
                owner_check = execution["owner_verification"]
                if owner_check is not None:
                    self.assertIs(owner_check["valid"], True)

                replay = gateway.accept_output(report, expected_request=request)
                self.assertIs(replay["valid"], True)
                self.assertFalse(replay["semantic_rank_promoted"])
                if operation == "lesson":
                    lesson_report = (request, report, execution["owner_result"])

        self.assertIsNotNone(lesson_report)
        request, report, owner = lesson_report
        self.assertEqual(owner["history"][0]["answer_projection"], [1, 0, 0, 0])
        self.assertEqual(owner["history"][1]["answer_projection"], [0, 0, 0, 0])

        changed = deepcopy(report)
        changed["execution"]["owner_result"]["execution"]["owner_result"]["history"][1]["answer_projection"] = [1, 0, 0, 0]
        rejected = gateway.accept_output(changed, expected_request=request)
        self.assertIs(rejected["valid"], False)
        self.assertFalse(rejected["semantic_rank_promoted"])

    def test_a116_forward_restores_cells_without_granting_semantic_authority(self):
        request, report = contracts.run_a116_case()
        self.assertEqual(report["status"], "EXECUTED")
        result = report["execution"]["owner_result"]
        cells = result["cells"]
        self.assertTrue(cells)
        self.assertTrue(all(type(cell) is int and 0 <= cell < 116 for cell in cells))
        self.assertEqual(result["restored"], cells)
        self.assertEqual(result["authority"], "NONE")
        self.assertFalse(result["grammar_certified"])
        self.assertFalse(result["world_truth_established"])
        self.assertFalse(result["general_ifadah_established"])
        self.assertIs(gateway.accept_output(report, expected_request=request)["valid"], True)


if __name__ == "__main__":
    unittest.main()
