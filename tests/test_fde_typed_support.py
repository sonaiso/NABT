"""Actual owner/native signed-support integration; no mock source approvals.

These fixed source profiles test a conditional diagnostic, not unrestricted
Arabic interpretation, independent ledger freshness, or external premise truth.
"""
from copy import deepcopy
import ast
import json
import os
from pathlib import Path
import unittest

from tools.cognitive_fde import owner, typed_support
from tools.cognitive_fde.linguistic_profile import build_profile, check_witness
from tools.grammar_catalog import gateway, semantic_projection

ROOT = Path(__file__).resolve().parents[1]
FIGURATIVE = 'linguistic.asad.figurative.v1'
CONFLICT = 'linguistic.asad.conflict.v1'
FACTS = ['surface', 'convention', 'relation', 'designation', 'usage_other', 'exclusion_original']

def request(events=None, *, profile=FIGURATIVE, initial=None):
    return {'schema': owner.SCHEMA, 'profile': profile,
            'initial': list(FACTS if initial is None else initial),
            'events': [] if events is None else deepcopy(events)}

def withdrawal(identity='exclusion_original'):
    return {'action':'withdraw', 'witness':identity}

def restoration(identity='exclusion_original'):
    return {'action':'restore', 'witness':identity}

def approval(identity='exclusion_original', revision=3):
    return {'action':'approve', 'witness':identity, 'expected_revision':revision}

def gate(diagnostic, sense='asad_brave'):
    return next(row for row in diagnostic['candidate_gates']
                if row['candidate']['intended_sense'] == sense)

def direct_context():
    """One real internal profile for corruption/read-only tests only."""
    p = build_profile(FIGURATIVE)
    identity = typed_support.wire(typed_support.profile_identity(p))
    for key in FACTS:
        w = p['witnesses'][key]
        ref = p['engine'].ledger.submit(key, kind='FACT', scope=w['node'].scope,
            source=w['source'], source_revision=w['source_revision'], node=w['node'])
        if not check_witness(p,key):
            raise AssertionError('Actual fixed source checker rejected ' + key)
        p['engine'].ledger.approve(key,w['reviewer'],ref.revision)
    q = owner.validate(request())
    result = {'request':q,'event_replay_equal':True,
              'ledger_events':deepcopy(p['engine'].ledger.events),
              'graph':p['engine'].graph_snapshot(tuple(p['nodes'].values()))}
    return p, q, identity, result

class TypedOwnerBoundary(unittest.TestCase):
    def test_new_authority_fields_cannot_enter_ntp_request(self):
        for field in ('typed_support','certificate','source_identity','profile_object','known','checked'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                owner.validate({**request(),field:{}})

    def test_projection_has_no_parallel_owner_or_fact_lifecycle(self):
        tree = ast.parse((ROOT/'tools/cognitive_fde/typed_support.py').read_text())
        calls = [n.func.attr if isinstance(n.func,ast.Attribute) else
                 n.func.id if isinstance(n.func,ast.Name) else ''
                 for n in ast.walk(tree) if isinstance(n,ast.Call)]
        self.assertFalse(set(calls) & {'build_profile','Ledger','submit','approve','restore','withdraw','patch'})
        self.assertEqual(calls.count('check_for_owner'),1)

class TypedOwnerNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Fail when a required installed checker is absent; do not silently skip.
        cls.initial = owner.run(request())
        cls.withdrawn = owner.run(request([withdrawal()]))
        cls.pending = owner.run(request([withdrawal(),restoration()]))
        cls.restored = owner.run(request([withdrawal(),restoration(),approval()]))
        cls.empty = owner.run(request(initial=[]))
        cls.conflict = owner.run(request(profile=CONFLICT,
            initial=['surface','convention','relation','designation','usage_original','exclusion_original']))

    def test_withdraw_restore_requires_fresh_approval(self):
        rows = [r['typed_support'] for r in (self.initial,self.withdrawn,self.pending,self.restored)]
        self.assertEqual([gate(r)['proposed_local_ready'] for r in rows],[True,False,False,True])
        self.assertEqual([r['status'] for r in (self.initial,self.withdrawn,self.pending,self.restored)],
                         ['VERIFIED','UNVERIFIED','UNVERIFIED','VERIFIED'])
        refs = [ref for b in rows[-1]['bindings'] if b['witness_id']=='exclusion_original'
                for family in b['all_positive_support_families'] for ref in family]
        self.assertTrue(refs)
        self.assertEqual({r['revision'] for r in refs},{3})

    def test_shared_exclusion_keeps_one_real_evidence_ref(self):
        rows=[b for b in self.initial['typed_support']['bindings'] if b['witness_id']=='exclusion_original']
        self.assertEqual({b['signed_atom']['value']['kind'] for b in rows},{'used','excludes'})
        self.assertEqual({b['signed_atom']['positive'] for b in rows},{False,True})
        self.assertEqual(rows[0]['all_positive_support_families'],rows[1]['all_positive_support_families'])
        self.assertEqual({r['id'] for f in rows[0]['all_positive_support_families'] for r in f},
                         {'exclusion_original'})
        self.assertFalse(self.initial['typed_support']['gap_scopes']['atom_count_equals_witness_count'])

    def test_original_alternatives_and_unknown_premises_are_retained(self):
        for result in (self.initial,self.empty,self.conflict,self.withdrawn):
            d=result['typed_support']
            self.assertEqual([x['candidate'] for x in d['candidate_gates']], d['original_native_request']['proposed'])
            self.assertEqual(d['request']['proposed'],d['original_native_request']['proposed'])
            known={typed_support.wire(x) for x in d['request']['known']}
            unknown={typed_support.wire(x['atom']) for x in d['unknown_original_premises']}
            original={typed_support.wire(x) for x in d['original_native_request']['known']}
            self.assertEqual(known | unknown,original)
            self.assertFalse(known & unknown)
        self.assertFalse(self.empty['typed_support']['request']['known'])
        self.assertTrue(self.empty['typed_support']['unknown_original_premises'])

    def test_conflict_preserves_both_signs_and_blocks_certainty(self):
        d=self.conflict['typed_support']
        self.assertEqual(self.conflict['target']['value']['name'],'B')
        self.assertTrue(any(b['all_positive_support_families'] and b['all_negative_support_families']
                            for b in d['bindings']))
        self.assertFalse(any(g['proposed_local_ready'] for g in d['candidate_gates']))
        self.assertTrue(any(g['fde']=='B' for t in d['projection']['candidate_traces'] for g in t['guards']))

    def test_native_certificate_and_unlicensed_boundaries(self):
        from tools.evidence_lifecycle_v1 import _encoded
        from tools.grammar_catalog.operation_rag import MAX_RESULT
        for result in (self.initial,self.withdrawn,self.pending,self.restored,self.empty,self.conflict):
            _encoded(result,MAX_RESULT,floats=True)
            d=result['typed_support']
            self.assertTrue(d['signed_support']['checked']['accepted'])
            for key in ('semantic_license','bridge_law_admitted','current_state_admission','world_truth','ntp_admission'):
                self.assertIs(d[key],False)
            for g in d['candidate_gates']: self.assertIs(g['semantic_license'],False)
            self.assertEqual(d['projection'],semantic_projection.project_request(d['request']))

    def test_surface_or_convention_withdrawal_blocks_local_readiness(self):
        for identity in ('surface','convention'):
            result=owner.run(request([withdrawal(identity)]))
            d=result['typed_support']
            # A filled atom gap is insufficient when the owner's witness gate is open.
            self.assertTrue(gate(d)['signed_guard_ready_diagnostic'])
            self.assertFalse(gate(d)['proposed_local_ready'])
            self.assertGreater(gate(d)['owner_witness_completion']['minimum_cardinality'],0)

    def test_projection_preserves_ledger_and_each_signed_binding(self):
        p,q,identity,result=direct_context()
        before=deepcopy(typed_support._snapshot(p))
        d=typed_support.project(p,q,identity,result)
        self.assertEqual(before,typed_support._snapshot(p))
        self.assertEqual(d['current_scenario_snapshot'],before)
        for b in d['bindings']:
            self.assertEqual(b['original_node'],owner.node_data(p['witnesses'][b['witness_id']]['node']))
            self.assertEqual(b['signed_scope'],b['signed_atom']['scope'])
            for polarity in b['polarity_provenance']:
                for ref in polarity['current_source_refs']:
                    self.assertEqual(ref['source_binding'],p['witnesses'][ref['ref']['id']]['source_binding'])

    def test_changed_source_identity_and_retained_owner_graph_are_rejected(self):
        p,q,identity,result=direct_context()
        with self.assertRaisesRegex(ValueError,'PINNED_OWNER_SOURCE'):
            typed_support.project(p,q,identity+' ',result)
        wrong=deepcopy(result);wrong['graph']['nodes']=[]
        with self.assertRaisesRegex(ValueError,'OWNER_GRAPH_DIFFERS'):
            typed_support.project(p,q,identity,wrong)
        p['witnesses']['usage_other']['source_revision']+=1
        with self.assertRaisesRegex(ValueError,'PINNED_OWNER_SOURCE'):
            typed_support.project(p,q,identity,result)

    def test_native_rejects_certificate_atom_polarity_tampering(self):
        from tools.cognitive_fde.signed_support import verify
        d=self.initial['typed_support'];bad=deepcopy(d['signed_support']['certificate'])
        bad['table'][0]['positive']=not bad['table'][0]['positive']
        checked=verify(d['request'],bad)
        self.assertFalse(checked['accepted'])

@unittest.skipUnless(os.environ.get('NABT_TYPED_SUPPORT_GATEWAY_LIVE')=='1',
                     'set NABT_TYPED_SUPPORT_GATEWAY_LIVE=1 for actual NTP replay')
class TypedOwnerNTP(unittest.TestCase):
    def test_actual_ntp_replay_rejects_tampered_diagnostic(self):
        independent={'schema':gateway.REQUEST_SCHEMA,'route':'ntp',
                     'payload':{'operation':'cognitive.fde','input':request()}}
        output=gateway.run(independent)
        verified=gateway.accept_output(output,expected_request=independent)
        self.assertTrue(verified['valid'],verified)
        d=output['execution']['owner_result']['owner_result']['typed_support']
        self.assertTrue(d['signed_support']['checked']['accepted'])
        self.assertFalse(d['semantic_license'])
        bad=deepcopy(output)
        bad['execution']['owner_result']['owner_result']['typed_support']['semantic_license']=True
        self.assertFalse(gateway.accept_output(bad,expected_request=independent)['valid'])

if __name__=='__main__': unittest.main()
