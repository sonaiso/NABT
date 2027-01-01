"""Bounded exact-target arithmetic; only NTP admits external output.

The installed Lean binary consumes canonical decimal TSV. No source text,
catalogue, witness, proof, executable path or resource budget is caller input.
Replay is an operational check, not a general Python/JSON/compiler proof.
"""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import selectors
import signal
import stat
import subprocess
import time

from tools.evidence_lifecycle_v1 import ResourceLimit

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "nabt.d30-known-target.request.v1"
COORDINATE_SCHEMA = "nabt.d30.literal-detector-coordinates.21.v1"
FAMILY_IDS = ("M0", "M1", "K0", "K1", "K2", "N0", "N1", "N2", "V0", "V1", "V2",
              "D0", "D1", "D2", "D3", "G0", "G1", "G2", "T0", "T1", "W0")
LIMIT = 1 << len(FAMILY_IDS)
NATIVE_RELATIVE = "formal/.lake/build/bin/d30Completion"
MAX_OUTPUT_BYTES = 128  # Combined stdout and stderr, plus one overflow sentinel.
NATIVE_SECONDS = 20
AUTHORITY = "EXPLICIT_TARGET_SET_COMPLETION_ONLY"


def validate(payload):
    expected = {"schema", "coordinate_schema", "known_mask", "target_mask"}
    if type(payload) is not dict or set(payload) != expected:
        raise ValueError("D30 requires its exact closed input schema")
    if (type(payload["schema"]) is not str or payload["schema"] != SCHEMA
            or type(payload["coordinate_schema"]) is not str
            or payload["coordinate_schema"] != COORDINATE_SCHEMA):
        raise ValueError("Unknown D30 mathematical coordinate contract")
    for field in ("known_mask", "target_mask"):
        value = payload[field]
        if type(value) is not int or not 0 <= value < LIMIT:
            raise ValueError("Expected a strict integer in [0, 2^21)")
    return deepcopy(payload)


def _stat_identity(value):
    return (value.st_dev, value.st_ino, value.st_size, value.st_mode,
            value.st_mtime_ns, value.st_ctime_ns)


def _native_identity():
    root = ROOT.resolve()
    binary = root / NATIVE_RELATIVE
    # Every below-root component is fixed and must be real, not a symlink.
    current = root
    try:
        for part in Path(NATIVE_RELATIVE).parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("D30_NATIVE_SYMLINK")
        before = binary.stat()
        if not stat.S_ISREG(before.st_mode) or not before.st_mode & 0o111:
            raise ValueError("D30_NATIVE_NOT_EXECUTABLE")
        descriptor = os.open(binary, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if _stat_identity(before) != _stat_identity(opened):
                raise ValueError("D30_NATIVE_CHANGED_WHILE_OPENING")
            digest = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            after_fd = os.fstat(stream.fileno())
        after = binary.stat()
        if _stat_identity(before) != _stat_identity(after_fd) or _stat_identity(before) != _stat_identity(after):
            raise ValueError("D30_NATIVE_CHANGED_WHILE_HASHING")
    except FileNotFoundError as error:
        raise ValueError("D30_NATIVE_UNAVAILABLE") from error
    return {"sha256": digest.hexdigest(), "stat": _stat_identity(before)}


def _execution_environment():
    # Native execution needs no user-selected Python, Lean or loader paths.
    excluded = {"PYTHONHOME", "PYTHONPATH", "LEAN_PATH", "LEAN_SRC_PATH", "GCONV_PATH"}
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("NABT_", "LD_", "DYLD_")) and key not in excluded}


def _terminate(process, *, inside_worker):
    try:
        if process.poll() is not None:
            return
        if inside_worker:
            # Stay in the existing gateway kill group; do not detach a child.
            process.kill()
        else:
            # Direct internal invocation owns this session and its kill group.
            os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    if process.poll() is None:
        process.wait()


def _bounded_reply(raw, *, inside_worker):
    """Read at most 129 bytes; no communicate/capture_output accumulation.

    The fixed Lean executable does not delegate to other executables. Inside a
    gateway worker it inherits the existing process group and resource limits.
    Direct internal invocation still has this wall/output bound and kill group.
    """
    if type(inside_worker) is not bool:
        raise ValueError("Invalid internal worker context")
    if type(raw) is not bytes or not 0 < len(raw) <= 15 or b"\n" in raw:
        raise ValueError("Invalid bounded canonical native request")
    binary = ROOT.resolve() / NATIVE_RELATIVE
    before = _native_identity()
    process = None
    output, errors = bytearray(), bytearray()
    deadline = time.monotonic() + NATIVE_SECONDS
    try:
        process = subprocess.Popen([str(binary)], cwd=ROOT, env=_execution_environment(),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=not inside_worker, bufsize=0)
        # Canonical pair: at most 15 bytes, no LF; close stdin to provide EOF.
        process.stdin.write(raw)
        process.stdin.close()
        with selectors.DefaultSelector() as selector:
            for stream, destination in ((process.stdout, output), (process.stderr, errors)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, destination)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ResourceLimit("D30_NATIVE_TIMEOUT")
                for key, _ in selector.select(remaining):
                    room = MAX_OUTPUT_BYTES - len(output) - len(errors)
                    chunk = os.read(key.fileobj.fileno(), room + 1)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    key.data.extend(chunk)
                    if len(output) + len(errors) > MAX_OUTPUT_BYTES:
                        raise ResourceLimit("D30_NATIVE_OUTPUT_LIMIT")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ResourceLimit("D30_NATIVE_TIMEOUT")
            try:
                process.wait(timeout=remaining)
            except subprocess.TimeoutExpired as error:
                raise ResourceLimit("D30_NATIVE_TIMEOUT") from error
        if process.returncode in (-signal.SIGXCPU, -signal.SIGXFSZ, -signal.SIGKILL):
            raise ResourceLimit("D30_NATIVE_BUDGET")
        if process.returncode != 0 or errors:
            raise ValueError("D30_NATIVE_PROTOCOL_FAILURE")
    except (FileNotFoundError, PermissionError) as error:
        raise ValueError("D30_NATIVE_UNAVAILABLE") from error
    except BrokenPipeError as error:
        raise ValueError("D30_NATIVE_PROTOCOL_FAILURE") from error
    finally:
        if process is not None:
            _terminate(process, inside_worker=inside_worker)
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()
        # Failure or timeout never bypasses the identity check.
        if _native_identity() != before:
            raise ValueError("D30_NATIVE_CHANGED_DURING_EXECUTION")
    return bytes(output), before["sha256"]


def evaluate(payload, *, inside_worker=False):
    request = validate(payload)
    known, target = request["known_mask"], request["target_mask"]
    output, binary_sha = _bounded_reply(f"{known}\t{target}".encode("ascii"), inside_worker=inside_worker)
    excess = known & ((LIMIT - 1) ^ target)
    if excess:
        if output != b"ERR\tEXCESS\n":
            raise ValueError("D30_NATIVE_EXCESS_MISMATCH")
        status, delta = "NO_ADDITIVE_SOLUTION", None
    else:
        # Operational cross-check only; there is no fallback successful value.
        delta = target & ((LIMIT - 1) ^ known)
        if output != f"OK\t{known}\t{target}\t{delta}\n".encode("ascii"):
            raise ValueError("D30_NATIVE_COMPLETION_MISMATCH")
        status = "STRUCTURAL_COMPLETE" if delta == 0 else "MISSING_COORDINATES"
    return {"schema": "nabt.d30-known-target.result.v1", "request": request,
            "status": status, "delta": delta, "excess": excess,
            "reason": "KNOWN_OUTSIDE_EXPLICIT_TARGET" if excess else None,
            "authority": AUTHORITY, "target_origin": "EXPLICIT_INPUT_NOT_ATTESTATION",
            "coordinate_ids": list(FAMILY_IDS), "native_computation_replayed": True,
            "native_source": NATIVE_RELATIVE, "native_sha256": binary_sha,
            "semantic_status": "DEFER", "linguistic_acceptance": False,
            "source_occurrence_binding_established": False,
            "unknown_target_inferred": False, "world_truth_established": False,
            "whole_runtime_refinement_proved": False, "ledger_replayed": False,
            "raw_owner_is_external_answer": False}
