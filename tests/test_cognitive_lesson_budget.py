"""Fixed lesson budgets and fail-closed transport, without native execution.

Controlled owners isolate dispatch and fresh replay. The existing native graph
withdrawal test remains the end-to-end regression.
"""
from copy import deepcopy
import io
import json
from pathlib import Path
import resource
import signal
import subprocess
import unittest
from unittest.mock import call, patch

from tools.grammar_catalog import gateway, gateway_routes, ntp, operation_rag
from tools.lexical_training import teaching
from tools import source_learning_connection


ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ("cpu", "cpu_seconds", "wall", "wall_seconds", "timeout", "budget")


def lesson():
    value = json.loads((ROOT / "examples/cognitive_teaching/learning.json").read_text())
    value["schema"] = teaching.SCHEMA_V4
    return value


def request(route="cognitive.lesson"):
    payload = {"lesson": lesson()}
    if route == "ntp":
        payload = {"operation": "cognitive.lesson", "input": payload}
    return {"schema": gateway.REQUEST_SCHEMA, "route": route, "payload": payload}


class CognitiveLessonBudget(unittest.TestCase):
    def test_direct_and_ntp_use_the_same_fixed_multistage_budget(self):
        self.assertEqual(operation_rag.gateway_worker_limits("cognitive.lesson"), (120, 180))
        self.assertEqual(operation_rag.gateway_worker_limits("cognitive.lesson"),
                         operation_rag.gateway_worker_limits("ntp"))
        self.assertEqual(operation_rag.gateway_worker_limits("grammar.search"), (20, 30))

    def test_both_routes_dispatch_the_same_lesson_to_the_same_owner(self):
        payload = {"lesson": lesson()}
        owner = {"schema": "controlled-owner-result", "status": "UNKNOWN",
                 "execution_measured": True, "world_truth_established": False}
        with patch.object(gateway_routes, "_execute_owner", return_value=owner) as execute:
            with patch.object(ntp, "_lesson_sources", return_value=([], "NO_TEXT_FIELD")):
                direct = ntp.execute("cognitive.lesson", deepcopy(payload), inside_worker=True)
                wrapped = ntp.execute("ntp", {"operation": "cognitive.lesson", "input": deepcopy(payload)},
                                      inside_worker=True)
        self.assertEqual(execute.call_args_list, [
            call("cognitive.lesson", payload, inside_worker=True),
            call("cognitive.lesson", payload, inside_worker=True),
        ])
        self.assertEqual(direct, wrapped["owner_result"])
        self.assertEqual(wrapped["authority"], "ORIGINAL_OWNER_CONDITIONS")
        self.assertFalse(wrapped["neural_selection_permitted"])
        self.assertFalse(wrapped["world_truth_established"])

    def test_client_cannot_override_gateway_or_route_limits(self):
        for route in ("cognitive.lesson", "ntp"):
            original = request(route)
            self.assertEqual(gateway.validate_request(original), original)
            for key in OVERRIDES:
                for location in ("envelope", "payload", "owner_input"):
                    changed = deepcopy(original)
                    if location == "envelope":
                        target = changed
                    elif location == "owner_input" and route == "ntp":
                        target = changed["payload"]["input"]
                    else:
                        target = changed["payload"]
                    target[key] = 10**9
                    with self.subTest(route=route, field=key, location=location):
                        with self.assertRaises(ValueError):
                            gateway.validate_request(changed)

    def test_client_cannot_override_lesson_or_source_owner_limits(self):
        original = lesson()
        teaching._validate(original)
        for key in OVERRIDES:
            with self.subTest(field=key, location="lesson"):
                changed = deepcopy(original)
                changed[key] = 10**9
                with self.assertRaises(ValueError):
                    teaching._validate(changed)
            with self.subTest(field=key, location="source_owner"):
                changed = deepcopy(original["payload"])
                changed[key] = 10**9
                with self.assertRaises(ValueError):
                    source_learning_connection._request(changed)

    def test_worker_sets_installed_limits_and_rejects_extra_budget(self):
        # Do not apply resource limits to the unittest process itself.
        envelope = {"request": request(), "snapshot_sha256": "0" * 64,
                    "cpu_seconds": 10**9}
        with patch.object(resource, "setrlimit") as limit:
            with self.assertRaisesRegex(ValueError, "Invalid internal I/O worker envelope"):
                gateway.worker(envelope)
        self.assertEqual(limit.call_args_list, [
            call(resource.RLIMIT_CPU, (120, 121)),
            call(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2)),
            call(resource.RLIMIT_AS, (4 * 1024**3, 4 * 1024**3)),
        ])

    def test_lesson_wall_timeout_stops_group_without_owner_result(self):
        class TimedOut:
            pid = 4242
            returncode = None

            def __init__(self):
                self.stdin = io.BytesIO()
                self.timeouts = []

            def communicate(self, raw=None, timeout=None):
                self.timeouts.append(timeout)
                if timeout is not None:
                    raise subprocess.TimeoutExpired("controlled-worker", timeout)
                self.returncode = -signal.SIGKILL

        process = TimedOut()
        with patch.object(operation_rag.subprocess, "Popen", return_value=process):
            with patch.object(operation_rag.os, "killpg") as kill:
                with patch.object(operation_rag, "entry_command", return_value=["controlled-worker"]):
                    result = operation_rag.invoke_bounded(
                        "gateway-worker", {"request": request(), "snapshot_sha256": "0" * 64})
        self.assertEqual(process.timeouts, [180, None])
        kill.assert_called_once_with(process.pid, signal.SIGKILL)
        self.assertEqual(result, {"execution_status": "RESOURCE_LIMIT", "code": "WORKER_TIMEOUT",
                                  "semantic_rank_promoted": False})
        self.assertNotIn("owner_result", result)
        self.assertTrue(process.stdin.closed)

    def test_cpu_exhaustion_stays_resource_limit_without_owner_result(self):
        class Exhausted:
            pid = 4243
            returncode = -signal.SIGXCPU

            def __init__(self):
                self.stdin = io.BytesIO()

            def communicate(self, raw=None, timeout=None):
                pass

        process = Exhausted()
        with patch.object(operation_rag.subprocess, "Popen", return_value=process):
            with patch.object(operation_rag, "entry_command", return_value=["controlled-worker"]):
                result = operation_rag.invoke_bounded(
                    "gateway-worker", {"request": request(), "snapshot_sha256": "0" * 64})
        self.assertEqual(result, {"execution_status": "RESOURCE_LIMIT", "code": "WORKER_BUDGET",
                                  "semantic_rank_promoted": False})
        self.assertNotIn("owner_result", result)
        self.assertTrue(process.stdin.closed)


class CognitiveLessonFreshReplay(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gateway, "snapshot", return_value={
            "schema": "nabt.io.snapshot.v1", "files": {"fixture": "controlled-lesson-snapshot"}}))
        self.enterContext(patch.object(gateway.gateway_links, "build", return_value={
            "test_execution_performed": False, "formal_application_established": False}))
        self.transport = self.enterContext(patch.object(gateway, "invoke_bounded"))
        self.execution = {"execution_status": "EXECUTED", "owner_result": {
            "schema": "controlled-owner-result", "status": "UNKNOWN",
            "world_truth_established": False}}

    def test_previous_receipt_cannot_substitute_for_exhausted_fresh_replay(self):
        for route in ("cognitive.lesson", "ntp"):
            for code in ("WORKER_TIMEOUT", "WORKER_BUDGET", "OWNER_RESOURCE_LIMIT"):
                with self.subTest(route=route, code=code):
                    original = request(route)
                    self.transport.return_value = deepcopy(self.execution)
                    receipt = gateway.run(original)
                    self.transport.reset_mock()
                    self.transport.return_value = {"execution_status": "RESOURCE_LIMIT", "code": code,
                                                   "semantic_rank_promoted": False}
                    result = gateway.accept_output(receipt, expected_request=original)
                    self.assertEqual(result, {"valid": False, "status": "RESOURCE_LIMIT",
                        "message": "IO_REPLAY_RESOURCE_LIMIT", "code": code, "semantic_rank_promoted": False})
                    self.transport.assert_called_once()
                    self.assertEqual(self.transport.call_args.args[1]["request"], original)
                    self.assertEqual(receipt["status"], "EXECUTED")

    def test_complete_replay_keeps_unknown_owner_and_never_promotes(self):
        for route in ("cognitive.lesson", "ntp"):
            with self.subTest(route=route):
                original = request(route)
                self.transport.return_value = deepcopy(self.execution)
                receipt = gateway.run(original)
                result = gateway.accept_output(receipt, expected_request=original)
                self.assertIs(result["valid"], True)
                self.assertEqual(result["status"], "VERIFIED_IO_REPLAY")
                self.assertIs(result["semantic_rank_promoted"], False)
                self.assertEqual(receipt["execution"]["owner_result"]["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
