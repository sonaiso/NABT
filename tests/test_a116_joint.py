"""Counterexamples, complete bounded premise masks and a separate NTP dispatch gate."""
import itertools
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
from nabt.cognitive_fde import joint_coverage as joint
from nabt.codec import decode_number, unpack_cells
from nabt.machine import _load_table
from tools.grammar_catalog import a116_joint as adapter
from tools.lexical_training import train_a116_joint_missing as trained

class TestA116Joint(unittest.TestCase):
    def test_exhaustive_small_and_fixed_large(self):
        t = _load_table()
        out=joint.coverage()
        expected=[(84,84),(9436,9436),(987840,1052128),(104650672,110116720),(11059529712,11666282992)]
        for row,(w,v) in zip(out["lengths"],expected):
            n=row["cells"]
            self.assertEqual(sum(row["state_histogram"]),116**n)
            self.assertEqual((row["wasl"],row["waqf"]),(w,v))
            if n<=3:
                h=Counter()
                for xs in itertools.product(range(116),repeat=n):
                    q=0
                    for a in xs:q=t.transitions[q][a][0]
                    h[q]+=1
                self.assertEqual(row["state_histogram"],[h[q] for q in range(97)])
        self.assertEqual(out["single_syllable_candidates"],
                         {"CV":84,"CVV":84,"CVC":2296,"CVVC":2352,"CVCC":64288,"CVVCC":65856})
        self.assertFalse(out["arabic_phenomena_closed"])

    def test_pair_join_counterexample_and_mode(self):
        for ids in ([4,107,4],[5,107,7],[4,3,7]):
            self.assertEqual(joint.evaluate({"cells":ids,"mode":"wasl"})["fde_status"],"VERIFIED")
        self.assertEqual(joint.evaluate({"cells":[4,107,7],"mode":"wasl"})["fde_status"],"REFUTED")
        self.assertEqual(joint.evaluate({"cells":[4,107,7],"mode":"waqf"})["fde_status"],"VERIFIED")

    def test_identity_and_all_span_partitions(self):
        for n in range(1,6):
            cells=[4,107,7,10,115][:n]
            r=joint.evaluate({"cells":cells,"mode":"waqf"})
            i=r["identity"]
            self.assertEqual(Fraction(i["exact_decimal"]),Fraction(i["prefix_numerator"],128**n))
            self.assertEqual(decode_number(i["native_number"]),tuple(cells))
            self.assertEqual(unpack_cells(bytes.fromhex(i["packed_hex"])),tuple(cells))
            seen=set()
            for parts in r["span_candidates"]:
                cuts=tuple(tuple(p["cell_span"]) for p in parts)
                self.assertNotIn(cuts,seen);seen.add(cuts)
                rebuilt=[]
                pos=0
                for p in parts:
                    a,b=p["cell_span"]
                    self.assertEqual(a,pos);self.assertGreater(b,a);pos=b
                    rebuilt.extend(decode_number(p["native_number"]))
                self.assertEqual(pos,n);self.assertEqual(rebuilt,cells)
            self.assertEqual(len(seen),2**(n-1))
            self.assertEqual(r["linguistic_role"],"DEFER")
            self.assertFalse(r["source_alignment_established"])

    def test_all_missing_masks_and_proposal(self):
        for mode in ("wasl","waqf"):
            for flags in itertools.product((0,1),repeat=5):
                w=sorted(k for k,b in zip(joint.PREMISES,flags) if b)
                r=adapter.evaluate({"cells":[4,107,7],"mode":mode,"withdraw":w})
                self.assertEqual(r["minimal_missing_on_declared_support"],[w])
                self.assertEqual(r["fde_status"],"UNVERIFIED" if w else ("REFUTED" if mode=="wasl" else "VERIFIED"))
                self.assertEqual(r["neural_observation"]["status"],"CONFORMS_TO_EXACT_FDE")
                self.assertFalse(r["neural_selection_permitted"])

    def test_withdraw_restore_invalidates_old_receipt(self):
        _,_,l,e,claim,chosen,_,_=joint.evidence({"cells":[4,107,7],"mode":"wasl"})
        old=e.evaluate(claim);self.assertTrue(e.verify_receipt(old))
        for k in joint.PREMISES:
            l.withdraw(k);self.assertEqual(e.evaluate(claim).status,"UNVERIFIED")
            self.assertFalse(e.verify_receipt(old))
            new=l.restore(k);l.approve(k,"installed-finite-law",new.revision)
            self.assertEqual(e.evaluate(claim).status,"REFUTED")
            self.assertFalse(e.verify_receipt(old))

    def test_reject_malformed_and_model_loss_does_not_change_owner(self):
        for payload in ({"cells":[True],"mode":"wasl"},{"cells":[116],"mode":"wasl"},
                        {"cells":[4]*6,"mode":"wasl"},{"cells":[4],"mode":"other"},
                        {"cells":[4],"mode":"wasl","proof":True},{"cells":[4],"mode":"wasl","withdraw":["bogus"]}):
            with self.assertRaises(ValueError):joint.validate(payload)
        p={"cells":[4,107,7],"mode":"wasl"}
        baseline=adapter.evaluate(p)
        with patch.object(adapter,"MODEL",Path("/nonexistent/nabt-test-model.json")):
            no_model=adapter.evaluate(p)
        self.assertEqual(no_model["neural_observation"]["status"],"MODEL_UNAVAILABLE_OR_INVALID")
        self.assertEqual({k:v for k,v in baseline.items() if k!="neural_observation"},
                         {k:v for k,v in no_model.items() if k!="neural_observation"})

    def test_training_is_replayable(self):
        import json
        self.assertEqual(trained.train(),json.loads(trained.PATH.read_text()))
        self.assertEqual(trained.train()["fit"]["all_masks"]["exact_masks"],32)

    def test_original_ntp_dispatch(self):
        from tools.grammar_catalog import ntp, gateway_routes
        p={"cells":[4,107,7],"mode":"wasl"}
        r=ntp.request("a116.joint",p)
        self.assertEqual(r["route"],"ntp")
        value=gateway_routes.execute(r["route"],r["payload"])
        self.assertEqual(value["owner_result"]["fde_status"],"REFUTED")
        self.assertEqual(value["authority"],"FINITE_SHAPE_ONLY")
        self.assertFalse(value["neural_selection_permitted"])
        with self.assertRaises(ValueError):gateway_routes.execute("a116.joint",p)
