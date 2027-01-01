"""Synthetic contracts are separate from actual Lean and gateway replays.

The required Make gate sets NABT_REQUIRE_D30_NATIVE=1. Missing native is then
an error, never a successful skip. Native classes contain no owner mock.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools.grammar_catalog import d30_completion as owner
from tools.evidence_lifecycle_v1 import ResourceLimit

ROOT = Path(__file__).resolve().parents[1]
OP = "d30.complete"
FALSE_FLAGS = ("linguistic_acceptance", "world_truth_established", "unknown_target_inferred",
               "source_occurrence_binding_established", "whole_runtime_refinement_proved",
               "ledger_replayed", "raw_owner_is_external_answer")


def inputs(known=5, target=13):
    return {"schema": owner.SCHEMA, "coordinate_schema": owner.COORDINATE_SCHEMA,
            "known_mask": known, "target_mask": target}


def request(known=5, target=13):
    return {"schema": "nabt.io.request.v1", "route": "ntp",
            "payload": {"operation": OP, "input": inputs(known, target)}}


def require_native():
    binary = ROOT / owner.NATIVE_RELATIVE
    if not binary.is_file() or not os.access(binary, os.X_OK):
        if os.environ.get("NABT_REQUIRE_D30_NATIVE") == "1":
            raise AssertionError("Required d30Completion executable is missing")
        raise unittest.SkipTest("d30Completion has not been built; optional unittest discovery only")


def binary_digest(path):
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_binary_cycle(kind, before, after, before_sha, after_sha):
    # A byte restoration does not promise preservation of mtime/ctime.
    print("NABT_D30_BINARY_CYCLE " + json.dumps({
        "kind": kind, "sha256_before": before_sha, "sha256_after": after_sha,
        "mode_before": before.st_mode, "mode_after": after.st_mode,
        "mtime_ns_before": before.st_mtime_ns, "mtime_ns_after": after.st_mtime_ns,
        "ctime_ns_before": before.st_ctime_ns, "ctime_ns_after": after.st_ctime_ns,
        "metadata_preservation_claim": False, "intentional_serial_test_mutation": True}, sort_keys=True))


class D30InputContract(unittest.TestCase):
    def test_closed_schema_and_strict_integer_domain(self):
        for field in inputs():
            changed = inputs(); del changed[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                owner.validate(changed)
        for field in ("known_mask", "target_mask"):
            for value in (True, False, -1, owner.LIMIT, 1.0, "1", None, [], {}):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    owner.validate({**inputs(), field: value})
        for field in ("schema", "coordinate_schema"):
            for value in (None, True, "unknown", []):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    owner.validate({**inputs(), field: value})
        self.assertEqual(owner.validate(inputs(0, owner.LIMIT - 1)), inputs(0, owner.LIMIT - 1))

    def test_no_caller_authority_path_model_or_budget(self):
        for field in ("proof", "licensed", "authority", "receipt", "text", "witnesses",
                      "native", "executable", "owner_path", "model", "budget", "timeout",
                      "cpu", "wall_seconds", "inside_worker", "catalogue", "source_hash"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                owner.validate({**inputs(), field: 1})

    def test_validator_does_not_execute_and_copies_request(self):
        value = inputs()
        with patch.object(owner, "_bounded_reply", side_effect=AssertionError("no execution")):
            checked = owner.validate(value)
        checked["known_mask"] = 0
        self.assertEqual(value["known_mask"], 5)

    def test_canonical_input_has_no_newline_and_is_at_most_fifteen_bytes(self):
        with patch.object(owner, "_bounded_reply", return_value=(b"OK\t5\t13\t8\n", "0" * 64)) as invoke:
            owner.evaluate(inputs(), inside_worker=True)
        invoke.assert_called_once_with(b"5\t13", inside_worker=True)
        self.assertEqual(len(f"{owner.LIMIT - 1}\t{owner.LIMIT - 1}".encode("ascii")), 15)

    def test_native_gate_missing_is_error_when_required(self):
        with patch.dict(os.environ, {"NABT_REQUIRE_D30_NATIVE": "1"}), patch.object(Path, "is_file", return_value=False):
            with self.assertRaises(AssertionError):
                require_native()
        with patch.dict(os.environ, {}, clear=True), patch.object(Path, "is_file", return_value=False):
            with self.assertRaises(unittest.SkipTest):
                require_native()


class D30SyntheticTransport(unittest.TestCase):
    """Actual small fixture processes; never the Lean/NABT executable."""
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.directory)
        self.binary = self.root / owner.NATIVE_RELATIVE
        self.binary.parent.mkdir(parents=True)
        self.enterContext(patch.object(owner, "ROOT", self.root))

    def install(self, program):
        self.binary.write_text("#!" + sys.executable + "\n" + program)
        self.binary.chmod(0o700)

    def arithmetic(self):
        self.install("import sys\nraw=sys.stdin.buffer.read()\n"
                     "assert b'\\n' not in raw\na,c=map(int,raw.split(b'\\t'))\n"
                     "print('ERR\\tEXCESS' if a&c!=a else f'OK\\t{a}\\t{c}\\t{c^(a&c)}')\n")

    def test_missing_and_nonexecutable_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "UNAVAILABLE"):
            owner.evaluate(inputs())
        self.install("print('ignored')\n"); self.binary.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "NOT_EXECUTABLE"):
            owner.evaluate(inputs())

    def test_symlinked_binary_and_parent_are_rejected(self):
        target = self.root / "fixture"; target.write_text("#!/bin/false\n"); target.chmod(0o700)
        self.binary.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "SYMLINK"):
            owner.evaluate(inputs())
        self.binary.unlink()
        self.binary.parent.rmdir()
        (self.root / "elsewhere").mkdir()
        self.binary.parent.symlink_to(self.root / "elsewhere", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "SYMLINK"):
            owner.evaluate(inputs())

    def test_both_contexts_use_fixed_path_and_process_group_policy(self):
        self.arithmetic()
        original = owner.subprocess.Popen
        for inside in (False, True):
            with patch.object(owner.subprocess, "Popen", wraps=original) as launch:
                result = owner.evaluate(inputs(), inside_worker=inside)
            self.assertEqual(result["delta"], 8)
            self.assertEqual(launch.call_args.args[0], [str(self.binary)])
            self.assertIs(launch.call_args.kwargs["start_new_session"], not inside)
            self.assertNotIn("capture_output", launch.call_args.kwargs)

    def test_states_do_not_promote_arithmetic_to_semantics(self):
        self.arithmetic()
        for a, c, status, delta in ((0, 0, "STRUCTURAL_COMPLETE", 0),
                                   (5, 13, "MISSING_COORDINATES", 8),
                                   (5, 5, "STRUCTURAL_COMPLETE", 0),
                                   (2, 1, "NO_ADDITIVE_SOLUTION", None),
                                   (0, owner.LIMIT - 1, "MISSING_COORDINATES", owner.LIMIT - 1)):
            with self.subTest(known=a, target=c):
                result = owner.evaluate(inputs(a, c))
                self.assertEqual((result["status"], result["delta"]), (status, delta))
                self.assertEqual(result["semantic_status"], "DEFER")
                self.assertEqual(result["authority"], owner.AUTHORITY)
                for flag in FALSE_FLAGS:
                    self.assertIs(result[flag], False)
                self.assertEqual(result["native_sha256"], sha256(self.binary.read_bytes()).hexdigest())
                self.assertEqual(result["reason"], "KNOWN_OUTSIDE_EXPLICIT_TARGET" if a & c != a else None)

    def test_query_coordinate_withdrawal_and_restore(self):
        self.arithmetic()
        initial = owner.evaluate(inputs(5, 13))
        removed = owner.evaluate(inputs(1, 13))
        restored = owner.evaluate(inputs(5, 13))
        self.assertEqual((initial["delta"], removed["delta"], restored["delta"]), (8, 12, 8))
        self.assertEqual(restored, initial)
        self.assertIs(restored["ledger_replayed"], False)

    def test_malformed_extra_missing_and_nonascii_output_has_no_fallback(self):
        for raw in (b"OK\t5\t13\t9\n", b"OK\t5\t13\t8", b"OK\t5\t13\t8\nextra\n",
                    b"ERR\tRANGE\n", b"", b"\xff"):
            self.install("import sys\nsys.stdin.buffer.read()\nsys.stdout.buffer.write(" + repr(raw) + ")\n")
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                owner.evaluate(inputs())

    def test_no_additive_solution_requires_exact_native_rejection(self):
        self.install("print('OK\\t2\\t1\\t1')\n")
        with self.assertRaisesRegex(ValueError, "EXCESS_MISMATCH"):
            owner.evaluate(inputs(2, 1))

    def test_stderr_and_nonzero_exit_are_failures(self):
        for program in ("import sys\nprint('error',file=sys.stderr)\n",
                        "import sys\nsys.stdin.buffer.read()\nsys.exit(2)\n"):
            self.install(program)
            with self.assertRaisesRegex(ValueError, "PROTOCOL_FAILURE"):
                owner.evaluate(inputs())

    def test_output_limit_is_combined_and_stops_without_unbounded_capture(self):
        for program in ("import sys\nsys.stdout.buffer.write(b'x'*129)\n",
                        "import sys\nsys.stderr.buffer.write(b'x'*129)\n",
                        "import os\nos.write(1,b'x'*64)\nos.write(2,b'y'*65)\n",
                        "import os\nwhile True: os.write(1,b'x'*4096)\n"):
            self.install(program)
            with self.subTest(program=program), self.assertRaisesRegex(ResourceLimit, "OUTPUT_LIMIT"):
                owner.evaluate(inputs())

    def test_exact_transport_limit_is_not_a_valid_arithmetic_reply(self):
        self.install("import sys\nsys.stdin.buffer.read()\nsys.stdout.buffer.write(b'x'*128)\n")
        raw, _ = owner._bounded_reply(b"5\t13", inside_worker=False)
        self.assertEqual(len(raw), 128)
        with self.assertRaisesRegex(ValueError, "COMPLETION_MISMATCH"):
            owner.evaluate(inputs())

    def test_wall_timeout_also_bounds_a_process_that_closed_output(self):
        for program in ("import time\ntime.sleep(5)\n",
                        "import os,time\nos.close(1);os.close(2);time.sleep(5)\n"):
            self.install(program)
            start = time.monotonic()
            with patch.object(owner, "NATIVE_SECONDS", 0.1), self.assertRaisesRegex(ResourceLimit, "TIMEOUT"):
                owner.evaluate(inputs())
            self.assertLess(time.monotonic() - start, 3)

    def test_signal_budget_is_not_a_success(self):
        self.install("import os,signal,sys\nsys.stdin.buffer.read()\nos.kill(os.getpid(),signal.SIGXCPU)\n")
        with self.assertRaisesRegex(ResourceLimit, "BUDGET"):
            owner.evaluate(inputs())

    def test_binary_mutation_during_success_or_timeout_is_rejected(self):
        cases = (("success", "print('OK\\t5\\t13\\t8')\n", 5.0, 0),
                 ("timeout", "import time\ntime.sleep(5)\n", 0.1, -signal.SIGKILL))
        for name, finish, seconds, expected_returncode in cases:
            with self.subTest(case=name):
                self.install("import sys\nsys.stdin.buffer.read()\n" + finish)
                original_bytes = self.binary.read_bytes()
                original_popen = owner.subprocess.Popen
                processes = []
                mutations = []

                def launch_then_mutate(*args, **kwargs):
                    process = original_popen(*args, **kwargs)
                    processes.append(process)
                    try:
                        # The real process exists and the owner has already
                        # sampled its initial identity. Mutate in the parent,
                        # before returning its handle; no startup-time race.
                        with self.binary.open("ab") as stream:
                            stream.write(b"# controlled mutation\n")
                        mutations.append(self.binary.read_bytes())
                    except BaseException:
                        process.kill()
                        process.wait()
                        raise
                    return process

                with patch.object(owner, "NATIVE_SECONDS", seconds), \
                     patch.object(owner.subprocess, "Popen", side_effect=launch_then_mutate), \
                     self.assertRaisesRegex(ValueError, "CHANGED_DURING_EXECUTION"):
                    owner.evaluate(inputs())
                self.assertEqual(len(processes), 1)
                self.assertEqual(len(mutations), 1)
                self.assertEqual(mutations[0], original_bytes + b"# controlled mutation\n")
                self.assertEqual(self.binary.read_bytes(), mutations[0])
                self.assertEqual(processes[0].returncode, expected_returncode)

    def test_environment_has_no_executable_override(self):
        self.arithmetic()
        original = owner.subprocess.Popen
        extras = {"NABT_D30_NATIVE": "/tmp/forbidden", "NABT_LICENSED_INFERENCE": "/tmp/other",
                  "PYTHONPATH": "/tmp/other", "LEAN_PATH": "/tmp/other", "LD_PRELOAD": "bad",
                  "LD_AUDIT": "bad", "DYLD_LIBRARY_PATH": "/tmp/other", "GCONV_PATH": "/tmp/other"}
        with patch.dict(os.environ, extras), patch.object(owner.subprocess, "Popen", wraps=original) as launch:
            owner.evaluate(inputs())
        for key in extras:
            self.assertNotIn(key, launch.call_args.kwargs["env"])


class D30DispatchSynthetic(unittest.TestCase):
    def setUp(self):
        from tools.grammar_catalog import gateway, gateway_routes, ntp
        self.gateway, self.routes, self.ntp = gateway, gateway_routes, ntp

    def test_ntp_only_closed_dispatch_and_no_legacy_route(self):
        self.assertNotIn(OP, self.routes.ROUTES)
        self.assertEqual(self.ntp.request(OP, inputs()), request())
        self.assertEqual(self.gateway.validate_request(request()), request())
        with self.assertRaises(ValueError):
            self.routes.execute(OP, inputs())
        with self.assertRaises(ValueError):
            self.gateway.validate_request({"schema": "nabt.io.request.v1", "route": OP, "payload": inputs()})

    def test_internal_worker_context_and_owner_fields_are_preserved(self):
        value = {"status": "MISSING_COORDINATES", "semantic_status": "DEFER", "delta": 8}
        with patch.object(owner, "evaluate", return_value=value) as evaluate:
            result = self.routes.execute("ntp", request()["payload"], inside_worker=True)
        evaluate.assert_called_once_with(inputs(), inside_worker=True)
        self.assertEqual(result["owner_result"], value)
        self.assertEqual(result["owner_operation"], OP)
        self.assertEqual(result["authority"], owner.AUTHORITY)
        self.assertEqual(result["recursive_observations"], [])
        self.assertFalse(result["neural_selection_permitted"])
        self.assertFalse(result["world_truth_established"])
        self.assertEqual(result["observation_coverage"], "NOT_REQUESTED_KNOWN_TARGET_ARITHMETIC")

    def test_catalog_lists_operation_as_ntp_only(self):
        with patch.object(self.gateway.gateway_links, "build", return_value={}):
            result = self.gateway.catalog()
        self.assertNotIn(OP, [row["id"] for row in result["routes"]])
        self.assertIn({"id": OP, "proof_families": ["numeric-program"]}, result["ntp_only_operations"])


class D30GatewaySynthetic(unittest.TestCase):
    """Fault-injected transport; the actual envelope/replay functions run."""
    def setUp(self):
        from tools.grammar_catalog import gateway
        self.gateway = gateway
        self.req = request()
        self.snapshot = {"files": {"fixture": "synthetic transport only"}}
        self.enterContext(patch.object(gateway, "snapshot", return_value=self.snapshot))
        self.enterContext(patch.object(gateway.gateway_links, "build", return_value={"declarations": [], "test_execution_performed": False}))
        self.transport = self.enterContext(patch.object(gateway, "invoke_bounded", return_value={
            "execution_status": "EXECUTED", "owner_result": {"owner_result": {
                "status": "MISSING_COORDINATES", "delta": 8, "semantic_status": "DEFER"}}}))
        self.receipt = gateway.run(self.req)
        self.transport.reset_mock()

    def test_fresh_replay_and_owner_state_are_distinct(self):
        for status in ("MISSING_COORDINATES", "STRUCTURAL_COMPLETE", "NO_ADDITIVE_SOLUTION"):
            self.transport.return_value["owner_result"]["owner_result"]["status"] = status
            receipt = self.gateway.run(self.req)
            result = self.gateway.accept_output(receipt, expected_request=self.req)
            self.assertTrue(result["valid"])
            self.assertEqual(result["status"], "VERIFIED_IO_REPLAY")
            self.assertFalse(result["semantic_rank_promoted"])

    def test_tampering_is_not_cured_by_request_rehash(self):
        for field in ("delta", "status", "semantic_status"):
            altered = deepcopy(self.receipt)
            altered["execution"]["owner_result"]["owner_result"][field] = "FORGED"
            result = self.gateway.accept_output(altered, expected_request=self.req)
            self.assertFalse(result["valid"])
            self.assertEqual(result["message"], "IO_OUTPUT_REPLAY_MISMATCH")
        altered = deepcopy(self.receipt)
        altered["request"] = request(5, 15)
        altered["request_sha256"] = self.gateway.digest(altered["request"])
        self.assertFalse(self.gateway.accept_output(altered, expected_request=self.req)["valid"])

    def test_fresh_resource_or_worker_error_never_accepts_old_success(self):
        for code in ("OWNER_RESOURCE_LIMIT", "WORKER_TIMEOUT", "WORKER_BUDGET"):
            self.transport.return_value = {"execution_status": "RESOURCE_LIMIT", "code": code}
            result = self.gateway.accept_output(self.receipt, expected_request=self.req)
            self.assertFalse(result["valid"])
            self.assertEqual(result["status"], "RESOURCE_LIMIT")
            self.assertFalse(result["semantic_rank_promoted"])
        self.transport.return_value = {"execution_status": "WORKER_ERROR", "code": "OWNER_OR_INPUT_FAILURE"}
        self.assertFalse(self.gateway.accept_output(self.receipt, expected_request=self.req)["valid"])

    def test_source_change_and_raw_owner_are_rejected(self):
        changed = deepcopy(self.receipt); changed["snapshot_sha256"] = "0" * 64
        self.assertFalse(self.gateway.accept_output(changed, expected_request=self.req)["valid"])
        raw = self.receipt["execution"]["owner_result"]["owner_result"]
        self.assertFalse(self.gateway.accept_output(raw, expected_request=self.req)["valid"])


class D30NativeExecution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_native()

    def test_actual_native_edges_and_query_withdrawal_restore(self):
        for a, c, expected in ((0, 0, 0), (5, 13, 8), (1, 13, 12), (5, 13, 8),
                               (owner.LIMIT - 1, owner.LIMIT - 1, 0), (0, owner.LIMIT - 1, owner.LIMIT - 1)):
            with self.subTest(known=a, target=c):
                result = owner.evaluate(inputs(a, c))
                self.assertEqual(result["delta"], expected)
                self.assertEqual(result["semantic_status"], "DEFER")
                self.assertFalse(result["ledger_replayed"])
        rejected = owner.evaluate(inputs(2, 1))
        self.assertEqual(rejected["status"], "NO_ADDITIVE_SOLUTION")
        self.assertEqual(rejected["reason"], "KNOWN_OUTSIDE_EXPLICIT_TARGET")
        self.assertIsNone(rejected["delta"])


class D30RealGatewayReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_native()
        from tools.grammar_catalog import gateway
        cls.gateway = gateway

    def test_original_example_runs_and_independently_replays(self):
        expected = json.loads((ROOT / "examples/io_gateway/d30_completion.json").read_text())
        self.assertEqual(expected, request())
        receipt = self.gateway.run(expected)
        self.assertEqual(receipt["status"], "EXECUTED", receipt)
        result = receipt["execution"]["owner_result"]["owner_result"]
        self.assertEqual(result["delta"], 8)
        self.assertEqual(result["status"], "MISSING_COORDINATES")
        self.assertEqual(result["semantic_status"], "DEFER")
        self.assertFalse(result["world_truth_established"])
        verification = self.gateway.accept_output(receipt, expected_request=expected)
        self.assertTrue(verification["valid"], verification)
        self.assertFalse(verification["semantic_rank_promoted"])
        altered = deepcopy(receipt)
        altered["execution"]["owner_result"]["owner_result"]["delta"] = 0
        self.assertFalse(self.gateway.accept_output(altered, expected_request=expected)["valid"])

    def test_actual_no_solution_remains_no_solution_under_valid_io(self):
        expected = request(2, 1)
        receipt = self.gateway.run(expected)
        self.assertEqual(receipt["status"], "EXECUTED", receipt)
        result = receipt["execution"]["owner_result"]["owner_result"]
        self.assertEqual(result["status"], "NO_ADDITIVE_SOLUTION")
        self.assertIsNone(result["delta"])
        self.assertEqual(result["semantic_status"], "DEFER")
        verification = self.gateway.accept_output(receipt, expected_request=expected)
        self.assertTrue(verification["valid"], verification)
        self.assertFalse(verification["semantic_rank_promoted"])

    def test_actual_binary_withdrawal_rejects_old_receipt_then_restores_fresh_replay(self):
        # Serial gate, isolated writable bin; never a readonly donor binding.
        binary = ROOT / owner.NATIVE_RELATIVE
        original_stat, original_digest = binary.stat(), binary_digest(binary)
        expected = request()
        receipt = self.gateway.run(expected)
        self.assertEqual(receipt["status"], "EXECUTED", receipt)
        with tempfile.TemporaryDirectory(prefix="d30-withdraw-", dir=ROOT / "formal/.lake") as directory:
            retained = Path(directory) / "d30Completion"
            os.rename(binary, retained)  # Outside bin, not another executable snapshot entry.
            try:
                rejected = self.gateway.accept_output(receipt, expected_request=expected)
                self.assertFalse(rejected["valid"], rejected)
                self.assertEqual(rejected["message"], "STALE_IO_SNAPSHOT", rejected)
                fresh = self.gateway.run(expected)
                self.assertNotEqual(fresh["status"], "EXECUTED", fresh)
            finally:
                os.rename(retained, binary)
        after_stat, after_digest = binary.stat(), binary_digest(binary)
        record_binary_cycle("withdraw_restore", original_stat, after_stat, original_digest, after_digest)
        self.assertEqual(after_digest, original_digest)
        self.assertEqual(after_stat.st_mode, original_stat.st_mode)
        replay = self.gateway.accept_output(receipt, expected_request=expected)
        self.assertTrue(replay["valid"], replay)
        self.assertFalse(replay["semantic_rank_promoted"])

    def test_actual_byte_mutation_rejects_before_execution_then_restores(self):
        binary = ROOT / owner.NATIVE_RELATIVE
        original_stat, original_digest = binary.stat(), binary_digest(binary)
        expected = request()
        receipt = self.gateway.run(expected)
        self.assertEqual(receipt["status"], "EXECUTED", receipt)
        try:
            with binary.open("ab") as stream:
                stream.write(b"\nNABT_D30_TEST_SENTINEL\n")
                stream.flush()
                os.fsync(stream.fileno())
            self.assertNotEqual(binary_digest(binary), original_digest)
            # accept_output checks the changed snapshot before starting replay.
            # The mutated executable is never invoked by this test.
            rejected = self.gateway.accept_output(receipt, expected_request=expected)
            self.assertFalse(rejected["valid"], rejected)
            self.assertEqual(rejected["message"], "STALE_IO_SNAPSHOT", rejected)
        finally:
            with binary.open("r+b") as stream:
                stream.truncate(original_stat.st_size)
                stream.flush()
                os.fsync(stream.fileno())
        after_stat, after_digest = binary.stat(), binary_digest(binary)
        record_binary_cycle("append_truncate", original_stat, after_stat, original_digest, after_digest)
        self.assertEqual(after_stat.st_size, original_stat.st_size)
        self.assertEqual(after_stat.st_mode, original_stat.st_mode)
        self.assertEqual(after_digest, original_digest)
        replay = self.gateway.accept_output(receipt, expected_request=expected)
        self.assertTrue(replay["valid"], replay)
        self.assertFalse(replay["semantic_rank_promoted"])


if __name__ == "__main__":
    unittest.main()
