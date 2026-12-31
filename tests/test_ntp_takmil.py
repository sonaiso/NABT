"""Independent witnesses, disjoint levels of coverage, NTP replay and invalidation."""
from copy import deepcopy
from pathlib import Path
import unittest

from nabt.alphabet import cell_id
from tools.grammar_catalog import gateway, gateway_routes as routes, ntp
from tools.grammar_catalog.document116 import takmil as law
from tools.evidence_lifecycle_v1 import ResourceLimit

OP = "takmil.evaluate"


class Takmil(unittest.TestCase):
    def test_general_representation_is_not_a_lexical_proof(self):
        for text in ("", "\0", "بَّ", "بَّ", "أَسَدًا", "؀", "ٱللَّه", "🖋", "\U0010ffff", "م" * 9999):
            packet = law.written(text)
            self.assertEqual(3 * len(text), len(packet["digits"]))
            self.assertEqual(law.restore(packet["digits"]), text)
        self.assertNotEqual(law.written("بَّ"), law.written("بَّ"))
        for bad in ([1], [True, 0, 0], [0, 116, 0], [-1, 0, 0], [115, 115, 115], [4, 12, 80]):
            with self.assertRaises(ValueError):
                law.restore(bad)
        r = law.evaluate({"text": "كَتَبَ"})
        self.assertEqual(r["sound_diagnostic"]["shapes"], ["CV"] * 3)
        self.assertFalse(r["readings"])
        self.assertEqual(r["status"], "DEFER")
        with self.assertRaises(ResourceLimit):
            law.evaluate({"text": "أ" * 5000})

    def test_citation_bridge_keeps_lexical_and_performance_gaps(self):
        for text, xs, parts in (
            ("قَالَ", [80,3,88], ["CVV","CV"]),
            ("أَحْمَدُ", [112,23,92,29], ["CVC","CV","CV"]),
            ("دَرَّسَ", [28,39,36,44], ["CVC","CV","CV"]),
            ("يَسْتَخْرِجُونَ", [108,47,8,27,38,17,107,96], ["CVC","CVC","CV","CVV","CV"]),
        ):
            result = law.evaluate({"text":text})
            self.assertEqual(law.restore(result["written"]["digits"]), text)
            d = result["sound_diagnostic"]
            self.assertEqual((d["projection"], d["cells"], d["shapes"]),
                             ("MARKED_CITATION_ONLY", xs, parts))
            self.assertEqual((result["status"],result["carrier"],result["readings"]),
                             ("DEFER",None,[]))
        for text in ("قَال", "أحْمَدُ", "كَتبَ", "كِتَابٌ", "بَتّةُ", "مَدْرَسَةُ", "بَْ", "رَجُلٌ"):
            self.assertEqual(law._diagnose(text,"ibtida")["status"], "DEFER")

    def test_first_blocker_and_refused_ending_are_distinct(self):
        result = law.evaluate({"text":"حَصَدْتُ"})
        d = result["sound_diagnostic"]
        self.assertEqual(d["cells"], [20,52,31,9])
        self.assertEqual(d["blocking_step"], 3)
        self.assertEqual(d["first_blocker"]["state_before"], 84)
        self.assertEqual(d["first_blocker"]["state_after"], 96)
        for x in range(116):
            self.assertEqual(law.sound(d["cells"]+[x],"ibtida")["first_blocker"], d["first_blocker"])
        self.assertEqual(result["readings"], [])
        self.assertEqual(law.sound([20,52,11,9],"ibtida")["shapes"], ["CV","CVC","CV"])
        denied = law.sound([84,3,7,23],"wasl")
        self.assertIsNone(denied["first_blocker"])
        self.assertEqual(denied["reason"], "INCOMPLETE_FINAL_STATE")

    def test_six_shapes_and_early_rejection(self):
        ba, madd, d, r = (cell_id("ب", 0), cell_id("ا", 3), cell_id("د", 3), cell_id("ر", 3))
        for body, expected in (([], "CV"), ([madd], "CVV"), ([d], "CVC"),
                               ([madd,d], "CVVC"), ([d,r], "CVCC"), ([madd,d,r], "CVVCC")):
            scan = law.sound([ba]+body, "waqf")
            self.assertEqual(scan["shapes"], [expected])
        self.assertEqual(law.sound([d, ba], "waqf")["status"], "DEFER")
        self.assertEqual(law.sound([ba, d, r], "wasl")["status"], "DEFER")
        self.assertEqual(law.sound([ba, madd, d, r, d], "waqf")["status"], "DEFER")
        self.assertEqual(law.sound([ba]*4096, "wasl")["shapes"], ["CV"] * 4096)

    def test_independent_article_cells_and_boundary(self):
        pairs = {"الصُّبْحُ":[55,53,7,21], "الْمَسَاءُ":[91,92,44,3,113],
                 "الْيَوْمُ":[91,108,107,93], "الْغَدُ":[91,72,29]}
        for word, tail in pairs.items():
            for mode in ("ibtida","wasl","fasl","waqf"):
                p = {"text":word, "mode":mode}
                if mode == "wasl":
                    self.assertIsNone(law.evaluate(p)["carrier"])
                    p["left"] = "وَ"
                cells = ([104] if mode == "wasl" else [112]) + tail
                if mode == "waqf":
                    cells[-1] += 2
                r = law.evaluate(p)
                self.assertEqual(r["carrier"]["cells"], cells)
                self.assertEqual(r["status"], "LICENSED")
                self.assertEqual(r["carrier"]["shapes"][0], "CVC")
                self.assertEqual(law.evaluate(dict(p,withdraw=["rule/noun"]))["status"], "DEFER")

    def test_no_selection_by_homography_or_withdrawal(self):
        p = {"text":"عَيْنٌ","query":["عضو"]}
        r = law.evaluate(p)
        self.assertEqual([s["sense"] for s in r["readings"]], ["eye","spring","spy","eye_gold"])
        self.assertEqual(r["readings"][0]["vector"], [False,True,False])
        self.assertIsNone(r["common_vector"])
        self.assertIsNone(r["chosen"])
        self.assertFalse(law.evaluate({"text":"عين"})["readings"])
        self.assertNotEqual(law.evaluate({"text":"ذَهَبَ"})["carrier"]["address"],
                            law.evaluate({"text":"ذَهَبٌ"})["carrier"]["address"])
        paused = [law.evaluate({"text":w, "mode":"waqf"}) for w in ("ذَهَبَ","ذَهَبٌ")]
        self.assertEqual(paused[0]["carrier"]["address"],paused[1]["carrier"]["address"])
        self.assertNotEqual(paused[0]["readings"],paused[1]["readings"])
        r = law.evaluate(dict(p,withdraw=["spring","spy","gold_lisan"]))
        self.assertIsNone(r["common_vector"])
        self.assertEqual(len(r["readings"]), 4)

    def test_moves_do_not_inherit_every_indication(self):
        p = {"text":"دَابَّةٌ","query":["حي","يدب على الأرض"]}
        r = law.evaluate(p)["readings"]
        self.assertEqual([s["vector"] for s in r], [[True,False,False],[False,True,False]])
        lost = law.evaluate(dict(p, withdraw=["move.ride"]))["readings"]
        self.assertEqual(lost[0],r[0])
        self.assertIsNone(lost[1]["vector"])
        self.assertEqual(law.evaluate(dict(p, query=["تصور موضع للدبيب"]))["readings"][0]["vector"],
                         [False,False,True])
        self.assertFalse(any(law.evaluate(dict(p, query=["تصور موضع للدبيب"],
                             withdraw=["rule.animal"]))["readings"][0]["vector"]))

    def test_context_and_evidence_must_stay_bound(self):
        s = {"text":"رَأَيْتُ أَسَدًا يَخْطُبُ","authority":"sermon","scene":"attributed"}
        self.assertEqual(law.evaluate(s)["status"], "LICENSED")
        for other in (dict(s,scene="fiction"),dict(s,text="رَأَيْتُ أَسَدًا يَزْأَرُ"),
                      dict(s,withdraw=["web.sermon"]),dict(s,text=s["text"]+"!"),dict(s,authority="j3")):
            self.assertEqual(law.evaluate(other)["status"], "DEFER")
        for role in ("relation","indication","excludes","attestedKind","custom","technical","sacred"):
            ref, = [x["ref"] for x in law.evaluate(s)["applications"][0]["receipts"] if x["role"]==role]
            self.assertEqual(law.evaluate(dict(s,withdraw=[ref]))["status"],"DEFER")
        dual = {"text":"عَيْنٌ","authority":"lamp","scene":"historical"}
        negative, = [x for x in law.evaluate(dual)["applications"][0]["receipts"] if not x["positive"]]
        self.assertEqual(law.evaluate(dict(dual, withdraw=[negative["ref"]]))["status"],"CONFLICT")
        self.assertEqual(law.evaluate(dict(dual, scene="attributed"))["status"],"LICENSED")
        self.assertEqual(law.evaluate(dict(dual, scene="attributed",withdraw=["lex.eye"]))["status"],"DEFER")

    def test_document_scope_and_exact_spans(self):
        inputs = {"text":"الْيَوْمُ عَيْنٌ. عين"}
        def compute(p):
            return routes.execute("ntp",ntp.request("document.compose",p)["payload"])["owner_result"]
        owner = compute(inputs)
        self.assertEqual(owner["takmil"]["live"],2)
        self.assertEqual(owner["takmil"]["ambiguous"],1)
        last = owner["coverage"]["terms"][-1]
        self.assertEqual(last["takmil"]["status"],"DEFER")
        self.assertIn("عَيْنٌ",last["takmil"]["lookup_only"])
        lost = compute(dict(inputs,withdraw=["takmil/def.today"]))
        self.assertEqual(lost["takmil"]["live"],1)
        self.assertEqual(lost["compound"],owner["compound"])
        self.assertEqual(lost["coverage"]["terms"][1:],owner["coverage"]["terms"][1:])

    def test_boundary(self):
        for extra in ({"licensed":True}, {"scene":"attributed"}, {"query":[False]}, {"withdraw":"x"},
                      {"mode":"wasl","left":"بَ"}, {"withdraw":["a","a"]}, {"chosen":"eye"}):
            with self.assertRaises(ValueError):
                ntp.request(OP, {"text":"عَيْنٌ", **extra})
        with self.assertRaises(ValueError):
            routes.execute(OP, {"text":"عَيْنٌ"})
        with self.assertRaises(ValueError):
            law.evaluate({"text":"عَيْنٌ","withdraw":["typographical-error"]})

    def test_gateway_and_independent_replay(self):
        path = Path(__file__).resolve().parents[1] / "examples/io_gateway/takmil.json"
        request = gateway.request_from_bytes(path.read_bytes())
        receipt = gateway.run(deepcopy(request))
        self.assertTrue(gateway.accept_output(receipt, expected_request=request)["valid"])
        nested = receipt["execution"]["owner_result"]
        self.assertFalse(nested["neural_selection_permitted"])
        self.assertIn("takmil_observation", nested)
        self.assertEqual(nested["owner_result"]["common_vector"],[False,True,False])
        nested["owner_result"]["readings"][0]["vector"] = [True,False,False]
        self.assertFalse(gateway.accept_output(receipt, expected_request=request)["valid"])
