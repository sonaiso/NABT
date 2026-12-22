"""Verified-replay client for the installed NABT/NTP I/O gateway.

This adapter never calls private owners. It writes an independent request,
executes `gateway run`, then requires a successful `gateway verify` replay.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any


class GatewayError(RuntimeError):
    pass


class NABTGatewayConnector:
    def __init__(self, repository: str | Path, *, python: str = sys.executable,
                 timeout_seconds: int = 240):
        self.repository = Path(repository).resolve()
        self.python = python
        self.timeout_seconds = timeout_seconds
        if not (self.repository / "tools/grammar_catalog/__main__.py").is_file():
            raise GatewayError(f"NABT gateway not found under {self.repository}")

    def _call(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(self.repository / "src"), str(self.repository)))
        proc = subprocess.run(
            [self.python, "-m", "tools.grammar_catalog", "gateway", *args],
            cwd=self.repository, env=env, text=True, capture_output=True,
            timeout=self.timeout_seconds, check=False,
        )
        return proc

    def run_and_verify(self, request: dict[str, Any]) -> dict[str, Any]:
        """Return a receipt only when fresh verification accepts this exact request."""
        if type(request) is not dict or request.get("schema") != "nabt.io.request.v1":
            raise GatewayError("request must use nabt.io.request.v1")
        with tempfile.TemporaryDirectory(prefix="slge-ntp-") as temp:
            root = Path(temp)
            request_path, receipt_path = root / "request.json", root / "receipt.json"
            request_path.write_text(json.dumps(request, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
            run = self._call(["run", "--request", str(request_path), "--output", str(receipt_path)])
            if run.returncode != 0 or not receipt_path.is_file():
                raise GatewayError(f"gateway run failed ({run.returncode}): {run.stderr[-2000:]}")
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            verify = self._call(["verify", "--request", str(request_path), "--receipt", str(receipt_path)])
            if verify.returncode != 0:
                raise GatewayError(f"gateway verify rejected receipt ({verify.returncode}): {verify.stdout[-2000:]} {verify.stderr[-1000:]}")
            verification = json.loads(verify.stdout)
            if verification.get("valid") is not True:
                raise GatewayError("gateway verify did not return valid=true")
            return {
                "schema": "slge.nabt.receipted-run.v1",
                "request": request,
                "receipt": receipt,
                "verification": verification,
                "verified": True,
            }

    def analyze_arabic(self, text: str) -> dict[str, Any]:
        """Use NABT's installed Arabic text reader, preserving its alternatives."""
        if type(text) is not str or not text.strip():
            raise GatewayError("Arabic text must be a nonempty string")
        request = {"schema": "nabt.io.request.v1", "route": "text.read", "payload": {"text": text}}
        return self.run_and_verify(request)

    def replay_integer_result(self, value: int, program_digest: str) -> dict[str, Any]:
        """Send an SLGE integer result through an installed NABT operation and verify it."""
        if type(value) is not int:
            raise GatewayError("SLGE result must be an exact integer")
        request = {
            "schema": "nabt.io.request.v1",
            "route": "operation",
            "payload": {
                "schema": "nabt.operation-rag.request.v1",
                "query": f"SLGE result {value}; program sha256 {program_digest}",
                "operation": "decode",
                "inputs": {"number": str(value)},
            },
        }
        return self.run_and_verify(request)
