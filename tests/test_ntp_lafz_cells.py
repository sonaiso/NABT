"""NTP-only raw-cell owner boundary and real gateway replay (separate class).

Run LafzCellsBoundary while the release suite is active. LafzCellsGatewayReplay
uses the actual independent gateway, without mocked acceptance, after clearance.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest

from nabt import lafz_raw_cells as raw_owner
from tools.grammar_catalog import gateway, gateway_routes as routes, ntp, lafz_cells
from tools.evidence_lifecycle_v1 import ResourceLimit

ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/'examples/io_gateway/lafz_cells.json'
OP='lafz.cells'

def inputs(text='كَتَبَ'):
    raw=text.encode('utf-8')
    return {'schema':lafz_cells.SCHEMA,'raw_hex':raw.hex(),'source_id':'authored:test',
        'source_version':'1','occurrences':[{'id':'word','byte_start':0,'byte_end':len(raw)}] if raw else []}


class LafzCellsBoundary(unittest.TestCase):
    def test_ntp_only_no_legacy_route(self):
        p=inputs();request=ntp.request(OP,p)
        self.assertEqual(request['route'],'ntp');self.assertNotIn(OP,routes.ROUTES)
        self.assertEqual(gateway.validate_request(request),request)
        with self.assertRaises(ValueError):routes.execute(OP,p)
        with self.assertRaises(ValueError):gateway.validate_request(dict(request,route=OP,payload=p))
    def test_example_is_a_real_closed_request(self):
        request=gateway.request_from_bytes(EXAMPLE.read_bytes())
        self.assertEqual(request,ntp.request(OP,request['payload']['input']))
        result=routes.execute('ntp',request['payload'])
        self.assertEqual(result['owner_result']['status'],'PROJECTED_LOCAL')
        self.assertFalse(result['owner_result']['source_fully_selected'])
        self.assertEqual(raw_owner.restore(result['owner_result']),bytes.fromhex(request['payload']['input']['raw_hex']))
    def test_owner_receipt_is_preserved_inside_ntp(self):
        p=inputs('أَ');result=routes.execute('ntp',ntp.request(OP,p)['payload'])
        self.assertEqual(result['owner_result'],lafz_cells.evaluate(p))
        self.assertEqual(result['owner_operation'],OP)
        self.assertEqual(result['authority'],'ENCODING_ONLY')
        self.assertEqual(result['recursive_observations'],[])
        self.assertEqual(result['observation_coverage'],'NOT_REQUESTED_ENCODING_ONLY')
        self.assertFalse(result['neural_selection_permitted']);self.assertFalse(result['world_truth_established'])
        self.assertEqual(result['owner_result']['formal_status'],'UNVERIFIED')
    def test_proof_license_execution_and_neural_inputs_rejected(self):
        for extra in ({'proof':{}},{'licensed':True},{'formal_status':'VERIFIED'},
                      {'owner_path':'/tmp/code.py'},{'chosen':'meaning'},{'model':{}},
                      {'text':'كَتَبَ'},{'witnesses':[]},{'authority':'WORLD_TRUTH'},
                      {'operation':'forward'},{'receipt':{}}):
            with self.subTest(extra=extra),self.assertRaises(ValueError):ntp.request(OP,{**inputs(),**extra})
    def test_required_fields_and_schema_are_closed(self):
        for key in inputs():
            p=inputs();p.pop(key)
            with self.subTest(key=key),self.assertRaises(ValueError):ntp.request(OP,p)
        for schema in ('lafz.raw-cells.receipt.v2','nabt.io.request.v1',True,None):
            with self.subTest(schema=schema),self.assertRaises(ValueError):ntp.request(OP,{**inputs(),'schema':schema})
    def test_only_installed_profile_accepted(self):
        p=inputs();result=lafz_cells.evaluate(p)
        self.assertEqual(result,lafz_cells.evaluate({**p,'profile_id':raw_owner.PROFILE_ID}))
        for profile in ('custom',True,{'id':raw_owner.PROFILE_ID}):
            with self.assertRaises(ValueError):ntp.request(OP,{**p,'profile_id':profile})
    def test_noncanonical_hex_rejected(self):
        canonical=inputs()['raw_hex']
        for value in (canonical.upper(),'0x'+canonical,canonical+' ',canonical[:-1],'zz',True,[],None):
            with self.subTest(value=value),self.assertRaises(ValueError):ntp.request(OP,{**inputs(),'raw_hex':value})
    def test_invalid_utf8_is_rejection_not_unknown_reading(self):
        for value in ('ff','c0af','eda080','f4908080','e282'):
            with self.subTest(value=value),self.assertRaises(ValueError) as error:
                ntp.request(OP,{**inputs(),'raw_hex':value,'occurrences':[]})
            self.assertNotIsInstance(error.exception,ResourceLimit)
    def test_raw_source_budget_is_resource_limit(self):
        p={**inputs(),'raw_hex':'00'*(raw_owner.MAX_BYTES+1),'occurrences':[]}
        with self.assertRaisesRegex(ResourceLimit,'SOURCE_RESOURCE_LIMIT'):ntp.request(OP,p)
    def test_expansion_budget_is_resource_limit(self):
        with self.assertRaisesRegex(ResourceLimit,'CELL_RESOURCE_LIMIT'):ntp.request(OP,inputs('شَّ'*2049))
    def test_occurrence_count_budget_is_resource_limit(self):
        p=inputs();p['occurrences']=[{'id':str(i),'byte_start':0,'byte_end':4} for i in range(raw_owner.MAX_OCCURRENCES+1)]
        with self.assertRaisesRegex(ResourceLimit,'OCCURRENCE_RESOURCE_LIMIT'):ntp.request(OP,p)
    def test_occurrence_types_and_boundaries_are_validated(self):
        for occurrence in ({'id':'a','byte_start':True,'byte_end':4},
                           {'id':'a','byte_start':1,'byte_end':4},
                           {'id':'a','byte_start':0,'byte_end':2},
                           {'id':'a','byte_start':0,'byte_end':4,'proof':True}):
            with self.subTest(occurrence=occurrence),self.assertRaises(ValueError):
                ntp.request(OP,{**inputs('بَ'),'occurrences':[occurrence]})
        with self.assertRaises(ValueError):ntp.request(OP,{**inputs(),'occurrences':tuple(inputs()['occurrences'])})
    def test_unsupported_and_missing_marks_stay_defer(self):
        for text in ('كتب','ةَ','ىَ','آ','ٱ','بٌ','🙂'):
            result=routes.execute('ntp',ntp.request(OP,inputs(text))['payload'])
            owner=result['owner_result'];self.assertEqual(owner['status'],'DEFER')
            self.assertIsNone(owner['occurrences'][0]['cells']);self.assertIsNone(owner['occurrences'][0]['nabt_transport'])
            self.assertTrue(owner['Residuals']);self.assertFalse(owner['morphological_license'])
            self.assertEqual(raw_owner.restore(owner),text.encode())
    def test_empty_raw_does_not_create_a_reading(self):
        result=routes.execute('ntp',ntp.request(OP,inputs(''))['payload'])['owner_result']
        self.assertEqual(result['status'],'DEFER');self.assertEqual(result['occurrences'],[])
    def test_source_identity_and_bytes_remain_bound(self):
        p=inputs('أَ');owner=lafz_cells.evaluate(p)
        kw={k:p[k] for k in ('source_id','source_version','occurrences')}
        self.assertTrue(raw_owner.verify_receipt(owner,bytes.fromhex(p['raw_hex']),**kw))
        changed=deepcopy(owner);changed['source']['raw_hex']='ءَ'.encode().hex()
        self.assertFalse(raw_owner.verify_receipt(changed,bytes.fromhex(p['raw_hex']),**kw))
        changed=deepcopy(owner);changed['external_truth_established']=0
        self.assertFalse(raw_owner.verify_receipt(changed,bytes.fromhex(p['raw_hex']),**kw))
    def test_operation_does_not_mutate_client_input(self):
        p=inputs('شَّ');old=deepcopy(p);result=lafz_cells.evaluate(p)
        self.assertEqual(p,old)
        result['request']['occurrences'][0]['id']='edited-output'
        self.assertEqual(p,old)


class LafzCellsGatewayReplay(unittest.TestCase):
    def test_catalog_links_existing_family_and_actual_test_nodes(self):
        catalog=gateway.catalog()
        operations={row['id']:row['proof_families'] for row in catalog['ntp_only_operations']}
        self.assertEqual(operations[OP],['identity'])
        self.assertNotIn(OP,{row['id'] for row in catalog['routes']})
        paths={row['path'] for row in catalog['proof_test_links']['tests']}
        self.assertIn('tests/test_lafz_raw_cells.py',paths);self.assertIn('tests/test_ntp_lafz_cells.py',paths)
        self.assertFalse(catalog['proof_test_links']['test_execution_performed'])
    def test_snapshot_binds_installed_adapter_and_owner(self):
        files=gateway.snapshot()['files']
        for name in ('src/nabt/lafz_raw_cells.py','tools/grammar_catalog/lafz_cells.py','tests/test_ntp_lafz_cells.py'):
            self.assertEqual(files[name],sha256((ROOT/name).read_bytes()).hexdigest())
    def test_actual_gateway_replay_rejects_tampering_and_foreign_request(self):
        request=gateway.request_from_bytes(EXAMPLE.read_bytes())
        receipt=gateway.run(request)
        self.assertEqual(receipt['status'],'EXECUTED',receipt['execution'])
        verdict=gateway.accept_output(receipt,expected_request=request)
        self.assertTrue(verdict['valid'],verdict)
        self.assertFalse(verdict['semantic_rank_promoted'])
        owner=receipt['execution']['owner_result']['owner_result']
        self.assertEqual(owner['authority'],'ENCODING_ONLY')
        self.assertFalse(gateway.accept_output(owner,expected_request=request)['valid'])
        changed=deepcopy(request);changed['payload']['input']['source_version']='2'
        self.assertFalse(gateway.accept_output(receipt,expected_request=changed)['valid'])
        forged=deepcopy(receipt);forged['execution']['owner_result']['owner_result']['occurrences'][0]['cells'][raw_owner.NABT_ID][0]=0
        self.assertFalse(gateway.accept_output(forged,expected_request=request)['valid'])

if __name__=='__main__':unittest.main()
