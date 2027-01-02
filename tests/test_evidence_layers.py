import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.cognitive_fde import evidence_layers as layers
from nabt.cognitive_fde.core import EvidenceRef, Rejected
from tools.cognitive_fde.evidence_law import Witness


class EvidenceLayersTests(unittest.TestCase):
    def test_installed_partition_and_dependencies(self):
        report = layers.curriculum_report()
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual((report['stage_count'], report['objective_count']), (13, 66))
        root = Path(__file__).resolve().parents[1] / 'evidence'
        contract = json.loads((root / 'learning_completion_v1/stages.json').read_bytes())
        goals = json.loads((root / 'cognitive_curriculum_v1/learning_framework.json').read_bytes())
        actual = [g for r in report['stages'] for g in r['objective_ids']]
        self.assertCountEqual(actual, [g['id'] for g in goals['objectives']])
        self.assertEqual(len(set(actual)), 66)
        for stage, row in zip(contract['stages'], report['stages'], strict=True):
            self.assertEqual(stage['id'], row['id'])
            self.assertEqual(stage['prerequisites'], row['blocked_by'])
            self.assertEqual(row['action'], 'DEFER')
            self.assertFalse(row['licensed'])
            self.assertFalse(row['assessment']['selected'])
            self.assertEqual(row['minimal_missing'], sorted(set(row['minimal_missing'])))
        by_stage = {row['id']: row for row in report['stages']}
        for obligation in contract['full_path_obligations']:
            for sid in obligation['stage_ids']:
                gate = sid + ':owner:' + obligation['id']
                self.assertIn(gate, by_stage[sid]['assessment']['missing'])
                self.assertIn(gate, by_stage['L13']['minimal_missing'])

    def test_symbolic_replay_cannot_certify_audio_or_morphology(self):
        report = layers.curriculum_report()
        self.assertEqual(report['observations']['L02']['singleton_roundtrips'], 29 * 4)
        self.assertEqual(report['observations']['L03']['scope'], 'SYMBOLIC_ONLY')
        self.assertFalse(report['independent_audio_licensed'])
        self.assertFalse(report['root_pattern_licensed'])
        self.assertIn('lang.root_pattern', report['stages'][4]['objective_ids'])
        for row in report['stages'][2:]:
            self.assertIn('L03:audio:independent_quantity', row['minimal_missing'])
            self.assertIn('L03:audio:independent_boundaries', row['minimal_missing'])
            self.assertIn('L03:audio:occurrence_identity', row['minimal_missing'])
            self.assertIn('L03:audio:time_alignment', row['minimal_missing'])
        # Parallel L06 and L07 do not depend on each other.
        self.assertFalse(any(k.startswith('L06:') for k in report['stages'][6]['minimal_missing']))

    def test_child_witness_cannot_pay_for_open_parent(self):
        parent = {'licensed': False, 'minimal_missing': ['L03:audio:independent_inventory']}
        stage = dict(id='L04', label_ar='اختبار', objective_ids=['x'], prerequisites=['L03'])
        witness = Witness(EvidenceRef('test', 1), 'external', 'test_source',
                          frozenset({'L04:objective:x', *parent['minimal_missing']}),
                          ceil=3, cost=1, depth=1, external=True, not_derived=True, scope_ok=True,
                          hash_ok=True, model_generated=False, approved=True, live=True)
        row = layers._gate(stage, [], {'L03': parent}, [witness])
        self.assertFalse(row['assessment']['missing'])
        self.assertIn('L03:audio:independent_inventory', row['minimal_missing'])
        self.assertFalse(row['licensed'])
        self.assertEqual(row['action'], 'DEFER')
        retry = layers._gate(stage, [], {'L03': parent})
        self.assertIn('L04:objective:x', retry['minimal_missing'])

    def test_no_caller_override_or_drift(self):
        with self.assertRaises(TypeError):
            layers.curriculum_report(licensed=True)
        with patch.object(Path, 'read_bytes', return_value=b'{}'), self.assertRaises(Rejected):
            layers.curriculum_report()
