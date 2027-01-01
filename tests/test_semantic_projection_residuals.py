"""Occurrence-local residual diagnostics; native tests require explicit opt-in."""
from copy import deepcopy
from hashlib import sha256
import os
import unittest

from tools.grammar_catalog import semantic_projection as projection
from tools.grammar_catalog.semantic_projection import owner, opposite
from tests.test_lafz_semantic_projection import InternalOwnerBinding


def resolve(value, pointer):
    for token in pointer.split('/')[1:]:
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


class SemanticResiduals(unittest.TestCase):
    def setUp(self):
        self.s = InternalOwnerBinding()
        self.s.setUp()
        self.s.assess = projection.assess_from_owner

    def digest_owner(self):
        s = self.s
        value = sha256(owner.canonical_json(s.usage['owner_report']).encode()).hexdigest()
        s.usage['owner_report_sha256'] = value
        for app in s.usage['applications']:
            app['owner_report_sha256'] = value

    def replace_request(self, request):
        s = self.s
        response = owner.evaluate_request(request)
        s.usage['owner_report']['occurrences'] = [
            {'native_request': request, 'native_result': response, 'candidates': response['rows']}]
        self.digest_owner()

    def assess(self):
        s = self.s
        before = deepcopy(s.usage)
        result = s.assess(s.raw, s.sid, s.usage,
                         raw_projection=s.projection, projection_request=s.kw)
        self.assertEqual(s.usage, before)
        self.assertEqual(result['owner_bridge_report'], before)
        self.assertFalse(result['grammar_path_certified'])
        self.assertFalse(result['world_truth_established'])
        for residual in result['Residuals']:
            for key in ('trace_ref', 'occurrence_ref', 'claim_ref', 'application_ref', 'owner_candidate_ref'):
                if key in residual:
                    self.assertIsNotNone(resolve(result, residual[key]))
        return result

    def missing_exclusion(self):
        r = deepcopy(self.s.r)
        r['known'] = [a for a in r['known']
                      if not (a['value']['kind'] == 'used' and not a['positive'])]
        self.replace_request(r)
        return r

    def test_missing_exclusion_has_exact_local_trace_and_fixed_plan(self):
        self.missing_exclusion()
        result = self.assess()
        self.assertEqual(result['status'], 'DEFER')
        rows = [r for r in result['Residuals'] if r['reason'] == 'MISSING_SIGNED_PREMISES']
        self.assertEqual(len(rows), 1)
        residual = rows[0]
        trace = resolve(result, residual['trace_ref'])
        self.assertEqual(residual['missing_atoms'], trace['missing_atoms'])
        self.assertEqual(residual['add_only_minimal_completion'], trace['add_only_minimal_completion'])
        self.assertEqual(residual['scope'], self.s.r['frame']['occurrence']['context'])
        self.assertEqual(residual['byte_span'], [0, len(self.s.raw)])
        self.assertEqual(residual['missing_atoms'][0]['value']['sense'], 'qur_hayd')
        self.assertIs(residual['missing_atoms'][0]['positive'], False)
        refuted = [x for x in result['Residuals'] if x['reason'] == 'REFUTED_SIGNED_PREMISES']
        self.assertTrue(refuted)
        self.assertTrue(all(not x['conflicted_atoms'] for x in refuted))

    def test_clean_selected_sense_does_not_report_refuted_rival_as_gap(self):
        result = self.assess()
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertFalse(result['projection_traces'][0]['candidate_traces'][1]['ready'])
        self.assertTrue(result['projection_traces'][0]['candidate_traces'][1]['blocked_atoms'])
        self.assertEqual(result['Residuals'], [])

    def test_conflicted_guard_is_distinct_from_refuted_guard_and_not_add_only(self):
        r = deepcopy(self.s.r)
        used = next(a for a in r['known'] if a['value']['kind'] == 'used' and a['positive'])
        r['known'].append(opposite(used))
        self.replace_request(r)
        result = self.assess()
        self.assertEqual(result['status'], 'CONFLICT')
        conflict = [x for x in result['Residuals'] if x['reason'] == 'CONFLICTING_SIGNED_PREMISES']
        refuted = [x for x in result['Residuals'] if x['reason'] == 'REFUTED_SIGNED_PREMISES']
        self.assertTrue(conflict)
        self.assertTrue(all(x['conflicted_atoms'] for x in conflict))
        self.assertTrue(all(x['add_only_minimal_completion'] is None for x in conflict))
        self.assertTrue(all(not x['conflicted_atoms'] for x in refuted))

    def test_duplicate_unready_candidates_keep_distinct_trace_positions(self):
        r = self.missing_exclusion()
        r['designations'].append(deepcopy(r['proposed'][0]['designation']))
        r['proposed'] = owner.enumerate_candidates(r['frame'], r['designations'], r['relations'])
        self.replace_request(r)
        result = self.assess()
        self.assertEqual(len(result['projection_traces'][0]['candidate_traces']), 3)
        refs = [x['trace_ref'] for x in result['Residuals']]
        self.assertEqual(refs, ['/projection_traces/0/candidate_traces/'+str(i) for i in range(3)])
        self.assertEqual(result['projection_traces'][0]['owner_result']['rows'][0]['candidate'],
                         result['projection_traces'][0]['owner_result']['rows'][2]['candidate'])

    def test_matching_editorial_application_records_identity_gap_without_promotion(self):
        self.s.usage['applications'][0]['identity_alignment']['status'] = 'SCOPED_EDITORIAL_ALIGNMENT'
        result = self.assess()
        self.assertEqual(result['status'], 'DEFER')
        self.assertFalse(result['sense_claims'])
        self.assertEqual(len(result['projection_traces'][0]['sense_claims']), 1)
        self.assertEqual(len(result['Residuals']), 1)
        gap = result['Residuals'][0]
        self.assertEqual(gap['reason'], 'MISSING_EXACT_OWNER_SENSE_ALIGNMENT')
        self.assertEqual(gap['application_ref'], '/owner_bridge_report/applications/0')
        self.assertEqual(gap['trace_ref'], '/projection_traces/0/candidate_traces/0')

    def test_later_exact_application_discharges_editorial_gap_for_same_claim(self):
        exact = deepcopy(self.s.usage['applications'][0])
        self.s.usage['applications'][0]['identity_alignment']['status'] = 'SCOPED_EDITORIAL_ALIGNMENT'
        self.s.usage['applications'].append(exact)
        result = self.assess()
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertEqual(result['Residuals'], [])
        self.assertEqual(len(result['owner_bridge_report']['applications']), 2)

    def test_foreign_editorial_application_does_not_add_gap_to_exact_local_claim(self):
        foreign = deepcopy(self.s.usage['applications'][0])
        foreign['identity_alignment']['status'] = 'SCOPED_EDITORIAL_ALIGNMENT'
        foreign['source_id'] = 'foreign-source'
        self.s.usage['applications'].insert(0, foreign)
        result = self.assess()
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertEqual(result['Residuals'], [])

    def two_occurrences(self, conflict=False):
        s = self.s
        word = s.raw
        raw = word+b' '+word
        first = deepcopy(s.r)
        first['frame']['occurrence'].update(raw=raw.decode(), revision=sha256(raw).hexdigest())
        second = deepcopy(first)
        second['frame']['occurrence'].update(start_byte=len(word)+1, end_byte=len(raw))
        if conflict:
            used = next(a for a in second['known'] if a['value']['kind'] == 'used' and a['positive'])
            second['known'].append(opposite(used))
        else:
            second['known'] = [a for a in second['known']
                               if not (a['value']['kind'] == 'used' and not a['positive'])]
        occurrences = []
        for request in (first, second):
            response = owner.evaluate_request(request)
            occurrences.append({'native_request': request, 'native_result': response, 'candidates': response['rows']})
        s.usage['owner_report']['occurrences'] = occurrences
        s.usage['owner_report']['source'].update(raw_text=raw.decode(), sha256=sha256(raw).hexdigest(), bytes=len(raw))
        s.usage['source'].update(text=raw.decode(), sha256=sha256(raw).hexdigest())
        s.usage['applications'][0].update(frame=first['frame'], source_sha256=sha256(raw).hexdigest())
        s.raw = raw
        s.kw['occurrences'] = [{'id':'first','byte_start':0,'byte_end':len(word)},
                               {'id':'second','byte_start':len(word)+1,'byte_end':len(raw)}]
        s.projection = s.raw_cells.project(raw, **s.kw)
        self.digest_owner()

    def test_claim_in_first_occurrence_does_not_erase_missing_second_occurrence(self):
        self.two_occurrences()
        result = self.assess()
        self.assertEqual(result['status'], 'SCOPED_SOURCE_SENSE_CLAIMS')
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertTrue(result['Residuals'])
        self.assertTrue(all(x['trace_ref'].startswith('/projection_traces/1/') for x in result['Residuals']))

    def test_claim_in_first_occurrence_does_not_erase_conflict_in_second(self):
        self.two_occurrences(conflict=True)
        result = self.assess()
        self.assertEqual(result['status'], 'CONFLICT')
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertTrue(any(x['reason'] == 'CONFLICTING_SIGNED_PREMISES' for x in result['Residuals']))
        self.assertTrue(all(x['trace_ref'].startswith('/projection_traces/1/') for x in result['Residuals']))

    def test_conflicted_rival_still_reported_when_same_occurrence_has_clean_claim(self):
        r = deepcopy(self.s.r)
        rival = next(a for a in r['known'] if a['value']['kind'] == 'established'
                     and a['value']['designation']['id'] == 'qur_hayd')
        r['known'].append(opposite(rival))
        self.replace_request(r)
        result = self.assess()
        self.assertEqual(result['status'], 'CONFLICT')
        self.assertEqual(len(result['sense_claims']), 1)
        self.assertEqual(len(result['Residuals']), 1)
        self.assertEqual(result['Residuals'][0]['reason'], 'CONFLICTING_SIGNED_PREMISES')
        self.assertEqual(result['Residuals'][0]['trace_ref'], '/projection_traces/0/candidate_traces/1')

    def test_nonclosed_occurrence_reports_its_actual_trace_status(self):
        r = deepcopy(self.s.r)
        r['proposed'] = r['proposed'][:1]
        self.replace_request(r)
        result = self.assess()
        self.assertEqual(result['status'], 'DEFER')
        self.assertEqual(result['Residuals'][0]['reason'], 'OWNER_OCCURRENCE_NOT_READY')
        self.assertEqual(result['Residuals'][0]['projection_status'], 'DEFER_SCOPE_NOT_CLOSED')


@unittest.skipUnless(os.environ.get('NABT_RUN_RESIDUALS_NATIVE') == '1',
                     'explicit native replay opt-in required; skips are not native PASS evidence')
class NativeSemanticResiduals(unittest.TestCase):
    """Fresh installed owners; invoke only after the concurrent NTP run finishes."""
    def run_source(self, identity, text):
        from tools.grammar_catalog import usage_witness
        from nabt import lafz_raw_cells
        request = {'text': text, 'source_id': identity, 'usage_context': {'profile_id':'linguistic'}}
        original = usage_witness.run(request)
        self.assertTrue(original['owner_report']['native_checked'])
        raw = text.encode()
        spans = sorted({(o['native_request']['frame']['occurrence']['start_byte'],
                         o['native_request']['frame']['occurrence']['end_byte'])
                        for o in original['owner_report']['occurrences']})
        projection_request = {'source_id':identity, 'source_version':'residuals-native-v1',
             'occurrences':[{'id':'occurrence-'+str(i),'byte_start':a,'byte_end':b} for i,(a,b) in enumerate(spans)]}
        raw_projection = lafz_raw_cells.project(raw, **projection_request)
        result = projection.assess_from_owner(raw, identity, original,
                     raw_projection=raw_projection, projection_request=projection_request)
        self.assertEqual(result['owner_bridge_report'], original)
        self.assertFalse(result['grammar_path_certified'])
        self.assertFalse(result['world_truth_established'])
        for row in result['Residuals']:
            if 'trace_ref' in row:
                self.assertIsNotNone(resolve(result, row['trace_ref']))
        return result

    def test_native_qur_missing_exclusion_exposes_fixed_candidate_gap(self):
        r = self.run_source('qur_missing_exclusion', 'أَعْنِي بِقُرْءِ الطُّهْرَ')
        self.assertEqual(r['status'], 'DEFER')
        self.assertTrue(any(x['reason'] == 'MISSING_SIGNED_PREMISES' and x['sense_id'] == 'qur_tuhr'
                            for x in r['Residuals']))

    def test_native_qur_complete_has_no_refuted_rival_gap(self):
        r = self.run_source('qur_complete', 'أَعْنِي بِقُرْءِ الطُّهْرَ لَا الْحَيْضَ')
        self.assertEqual(r['status'], 'SCOPED_SOURCE_SENSE_CLAIMS')
        self.assertEqual(r['Residuals'], [])

    def test_native_qur_conflict_preserves_blocking_residual(self):
        r = self.run_source('qur_conflict', 'أَعْنِي بِقُرْءِ الطُّهْرَ لَا الطُّهْرَ لَا الْحَيْضَ')
        self.assertEqual(r['status'], 'CONFLICT')
        self.assertTrue(any(x['reason'] == 'CONFLICTING_SIGNED_PREMISES'
                            and x['add_only_minimal_completion'] is None for x in r['Residuals']))

    def test_native_asad_editorial_has_explicit_unreviewed_identity_gap(self):
        r = self.run_source('asad_editorial', 'أَعْنِي بِأَسَدِ الْحَيَوَانَ الْمُفْتَرِسَ لَا الرَّجُلَ الشُّجَاعَ')
        self.assertEqual(r['status'], 'DEFER')
        self.assertFalse(r['sense_claims'])
        self.assertTrue(r['projection_traces'][0]['sense_claims'])
        self.assertTrue(any(x['reason'] == 'MISSING_EXACT_OWNER_SENSE_ALIGNMENT' for x in r['Residuals']))

    def test_native_asad_figurative_preserves_existing_positive_claim(self):
        r = self.run_source('asad_figurative', 'أَعْنِي بِأَسَدِ الرَّجُلَ الشُّجَاعَ لَا الْحَيَوَانَ الْمُفْتَرِسَ')
        self.assertEqual(r['status'], 'SCOPED_SOURCE_SENSE_CLAIMS')
        self.assertEqual(r['Residuals'], [])

    def test_native_unmarked_source_retains_raw_occurrence_gap(self):
        r = self.run_source('qur_missing_marks', 'أعني بقرء الطهر لا الحيض')
        self.assertEqual(r['status'], 'DEFER')
        self.assertTrue(any(x['reason'] == 'MISSING_EXACT_PROJECTED_OCCURRENCE' for x in r['Residuals']))
