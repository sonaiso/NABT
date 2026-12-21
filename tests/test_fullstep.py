"""Finite regression probes. These do not assert that a weight run happened."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]/'integrations/fiber116'
sys.path.insert(0,str(HERE))
from check_fullstep import RUN, totals, read, margins
from tools.grammar_catalog import fiber116, fiber116_open, thought116
import motive_review


class FullStep(unittest.TestCase):
    def test_inventory(self):
        table=read(RUN/'tensor_counts.json')
        report=totals(table)
        self.assertEqual(report['parameters'],7000559616)
        self.assertEqual(report['changed'],14121075)
        self.assertEqual(report['nonzero_grad'],6738792239)
        for i in range(32):
            rows=[row for k,row in table.items() if k.startswith(f'model.layers.{i}.')]
            self.assertEqual((len(rows),sum(r[0] for r in rows)), (9,202383360))
            self.assertGreater(min(r[2] for r in rows),0)
        for bad in (True,0,-2,262144001):
            broken=deepcopy(table)
            broken['lm_head.weight'][2]=bad
            with self.assertRaises(ValueError):
                totals(broken)
        table.pop('model.layers.25.input_layernorm.weight')
        with self.assertRaises(ValueError):
            totals(table)

    def test_original_and_counterexample(self):
        a='عَلَمٌ'
        b='عِلْمٌ'
        self.assertNotEqual(fiber116_open.encode(a),fiber116_open.encode(b))
        self.assertEqual('علم', ''.join(c for c in a if c.isalpha()))
        self.assertEqual('علم', ''.join(c for c in b if c.isalpha()))
        self.assertEqual(fiber116_open.decode(fiber116_open.encode('ب'*4080)), 'ب'*4080)
        with self.assertRaises(ValueError):
            thought116.validate('ب'*4080, {})
        base=fiber116._ledger()['model']
        self.assertEqual(len(margins(base)),822)
        flipped=deepcopy(base)
        flipped['cells'][0][0] *= -1
        with self.assertRaises(ValueError):
            fiber116._validate_tree(flipped)

    def test_fail_closed_until_calibration(self):
        raw=read(RUN/'updated_margins.json')
        with self.assertRaises(ValueError):
            fiber116._validate_tree(raw)
        self.assertEqual(sum(x*y>0 for x,y in
             zip(margins(raw),margins(fiber116._ledger()['model']),strict=True)),740)
        adjusted=read(RUN/'candidate_margins.json')
        fiber116._validate_tree(adjusted)
        self.assertNotEqual(adjusted['weights_sha256'],fiber116._ledger()['model']['weights_sha256'])
        self.assertFalse(read(RUN/'preview.json')['installed'])

    def test_observations_and_empty_reviews(self):
        file=HERE/'motives_ud.json'
        info=read(file)
        counts=info['counts']
        self.assertFalse(info['human_adjudication'] or info['exhaustive'])
        self.assertEqual((counts['sentences'],counts['recovered_source']), (1680,1680))
        self.assertEqual(counts['admitted']+counts['over_budget'],1680)
        self.assertEqual(counts['with_active_judgment'],0)
        records=[x for source in info['samples'].values() for x in source['occurrences']]
        noncontrols=[x for x in records if x['marker_class']!='cause_control']
        readings=[x for x in noncontrols if x['textual_code']!='other_use']
        self.assertEqual((len(records),len(noncontrols),len(readings)), (91,69,61))
        self.assertEqual(Counter(len(x['possible']) for x in readings),{0:45,1:13,2:3})
        self.assertEqual(sum(x['active_link_in_window'] is not None for x in readings),47)
        forms=motive_review.inventory(file)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'annotator.csv'
            motive_review.sheet(forms,p,'one')
            with self.assertRaises(ValueError):
                motive_review.load(forms,p)

    def test_out_of_sample_novelty(self):
        fresh=read(HERE/'fullstep_fresh.json')
        existing=read(HERE/'needs116.json')+read(HERE/'needs_fresh.json')+read(HERE/'needs_challenge.json')
        self.assertEqual(len({x['text'] for x in fresh}),26)
        self.assertFalse({x['text'] for x in fresh}&{x['text'] for x in existing})
        self.assertEqual(sum(not x['cues'] for x in fresh),5)
        self.assertEqual(sum(len(x['cues']) for x in fresh),24)


if __name__=='__main__':
    unittest.main()
