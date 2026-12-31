"""Fault-injected replay classification; no native owner or worker execution."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from tools.grammar_catalog import gateway


class FreshReplayResourceClassification(unittest.TestCase):
    def setUp(self):
        self.request = {"schema": gateway.REQUEST_SCHEMA, "route": "grammar.search",
                        "payload": {"query": "اسم"}}
        self.snapshot = {"schema": "nabt.io.snapshot.v1",
                         "files": {"fixture": "controlled-replay-snapshot"}}
        self.links = {"test_execution_performed": False,
                      "formal_application_established": False,
                      "declarations": [{"name": "fixture", "statement_sha256": "1" * 64}]}
        self.execution = {"execution_status": "EXECUTED",
                          "owner_result": {"status": "DEFER", "fixture": "retained result"}}
        self.snapshot_mock = self.enterContext(patch.object(
            gateway, "snapshot", return_value=self.snapshot))
        self.enterContext(patch.object(gateway.gateway_links, "build", return_value=self.links))
        self.transport = self.enterContext(patch.object(
            gateway, "invoke_bounded", return_value=self.execution))
        # Exercise the actual run envelope and normal validators/serialization.
        self.receipt = gateway.run(self.request)
        self.transport.reset_mock()

    def resource(self, code):
        self.transport.return_value = {"execution_status": "RESOURCE_LIMIT", "code": code,
                                       "semantic_rank_promoted": False}

    def assert_resource_replay(self, code):
        self.resource(code)
        result = gateway.accept_output(self.receipt, expected_request=self.request)
        self.assertEqual(result, {"valid": False, "status": "RESOURCE_LIMIT",
                                 "message": "IO_REPLAY_RESOURCE_LIMIT", "code": code,
                                 "semantic_rank_promoted": False})
        self.transport.assert_called_once()
        self.assertEqual(self.transport.call_args.args[0], "gateway-worker")
        self.assertEqual(self.transport.call_args.args[1]["request"], self.request)

    def test_fresh_worker_timeout_is_resource_limit(self):
        self.assert_resource_replay("WORKER_TIMEOUT")

    def test_fresh_worker_budget_is_resource_limit(self):
        self.assert_resource_replay("WORKER_BUDGET")

    def test_fresh_owner_resource_limit_is_resource_limit(self):
        self.assert_resource_replay("OWNER_RESOURCE_LIMIT")

    def test_successful_replay_requires_complete_matching_receipt(self):
        result = gateway.accept_output(self.receipt, expected_request=self.request)
        self.assertEqual(result["status"], "VERIFIED_IO_REPLAY", result)
        self.assertIs(result["valid"], True, result)
        self.assertIs(result["semantic_rank_promoted"], False, result)
        self.transport.assert_called_once()

    def test_successful_replay_rejects_tampered_owner_proof_test_and_limits(self):
        for field in ("owner", "proof", "test", "limits"):
            altered = deepcopy(self.receipt)
            if field == "owner":
                altered["execution"]["owner_result"]["status"] = "FORGED_LICENSE"
            elif field == "proof":
                altered["proof_test_links"]["declarations"][0]["statement_sha256"] = "0" * 64
            elif field == "test":
                altered["proof_test_links"]["test_execution_performed"] = True
            else:
                altered["limits"]["semantic_rank_promoted"] = True
            self.transport.reset_mock()
            with self.subTest(field=field):
                result = gateway.accept_output(altered, expected_request=self.request)
                self.assertEqual(result["status"], "REJECT", result)
                self.assertEqual(result["message"], "IO_OUTPUT_REPLAY_MISMATCH", result)
                self.assertIs(result["valid"], False, result)
                self.transport.assert_called_once()

    def test_client_resource_status_does_not_trigger_trusted_classification(self):
        altered = deepcopy(self.receipt)
        altered["status"] = "RESOURCE_LIMIT"
        altered["execution"] = {"execution_status": "RESOURCE_LIMIT", "code": "CLIENT_CODE"}
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result, {"valid": False, "status": "NOT_EXECUTED",
                                 "semantic_rank_promoted": False})
        self.transport.assert_not_called()

    def test_client_execution_resource_claim_cannot_replace_healthy_replay(self):
        altered = deepcopy(self.receipt)
        altered["execution"] = {"execution_status": "RESOURCE_LIMIT", "code": "WORKER_TIMEOUT"}
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertEqual(result["message"], "IO_OUTPUT_REPLAY_MISMATCH", result)
        self.assertIs(result["valid"], False, result)
        self.transport.assert_called_once()

    def test_fresh_resource_code_is_not_copied_from_submitted_receipt(self):
        altered = deepcopy(self.receipt)
        altered["execution"]["code"] = "CLIENT_SELECTED"
        self.resource("WORKER_BUDGET")
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result["code"], "WORKER_BUDGET", result)
        self.assertEqual(result["status"], "RESOURCE_LIMIT", result)
        self.assertIs(result["valid"], False, result)

    def test_resource_failure_does_not_exonerate_tampered_old_receipt(self):
        altered = deepcopy(self.receipt)
        altered["execution"]["owner_result"]["status"] = "FORGED_LICENSE"
        self.resource("OWNER_RESOURCE_LIMIT")
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result["status"], "RESOURCE_LIMIT", result)
        self.assertIs(result["valid"], False, result)
        self.assertIs(result["semantic_rank_promoted"], False, result)

    def test_wrong_independent_request_rejects_before_replay(self):
        changed = deepcopy(self.request)
        changed["payload"]["query"] = "فعل"
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(self.receipt, expected_request=changed)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertEqual(result["message"], "INDEPENDENT_IO_REQUEST_MISMATCH", result)
        self.transport.assert_not_called()

    def test_wrong_request_hash_rejects_before_replay(self):
        altered = deepcopy(self.receipt)
        altered["request_sha256"] = "0" * 64
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertEqual(result["message"], "INDEPENDENT_IO_REQUEST_MISMATCH", result)
        self.transport.assert_not_called()

    def test_wrong_source_snapshot_rejects_before_replay(self):
        altered = deepcopy(self.receipt)
        altered["snapshot_sha256"] = "0" * 64
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(altered, expected_request=self.request)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertEqual(result["message"], "STALE_IO_SNAPSHOT", result)
        self.transport.assert_not_called()

    def test_source_change_during_resource_limited_replay_still_rejects(self):
        changed = deepcopy(self.snapshot)
        changed["files"]["fixture"] = "changed-during-replay"
        self.snapshot_mock.side_effect = [self.snapshot, self.snapshot, changed]
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(self.receipt, expected_request=self.request)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertEqual(result["message"], "SOURCE_CHANGED_DURING_IO", result)
        self.assertIs(result["valid"], False, result)
        self.transport.assert_called_once()

    def test_invalid_expected_request_rejects_before_replay(self):
        changed = deepcopy(self.request)
        changed["payload"]["query"] = ""
        self.resource("WORKER_TIMEOUT")
        result = gateway.accept_output(self.receipt, expected_request=changed)
        self.assertEqual(result["status"], "REJECT", result)
        self.assertIs(result["valid"], False, result)
        self.transport.assert_not_called()

    def test_unknown_schema_or_policy_rejects_before_replay(self):
        self.resource("WORKER_TIMEOUT")
        for field in ("schema", "policy"):
            altered = deepcopy(self.receipt)
            altered[field] = "caller-chosen"
            with self.subTest(field=field):
                result = gateway.accept_output(altered, expected_request=self.request)
                self.assertEqual(result["status"], "REJECT", result)
                self.assertEqual(result["message"], "RAW_OR_UNKNOWN_OUTPUT_NOT_ADMITTED", result)
                self.transport.assert_not_called()

    def test_unknown_or_missing_fresh_resource_code_fails_closed(self):
        for code in (None, "CLIENT_CODE"):
            self.resource(code)
            if code is None:
                del self.transport.return_value["code"]
            with self.subTest(code=code):
                result = gateway.accept_output(self.receipt, expected_request=self.request)
                self.assertEqual(result["status"], "REJECT", result)
                self.assertEqual(result["message"], "UNKNOWN_IO_REPLAY_RESOURCE_LIMIT", result)
                self.assertIs(result["valid"], False, result)

    def test_executed_owner_status_is_not_transport_resource_exhaustion(self):
        for owner_status in ("DEFER", "CONFLICT", "RESOURCE_LIMIT"):
            self.transport.return_value = {"execution_status": "EXECUTED",
                                           "owner_result": {"status": owner_status}}
            receipt = gateway.run(self.request)
            self.transport.reset_mock()
            with self.subTest(owner_status=owner_status):
                result = gateway.accept_output(receipt, expected_request=self.request)
                self.assertEqual(result["status"], "VERIFIED_IO_REPLAY", result)
                self.assertIs(result["valid"], True, result)
                self.assertIs(result["semantic_rank_promoted"], False, result)
                self.transport.assert_called_once()

    def test_existing_resource_exceptions_remain_unaccepted(self):
        for error in (gateway.ResourceLimit("fixture limit"), MemoryError("fixture memory")):
            self.transport.side_effect = error
            with self.subTest(error=type(error).__name__):
                result = gateway.accept_output(self.receipt, expected_request=self.request)
                self.assertEqual(result["status"], "RESOURCE_LIMIT", result)
                self.assertIs(result["valid"], False, result)
                self.assertIs(result["semantic_rank_promoted"], False, result)


if __name__ == "__main__":
    unittest.main()
