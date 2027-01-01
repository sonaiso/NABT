"""Opt-in composition tests with synthetic owner dependencies, never native receipts."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
from hashlib import sha256
import unittest
from unittest.mock import patch
from tools.grammar_catalog import orchestration as o
from tools.grammar_catalog import semantic_projection as sp
from tools.grammar_catalog import gateway_routes
from tests.test_lafz_semantic_projection import fixture


def usage_fixture(text='قُرْءُ'):
    r, atoms = fixture()
    raw = text.encode(); sid = 'semantic_fixture'
    r['frame']['occurrence'].update(source=sid, raw=text, revision=sha256(raw).hexdigest(), end_byte=len(raw))
    r['known'] = [atoms[k] for k in ('established:qur_tuhr','established:qur_hayd','used:qur_tuhr','not-used:qur_hayd')]
    native = sp.owner.evaluate_request(r)
    report = {'native_checked': True, 'acquisition_scan_complete': True, 'context': {'profile_id': 'linguistic'},
              'source': {'source_id': sid, 'raw_text': text, 'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)},
              'occurrences': [{'native_request': r, 'native_result': native, 'candidates': native['rows']}]}
    digest = o.digest(report)
    app = {'accepted': True, 'frame': r['frame'], 'owner_result_ref': '/owner_report/occurrences/0/candidates/0',
           'owner_report_sha256': digest, 'source_id': sid, 'source_sha256': sha256(raw).hexdigest(),
           'concept_reference': {'owner': {'sense_id': 'qur_tuhr'}},
           'identity_alignment': {'status': 'EXACT_EXISTING_OWNER_ID'}}
    return {'source': {'id': sid, 'text': text, 'sha256': sha256(raw).hexdigest()},
            'owner_report': report, 'owner_report_sha256': digest, 'applications': [app],
            'majaz_candidates': [], 'status': 'SCOPED_SOURCE_USE_APPLICATIONS'}


@contextmanager
def mocked_owners(usage, stop=None, graph_usage=True):
    """Only small Python wiring kernels execute for real."""
    def shape(p, source):
        return {'source_id': source['id'], 'source_sha256': source['sha256']}, stop != 'orthography'
    def lexical(p, source):
        return {'source_id': source['id'], 'source_sha256': source['sha256'],
                'occurrences': [{'occurrence_id': 'word0', 'readings': [{'kind': 'unknown' if stop == 'word_kind' else 'noun'}]}]}, stop != 'morphology', None
    def syntax(p, source, model):
        clause = {'clause_id': 'clause0', 'span': [0, len(p['text'].encode())],
                  'force': 'AMBIGUOUS' if stop == 'mantuq' else 'ASSERTION',
                  'analyses': [{'references_complete': True, 'licensed_syntax': True, 'rejected_candidate': False}]}
        return {'source_id': source['id'], 'source_sha256': source['sha256'], 'claims': [], 'clauses': [clause]}, stop != 'syntax'
    graph = {'concept_graph': {'nodes': []}}
    if graph_usage: graph['usage_witness'] = usage
    with ExitStack() as stack:
        stack.enter_context(patch.object(o, '_shape', side_effect=shape))
        stack.enter_context(patch.object(o, '_lexical', side_effect=lexical))
        stack.enter_context(patch.object(o, '_syntax', side_effect=syntax))
        stack.enter_context(patch.object(o, 'inventory', return_value={'views': o.table()['views']}))
        analyze = stack.enter_context(patch('tools.lexical_training.cognitive_graph.analyze', return_value=graph))
        yield analyze


class SemanticOrchestration(unittest.TestCase):
    def setUp(self):
        self.usage = usage_fixture()
        self.request = {'text': self.usage['source']['text'], 'source_id': self.usage['source']['id'],
                        'usage_context': {'profile_id': 'linguistic'}, 'semantic_projection': {'source_version': 'fixture-v1'}}
    def run_request(self, request=None, stop=None, graph_usage=True):
        with mocked_owners(self.usage, stop, graph_usage):
            return o.run(self.request if request is None else request, _recover=False)
    def test_option_adds_view_without_changing_existing_report_or_ledger(self):
        before = self.run_request({k: v for k,v in self.request.items() if k != 'semantic_projection'})
        after = self.run_request(); view = after.pop('semantic_projection')
        self.assertEqual(o.wire(before), o.wire(after))
        self.assertEqual(view['status'], 'SCOPED_SOURCE_SENSE_CLAIMS')
        self.assertTrue(view['mantuq_predecessor_closed_within_owner_scope'])
        self.assertFalse(view['grammar_path_certified']); self.assertFalse(view['world_truth_established'])
        self.assertEqual(after['status'], 'DEFER'); self.assertFalse(after['dispatch_ledger'][-1]['closed'])
    def test_public_option_never_accepts_receipts_licenses_or_occurrences(self):
        invalid = [True, {}, {'source_version': True}, {'source_version': ''}, {'source_version': ' x'},
                   {'source_version': 'x\n'}, {'source_version': 'x'*129}]
        for key in ('raw_projection', 'owner_report', 'occurrences', 'licensed', 'closed_pool', 'known', 'ledger'):
            invalid.append({'source_version': 'v1', key: True})
        for option in invalid:
            with self.subTest(option=option), self.assertRaises(ValueError):
                o.validate({**self.request, 'semantic_projection': option})
    def test_gateway_validates_option_in_existing_route(self):
        gateway_routes.validate('cognitive.orchestrate', self.request)
        with self.assertRaises(ValueError):
            gateway_routes.validate('cognitive.orchestrate', {**self.request, 'semantic_projection': {'source_version': 'v1', 'accepted': True}})
    def test_every_lower_stop_blocks_semantic_projection_execution(self):
        for stage in ('orthography', 'morphology', 'word_kind', 'syntax', 'mantuq'):
            with self.subTest(stage=stage), mocked_owners(self.usage, stop=stage) as analyze:
                with patch('nabt.lafz_raw_cells.project', side_effect=AssertionError('early projection')):
                    result = o.run(self.request, _recover=False)
            analyze.assert_not_called()
            self.assertEqual(result['stopped_at'], stage)
            self.assertEqual(result['semantic_projection']['Residuals'][0]['reason'], 'ORIGINAL_MANTUQ_PREDECESSOR_NOT_CLOSED')
    def test_occurrence_request_is_derived_from_fresh_owner_not_public_option(self):
        with mocked_owners(self.usage) as analyze:
            result = o.run(self.request, _recover=False)
        view = result['semantic_projection']
        self.assertEqual(analyze.call_args.args[0], {k:v for k,v in self.request.items() if k != 'semantic_projection'})
        self.assertEqual(view['source_projection_request']['occurrences'],
                         [{'id': 'usage_0', 'byte_start': 0, 'byte_end': len(self.request['text'].encode())}])
        self.assertEqual(view['sense_claims'][0]['raw_occurrence_key'], view['raw_projection']['occurrences'][0]['key'])
        self.assertEqual(view['raw_projection']['authority'], 'ENCODING_ONLY')
    def test_unavailable_existing_owner_stays_defer(self):
        result = self.run_request(graph_usage=False)
        self.assertEqual(result['semantic_projection']['Residuals'][0]['reason'], 'EXISTING_USAGE_OWNER_NOT_AVAILABLE')
    def test_foreign_occurrence_is_rejected_before_projection(self):
        self.usage['owner_report']['occurrences'][0]['native_request']['frame']['occurrence']['source'] = 'other'
        self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
        with self.assertRaisesRegex(ValueError, 'NONLOCAL_USAGE_OCCURRENCE'): self.run_request()
    def test_stale_revision_is_rejected_before_projection(self):
        self.usage['owner_report']['occurrences'][0]['native_request']['frame']['occurrence']['revision'] = '0'*64
        self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
        with self.assertRaisesRegex(ValueError, 'NONLOCAL_USAGE_OCCURRENCE'): self.run_request()
    def test_unestablished_convention_preserves_merged_rows_without_keyerror(self):
        self.usage['owner_report']['context']['profile_id'] = None
        self.usage['owner_report']['occurrences'] = [{'profile_readings': [], 'candidates': []}]
        self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
        self.usage.update(applications=[], status='DEFER', reason='CONVENTION_PROFILE_UNESTABLISHED')
        result = self.run_request()['semantic_projection']
        self.assertEqual(result['status'], 'DEFER'); self.assertFalse(result['sense_claims'])
        self.assertEqual(result['Residuals'][0]['reason'], 'CONVENTION_PROFILE_UNESTABLISHED')
        self.assertIsNone(result['raw_projection'])
    def test_native_unavailable_or_exhausted_does_not_scan_partial_occurrences(self):
        for status in ('VERIFICATION_UNAVAILABLE', 'RESOURCE_EXHAUSTED'):
            self.usage['owner_report'].update(native_checked=False, acquisition_scan_complete=False, occurrences=[{}])
            self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
            self.usage.update(status=status, applications=[])
            result = self.run_request()['semantic_projection']
            self.assertEqual(result['status'], status); self.assertFalse(result['sense_claims'])
    def test_missing_explicit_mark_is_residual_even_when_owner_guard_supported(self):
        self.usage = usage_fixture('قرء'); self.request['text'] = 'قرء'
        result = self.run_request()['semantic_projection']
        self.assertEqual(result['status'], 'DEFER'); self.assertFalse(result['sense_claims'])
        self.assertEqual(result['raw_projection']['occurrences'][0]['status'], 'DEFER')
        self.assertEqual(result['Residuals'][0]['reason'], 'MISSING_EXACT_PROJECTED_OCCURRENCE')
    def test_overlapping_owner_occurrences_are_not_silently_discarded(self):
        item = deepcopy(self.usage['owner_report']['occurrences'][0])
        item['native_request']['frame']['occurrence']['end_byte'] = len('قُ'.encode())
        self.usage['owner_report']['occurrences'].append(item)
        self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
        result = self.run_request()['semantic_projection']
        self.assertEqual(result['status'], 'REJECT'); self.assertFalse(result['sense_claims'])
        self.assertEqual(result['Residuals'][0]['reason'], 'EMPTY_OVERLAPPING_OR_UNSORTED_OCCURRENCE')
    def test_empty_occurrence_inventory_never_manufactures_claim(self):
        self.usage['owner_report']['occurrences'] = []
        self.usage['owner_report_sha256'] = o.digest(self.usage['owner_report'])
        self.usage['applications'] = []
        result = self.run_request()['semantic_projection']
        self.assertFalse(result['sense_claims']); self.assertEqual(result['Residuals'][0]['reason'], 'NO_EXISTING_OWNER_OCCURRENCE')
    def test_source_recovery_does_not_inherit_semantic_option_or_usage_context(self):
        for enabled in (False, True):
            request = self.request if enabled else {k:v for k,v in self.request.items() if k != 'semantic_projection'}
            recovery = {'derived_sources': [{'text': 'قُرْءُ', 'sha256': sha256('قُرْءُ'.encode()).hexdigest()}]}
            with mocked_owners(self.usage, stop='orthography'), patch('tools.arabic_training.source_reading.analyze', return_value=recovery):
                result = o.run(request)
            child = result['conditional_readings'][0]
            self.assertNotIn('semantic_projection', child['result'])
            self.assertEqual(child['withheld_parent_context'], ['usage_context'] + (['semantic_projection'] if enabled else []))
            self.assertFalse(child['parent_claim_promoted'])

if __name__ == '__main__': unittest.main()
