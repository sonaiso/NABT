"""Native FDE I/O boundary, source-binding and evidence lifecycle regressions."""
from copy import deepcopy
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from tools.cognitive_fde import owner
from tools.evidence_lifecycle_v1 import ResourceLimit
from tools.grammar_catalog import gateway,gateway_routes
ROOT=Path(__file__).resolve().parents[1]

def payload(events=None):
    return {'schema':owner.SCHEMA,'profile':'linguistic.asad.literal.v1',
            'initial':['surface','convention','designation'],'events':[] if events is None else events}
def lifecycle():
    return payload([{'action':'submit','witness':'usage_original'},
        {'action':'approve','witness':'usage_original','expected_revision':1},
        {'action':'withdraw','witness':'usage_original'},{'action':'restore','witness':'usage_original'},
        {'action':'approve','witness':'usage_original','expected_revision':3}])
def envelope(p):
    return {'schema':gateway.REQUEST_SCHEMA,'route':'ntp','payload':{'operation':'cognitive.fde','input':p}}

class FDEInputBoundary(unittest.TestCase):
    def test_registered_fixed_ntp_operation(self):
        self.assertIn('cognitive.fde',gateway_routes.ROUTES)
        self.assertEqual(gateway.validate_request(envelope(payload())),envelope(payload()))
    def test_unknown_profile_schema_and_fields_rejected(self):
        for bad in (dict(payload(),profile='caller'),dict(payload(),schema='v0'),dict(payload(),approved=True),
                    dict(payload(),rules=[]),dict(payload(),checker='/tmp/check'),dict(payload(),source='invented')):
            with self.subTest(bad=bad),self.assertRaises(ValueError): owner.validate(bad)
    def test_caller_reviewers_or_claims_cannot_grant_admission(self):
        for extra in ({'reviewer':'trusted'},{'source':'book'},{'approved':True},{'claim':'true'},{'proof_status':'PASSED'}):
            event={'action':'approve','witness':'usage_original','expected_revision':1,**extra}
            with self.subTest(extra=extra),self.assertRaises(ValueError): owner.validate(payload([event]))
    def test_revision_is_typed_and_restore_cannot_approve(self):
        for value in (True,False,0,-1,'1',1.0):
            with self.subTest(value=value),self.assertRaises(ValueError):
                owner.validate(payload([{'action':'approve','witness':'usage_original','expected_revision':value}]))
        with self.assertRaises(ValueError):
            owner.validate(payload([{'action':'restore','witness':'usage_original','expected_revision':3}]))
    def test_duplicate_initial_and_resource_budget_distinct(self):
        with self.assertRaises(ValueError): owner.validate(dict(payload(),initial=['surface','surface']))
        with self.assertRaises(ResourceLimit):
            owner.validate(payload([{'action':'submit','witness':'surface'}]*(owner.MAX_EVENTS+1)))
    def test_nested_ntp_and_route_injection_rejected(self):
        with self.assertRaises(ValueError): gateway.validate_request({'schema':gateway.REQUEST_SCHEMA,'route':'ntp','payload':{'operation':'ntp','input':payload()}})
        with self.assertRaises(ValueError): gateway.validate_request(envelope(dict(payload(),module='os.system')))

class FDENativeOwner(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.receipt=owner.run(lifecycle())
    def test_four_stage_lifecycle_requires_fresh_review(self):
        r=self.receipt
        self.assertEqual([s['target']['value']['name'] for s in r['timeline']],['N','N','T','N','N','T'])
        self.assertTrue(r['event_replay_equal']);self.assertEqual(r['review_deferrals'],[])
        self.assertFalse(r['world_truth_established'])
    def test_all_nodes_relations_and_old_receipts_preserved(self):
        r=self.receipt
        self.assertTrue(r['graph']['nodes']);self.assertTrue(r['graph']['relations'])
        self.assertTrue(all(s['nodes'] and s['relations'] for s in r['timeline']))
        self.assertTrue(all(not x for x in r['timeline'][-1]['previous_receipts_valid']))
        self.assertIn(3,{ref['revision'] for support in r['target']['positive_supports'] for ref in support if ref['id']=='usage_original'})
    def test_absent_witness_is_requested_not_guessed(self):
        r=owner.run(payload());self.assertEqual(r['status'],'UNVERIFIED')
        self.assertGreater(r['completion']['minimum_cardinality'],0);self.assertTrue(r['algebraic_residual'])
    def test_unknown_witness_and_stale_revision_rejected(self):
        for p in (payload([{'action':'submit','witness':'caller_fact'}]),
                  payload([{'action':'submit','witness':'usage_original'},{'action':'approve','witness':'usage_original','expected_revision':3}])):
            with self.assertRaises(ValueError): owner.run(p)
    def test_stale_approval_is_rejected_even_when_source_verifier_unavailable(self):
        p=payload([{'action':'submit','witness':'usage_original'},
                   {'action':'approve','witness':'usage_original','expected_revision':3}])
        with patch('tools.cognitive_fde.linguistic_profile.check_witness',return_value=False):
            with self.assertRaises(ValueError): owner.run(p)
    def test_unavailable_verifier_never_approves_a_witness(self):
        with patch('tools.cognitive_fde.linguistic_profile.check_witness',return_value=False):
            r=owner.run(lifecycle())
        self.assertEqual(r['status'],'UNVERIFIED')
        self.assertTrue(r['review_deferrals'])
        self.assertFalse(any(event['action']=='approve' and event['id']=='usage_original' for event in r['ledger_events']))
    def test_no_world_or_intention_inference(self):
        r=self.receipt
        for key in ('world_truth','speaker_intent'):
            if key in r['timeline'][-1]['nodes']: self.assertEqual(r['timeline'][-1]['nodes'][key]['value']['name'],'N')
        self.assertFalse(r['limits']['whole_runtime_refinement_proved'])

@unittest.skipUnless(os.environ.get('NABT_FDE_GATEWAY_LIVE')=='1','set NABT_FDE_GATEWAY_LIVE=1 for actual gateway replay')
class FDEGatewayReplay(unittest.TestCase):
    @classmethod
    def retain(cls,name,value):
        if os.environ.get('NABT_FDE_EVIDENCE'):
            out=Path(os.environ['NABT_FDE_EVIDENCE']);out.mkdir(parents=True,exist_ok=True)
            (out/('native_fde_'+name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    @classmethod
    def setUpClass(cls):
        cls.request=envelope(lifecycle());cls.receipt=gateway.run(cls.request)
        cls.verification=gateway.accept_output(cls.receipt,expected_request=cls.request)
        for name,value in (('request',cls.request),('receipt',cls.receipt),('verification',cls.verification)):
            cls.retain(name,value)
    def test_real_ntp_owner_and_independent_replay(self):
        self.assertEqual(self.receipt['schema'],'nabt.io.result.v1');self.assertEqual(self.receipt['status'],'EXECUTED')
        ntp=self.receipt['execution']['owner_result'];self.assertEqual(ntp['operation'],'cognitive.fde')
        self.assertEqual(ntp['owner_result']['schema'],owner.RESULT);self.assertEqual(ntp['owner_result']['status'],'VERIFIED')
        self.assertTrue(self.verification['valid']);self.assertEqual(self.verification['status'],'VERIFIED_IO_REPLAY')
    def test_wrong_independent_request_rejected(self):
        wrong=envelope(payload());result=gateway.accept_output(self.receipt,expected_request=wrong)
        self.retain('wrong_request',wrong);self.retain('wrong_request_rejection',result)
        self.assertFalse(result['valid']);self.assertEqual(result['message'],'INDEPENDENT_IO_REQUEST_MISMATCH')
    def test_raw_owner_and_forged_result_rejected(self):
        raw=self.receipt['execution']['owner_result']['owner_result']
        raw_result=gateway.accept_output(raw,expected_request=self.request)
        self.retain('raw_owner',raw);self.retain('raw_owner_rejection',raw_result)
        self.assertFalse(raw_result['valid']);self.assertEqual(raw_result['message'],'RAW_OR_UNKNOWN_OUTPUT_NOT_ADMITTED')
        bad=deepcopy(self.receipt);bad['execution']['owner_result']['owner_result']['target']['value']['name']='B'
        bad_result=gateway.accept_output(bad,expected_request=self.request)
        self.retain('tampered_receipt',bad);self.retain('tampered_receipt_rejection',bad_result)
        self.assertFalse(bad_result['valid']);self.assertEqual(bad_result['message'],'IO_OUTPUT_REPLAY_MISMATCH')

if __name__=='__main__': unittest.main()
