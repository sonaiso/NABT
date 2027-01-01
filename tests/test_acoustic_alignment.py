import os
import unittest
from copy import deepcopy
from unittest.mock import patch
from tools.grammar_catalog import acoustic_alignment as a, gateway, ntp

REQUEST = dict(schema=a.SCHEMA, witness_id=a.WITNESS, source_revision=a.REVISION)


class AcousticAlignmentTests(unittest.TestCase):
    def test_independent_original(self):
        m, w, slices = a._source()
        self.assertEqual((w["sample_rate"], w["frames"], len(slices)), (44100,30673,5))
        self.assertEqual(w["cells"], [4,91,88,51])
        self.assertEqual([(g["label"],g["start"],g["stop"]) for g in w["groups"]], [
            ("b",500000000000000,6764222772338849),
            ("a",6764222772338849,15582553146187086),
            ("ll",15582553146187086,27837438739255580),
            ("a",27837438739255580,42167225596758960),
            ("sh",42167225596758960,69000000000000000)])
        self.assertEqual([len(g["material"]) for g in w["groups"]], [1,1,2,1,1])
        self.assertTrue(all(x["frame_count"] > 0 for x in slices))
        self.assertTrue(all(x["stop_frame"] == y["start_frame"] for x,y in zip(slices,slices[1:])))
        self.assertEqual(m["source_revision"], a.REVISION)

    def test_closed_request(self):
        for extra in ({"audio_file":"/tmp/a"}, {"phonetic_license":True}, {"boundaries":[0]},
                      {"witness_id":"other"},{"withdraw":[a.WITNESS,a.WITNESS]}):
            with self.assertRaises(ValueError):
                a.validate(dict(REQUEST, **extra))
        with self.assertRaises(ValueError):
            ntp.execute("phonemic.acoustic", REQUEST)

    def test_stale_and_withdrawn(self):
        for request in (dict(REQUEST, source_revision="0"*40),dict(REQUEST,withdraw=[a.WITNESS])):
            r=a.evaluate(request)
            self.assertEqual(r["status"], "DEFER")
            self.assertEqual(r["authority"], "NONE")
            self.assertNotIn("receipt",r)

    def test_integrity_failure(self):
        with patch.object(a, "_read", side_effect=ValueError("tampered")):
            self.assertEqual(a.evaluate(REQUEST)["reason"],"SOURCE_INTEGRITY_OR_FORMAT")

    def test_native_missing(self):
        with patch.object(a, "_native", side_effect=OSError("missing")):
            r=a.evaluate(REQUEST)
            self.assertEqual(r["authority"],"NONE")
            self.assertNotIn("receipt",r)

    def need_native(self):
        if not a.NATIVE.is_file():
            if os.environ.get("NABT_REQUIRE_ACOUSTIC_NATIVE") == "1":
                self.fail("Native acoustic probe required")
            self.skipTest("Native acoustic probe not built")

    def test_native_exact_and_no_license(self):
        self.need_native()
        result=a.evaluate(REQUEST)
        self.assertEqual(result["authority"],"SCOPED_ANNOTATION_TRANSPORT_ONLY",result)
        self.assertTrue(result["material_transport_verified"])
        self.assertEqual(result["receipt"]["parts"],[[4,91],[88,51]])
        self.assertEqual(result["receipt"]["boundaries"],["500000000000000",None,"69000000000000000"])
        self.assertEqual((result["source_phone_intervals"],result["typed_material_slots"]), (5,6))
        self.assertEqual(result["status"],"DEFER")
        from tools.evidence_lifecycle_v1 import _encoded
        _encoded(result, 1048576)
        self.assertEqual(result["receipt"]["witness"]["time_scale"], str(a.SCALE))
        for k in ("exact_syllable_time_complete","phonetic_license","morphological_license","general_arabic_complete"):
            self.assertFalse(result[k])
        self.assertEqual(a.evaluate(dict(REQUEST,withdraw=[a.WITNESS]))["authority"],"NONE")
        self.assertEqual(a.evaluate(REQUEST),result)

    def test_corrupt_native_rejected(self):
        self.need_native()
        native, digest = a._native()
        for mutate in (lambda n: n["boundaries"].__setitem__(1, 21600000000000000),
                       lambda n: n["witness"]["groups"][1]["material"][0].__setitem__(2,2),
                       lambda n: n["witness"]["groups"][0].__setitem__("stop",0)):
            altered=deepcopy(native)
            mutate(altered)
            with patch.object(a,"_native",return_value=(altered,digest)):
                self.assertEqual(a.evaluate(REQUEST)["reason"],"NATIVE_RUNTIME_DIVERGENCE")

    def test_ntp_owner(self):
        self.need_native()
        r=ntp.execute("ntp",{"operation":"phonemic.acoustic","input":REQUEST})
        self.assertEqual(r["authority"],"SCOPED_ANNOTATION_TRANSPORT_ONLY")
        self.assertFalse(r["neural_selection_permitted"])
        self.assertFalse(r["world_truth_established"])
        self.assertEqual(r["recursive_observations"],[])
        self.assertEqual(r["owner_result"],a.evaluate(REQUEST))
