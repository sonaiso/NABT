import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assembly import SLGEAssembly
from ntp_gateway import GatewayError, NABTGatewayConnector
from process_runtime import Scope


class FakeGateway:
    def __init__(self):
        self.calls = []

    def replay_integer_result(self, value, digest):
        self.calls.append((value, digest))
        return {"verified": True, "value": value, "program_digest": digest}


class GatewayContractTests(unittest.TestCase):
    def test_assembly_passes_actual_output_and_digest_to_gateway(self):
        gateway = FakeGateway()
        result = SLGEAssembly(Scope("t", "fixture", "actual", "v0.4")).compile_and_run(
            "x: Input[int]\ny: Input[int]\nresult: int\nresult = x * x + y * y\n",
            {"x": 3, "y": 4}, ntp_gateway=gateway)
        self.assertEqual(result.result, 25)
        self.assertEqual(gateway.calls, [(25, result.program_digest)])
        self.assertTrue(result.external_receipt["verified"])

    def test_connector_rejects_wrong_request_schema(self):
        obj = object.__new__(NABTGatewayConnector)
        with self.assertRaises(GatewayError):
            obj.run_and_verify({"schema": "wrong"})

    def test_arabic_request_keeps_original_text(self):
        gateway = object.__new__(NABTGatewayConnector)
        class Capture:
            def run_and_verify(self, request):
                return request
        gateway.run_and_verify = Capture().run_and_verify
        text = "واسأل القرية"
        request = gateway.analyze_arabic(text)
        self.assertEqual(request["route"], "text.read")
        self.assertEqual(request["payload"], {"text": text})


if __name__ == "__main__":
    unittest.main()
