import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from process_runtime import (
    OperationSpec,
    ProcessEngine,
    ProcessError,
    Scope,
    default_operations,
)


SCOPE = Scope("engineering", "pilot-1", "actual", "v1", "UTC", "amman", "building-A")


def engine():
    e = ProcessEngine()
    for op in default_operations():
        e.register(op)
    return e


def add_source(e, node_id, value, value_type, scope, evidence_refs):
    for ref in evidence_refs:
        e.register_evidence(ref, "digest:" + ref)
    e.add_source(node_id, value, value_type, scope, evidence_refs)


class ProcessRecomputationTests(unittest.TestCase):
    def test_recalculates_only_impacted_descendants(self):
        e = engine()
        add_source(e, "x", 2, "Int", SCOPE, ("witness-x-v1",))
        add_source(e, "y", 3, "Int", SCOPE, ("witness-y-v1",))
        add_source(e, "z", 100, "Int", SCOPE, ("witness-z-v1",))
        e.add_operation("sum", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.add_operation("product", "math.multiply", {"left": "sum", "right": "y"}, SCOPE)
        e.add_operation("unrelated", "math.add", {"left": "z", "right": "y"}, SCOPE)
        e.recompute_all()
        self.assertEqual(e.nodes["product"].value, 15)
        self.assertEqual(e.nodes["unrelated"].value, 103)
        before_unrelated = e.recompute_count["unrelated"]

        e.register_evidence("witness-x-v2", "digest:witness-x-v2")
        e.revise_source("x", 10, ("witness-x-v2",))

        self.assertEqual(e.nodes["sum"].value, 13)
        self.assertEqual(e.nodes["product"].value, 39)
        self.assertEqual(e.nodes["unrelated"].value, 103)
        self.assertEqual(e.recompute_count["unrelated"], before_unrelated)


    def test_recompute_to_evaluates_only_requested_dependency_cone(self):
        e = engine()
        add_source(e, "x", 2, "Int", SCOPE, ("w-x",))
        add_source(e, "y", 3, "Int", SCOPE, ("w-y",))
        add_source(e, "z", 10, "Int", SCOPE, ("w-z",))
        e.add_operation("sum", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.add_operation("unrelated", "math.add", {"left": "z", "right": "y"}, SCOPE)
        order = e.recompute_to("sum")
        self.assertEqual(e.nodes["sum"].value, 5)
        self.assertNotIn("unrelated", order)
        self.assertEqual(e.recompute_count["unrelated"], 0)

    def test_revoked_witness_blocks_all_dependent_results(self):
        e = engine()
        add_source(e, "claim", True, "Bool", SCOPE, ("witness-1",))
        add_source(e, "premises", {"a": True, "b": True}, "Record", SCOPE, ("witness-2",))
        e.add_operation("licensed_decision", "decision.all_true",
                        {"premises": "premises"}, SCOPE, support_refs=("claim",))
        e.recompute_all()
        self.assertEqual(e.nodes["licensed_decision"].status, "COMPUTED")
        affected = e.revoke_evidence("witness-1", "witness withdrawn")
        self.assertIn("licensed_decision", affected)
        self.assertEqual(e.nodes["licensed_decision"].status, "BLOCKED")
        self.assertIsNone(e.nodes["licensed_decision"].value)

    def test_unlicensed_source_does_not_drive_operation(self):
        e = engine()
        add_source(e, "x", 5, "Int", SCOPE, ())
        add_source(e, "y", 7, "Int", SCOPE, ("w-y",))
        e.add_operation("sum", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.recompute_all()
        self.assertEqual(e.nodes["sum"].status, "BLOCKED")

    def test_scope_mismatch_blocks_cross_context_inference(self):
        e = engine()
        other = Scope("engineering", "pilot-2", "actual", "v1", "UTC", "amman", "building-A")
        add_source(e, "x", 1, "Int", SCOPE, ("w-x",))
        add_source(e, "y", 2, "Int", other, ("w-y",))
        e.add_operation("sum", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.recompute_all()
        self.assertEqual(e.nodes["sum"].status, "BLOCKED")
        self.assertEqual(e.nodes["sum"].error, "scope mismatch")

    def test_catalog_contract_checks_port_names_and_types(self):
        e = engine()
        add_source(e, "x", 1, "Int", SCOPE, ("w-x",))
        with self.assertRaises(ProcessError):
            e.add_operation("bad", "math.add", {"left": "x"}, SCOPE)

    def test_revised_evidence_changes_digest_and_result(self):
        e = engine()
        add_source(e, "x", 2, "Int", SCOPE, ("w-x-v1",))
        add_source(e, "y", 3, "Int", SCOPE, ("w-y",))
        e.add_operation("sum", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.recompute_all()
        old_digest = e.nodes["sum"].digest
        e.register_evidence("w-x-v2", "digest:w-x-v2")
        e.revise_source("x", 4, ("w-x-v2",))
        self.assertEqual(e.nodes["sum"].value, 7)
        self.assertNotEqual(e.nodes["sum"].digest, old_digest)

    def test_operation_precondition_failure_is_blocked(self):
        e = engine()
        add_source(e, "premises", {"a": True, "b": 1}, "Record", SCOPE, ("w-premises",))
        e.add_operation("decision", "decision.all_true", {"premises": "premises"}, SCOPE)
        e.recompute_all()
        self.assertEqual(e.nodes["decision"].status, "BLOCKED")
        self.assertIn("precondition", e.nodes["decision"].error)

    def test_operation_version_change_recomputes_its_descendants(self):
        e = engine()
        add_source(e, "x", 9, "Int", SCOPE, ("w-x",))
        add_source(e, "y", 4, "Int", SCOPE, ("w-y",))
        e.add_operation("calc", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.recompute_all()
        first_digest = e.nodes["calc"].digest
        replacement = OperationSpec(
            op_id="math.add", version="2", input_types={"left": "Int", "right": "Int"},
            output_type="Int", compute=lambda values: values["left"] - values["right"],
            rule_id="revised-subtraction",
        )
        e.revise_operation(replacement)
        self.assertEqual(e.nodes["calc"].value, 5)
        self.assertNotEqual(e.nodes["calc"].digest, first_digest)
        self.assertEqual(e.nodes["calc"].trace["op_version"], "2")

    def test_scope_revision_blocks_old_scope_consumers(self):
        e = engine()
        add_source(e, "x", 9, "Int", SCOPE, ("w-x",))
        add_source(e, "y", 4, "Int", SCOPE, ("w-y",))
        e.add_operation("calc", "math.add", {"left": "x", "right": "y"}, SCOPE)
        e.recompute_all()
        moved = Scope("engineering", "new-context", "actual", "v1", "UTC", "amman", "building-A")
        e.revise_source("x", 9, ("w-x",), scope=moved)
        self.assertEqual(e.nodes["calc"].status, "BLOCKED")
        self.assertEqual(e.nodes["calc"].error, "scope mismatch")


if __name__ == "__main__":
    unittest.main()
