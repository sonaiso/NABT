"""Goal contracts tested against attachment sets and adversarial lifecycle cases."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json,random,unittest
from unittest.mock import patch
from nabt.errors import NabtError
from nabt.cognitive_fde import goals_profile as gp, goals_contract as gc
from nabt.cognitive_fde.core import EvidenceRef, Rejected
from tools.cognitive_fde.owner import run,validate,SCHEMA


def activate(p,ids):
    for key in ids:
        w=p['witnesses'][key];ledger=p['engine'].ledger
        ref=ledger.submit(key,kind='FACT',scope=w['node'].scope,source=w['source'],source_revision=1,node=w['node'])
        ledger.approve(key,w['reviewer'],ref.revision)

def request(profile,initial=(),events=(),target=None):
    r={'schema':SCHEMA,'profile':profile,'initial':list(initial),'events':list(events)}
    if target:r['target']=target
    return r


class GoalContracts(unittest.TestCase):
    def test_balanced_dnf_preserves_every_ordered_support(self):
        from nabt.cognitive_fde.fde import Ref,And,Or
        def split(expr,operator):
            return split(expr.left,operator)+split(expr.right,operator) if isinstance(expr,operator) else [expr]
        for profile_id in gc.PROFILE_IDS:
            p=gp.build_profile(profile_id)
            for goal,family in p['metadata']['support_token_families'].items():
                expression=p['engine'].rules[goal+':conceive'].condition
                actual=[[leaf.node for leaf in split(term,And)] for term in split(expression,Or)]
                expected=[[p['witnesses'][token]['node'] for token in members] for members in family]
                self.assertEqual(actual,expected)
                self.assertTrue(all(isinstance(leaf,Ref) for term in split(expression,Or) for leaf in split(term,And)))
    def test_fde_reassociation_all_64_triples_matches_independent_bits(self):
        from itertools import product
        from nabt.cognitive_fde.fde import N,T,F,B
        for a,b,c in product((N,T,F,B),repeat=3):
            expected_and=(all(x.t for x in (a,b,c)),any(x.f for x in (a,b,c)))
            expected_or=(any(x.t for x in (a,b,c)),all(x.f for x in (a,b,c)))
            for actual in ((a&b)&c,a&(b&c)):
                self.assertEqual((actual.t,actual.f),expected_and)
            for actual in ((a|b)|c,a|(b|c)):
                self.assertEqual((actual.t,actual.f),expected_or)
    def test_full_layer_owner_and_ntp_wrapper_fit_existing_json_limits(self):
        from tools.grammar_catalog.ntp import execute
        from tools.grammar_catalog.operation_rag import MAX_RESULT
        from tools.evidence_lifecycle_v1 import _encoded
        payload=request(gc.LAYERS,gc.source_catalog()['data']['start'],target='verified')
        wrapped=execute('ntp',{'operation':'cognitive.fde','input':payload})
        owner=wrapped['owner_result']
        self.assertEqual(owner['target']['value']['name'],'T')
        self.assertTrue(owner['goal_management']['requested_goals_done'])
        self.assertLess(len(_encoded(owner,MAX_RESULT,floats=True)),MAX_RESULT)
        self.assertLess(len(_encoded(wrapped,MAX_RESULT,floats=True)),MAX_RESULT)
        self.assertLess(len(_encoded({'execution':{'owner_result':wrapped}},MAX_RESULT,floats=True)),MAX_RESULT)
    def test_source_is_exact_embedded_byte_slice(self):
        d=gc.source_catalog();m=d['manifest'];raw=(gc.SOURCE_ROOT/'SLGE_Matrices_AR.html').read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),'87027c85fe7672591174253647df6f8b27c6c13c41a548e7a8845fd9799c2cea')
        self.assertEqual(raw[m['store_start_byte']:m['store_end_byte']],(gc.SOURCE_ROOT/'store.json').read_bytes())
    def test_count_qualification(self):
        sheets=gc.source_catalog()['data']['sheets'];refs=[row[-1] for rows in sheets.values() for row in rows[1:]]
        self.assertEqual((len(refs),len(set(refs))),(1226,50))
    def test_all_21_goals_from_attachment(self):
        totals=[]
        for profile in gc.PROFILE_IDS:
            p=gp.build_profile(profile);activate(p,p['metadata']['original_support_tokens'])
            board=gc.cumulative_goals(p);totals.append(len(board['goals']))
            self.assertTrue(board['requested_goals_done'])
            self.assertEqual(set(row['fde'] for row in board['goals'].values()),{'T'})
        self.assertEqual(totals,[10,11])
    def test_reservation_four_states(self):
        data=gc.source_catalog()['data'];initial=set(data['defs']['PL']['support'][0])-{'-.حجز'}
        for extra,expected in [(set(),'N'),({'+.حجز'},'F'),({'-.حجز'},'T'),({'+.حجز','-.حجز'},'B')]:
            p=gp.build_profile(gc.DEFINITIONS);activate(p,initial|extra)
            self.assertEqual(p['engine'].evaluate(p['nodes']['PL']).value.name,expected)
            self.assertEqual(gc.goal_done(p,'PL'),expected=='T')
    def test_same_object_missing_is_one_specific_gap(self):
        p=gp.build_profile(gc.DEFINITIONS);live=gc.source_catalog()['data']['defs']['PL']['support'][0]
        activate(p,[x for x in live if x!='same.object'])
        gap=gp.algebraic_residual(p,'PL')
        self.assertEqual(gap['minimum_cardinality'],1)
        self.assertEqual(gap['residual_dnf']['or'][0]['and'][0]['installed_witness_ids'],['same.object'])
    def test_joint_goal_repair_counts_shared_witness_once(self):
        p=gp.build_profile(gc.DEFINITIONS)
        live=gc.source_catalog()['data']['defs']['PL']['support'][0]
        activate(p,[x for x in live if x!='+.عروة'])
        board=gc.cumulative_goals(p,['P','L'])
        self.assertEqual(board['goals']['P']['minimum_cardinality'],1)
        self.assertEqual(board['goals']['L']['minimum_cardinality'],1)
        self.assertEqual(board['joint_completion']['minimum_cardinality'],1)
    def test_withdrawal_invalidates_exact_receipt(self):
        p=gp.build_profile(gc.DEFINITIONS);activate(p,gc.source_catalog()['data']['defs']['PL']['support'][0])
        engine=p['engine'];old=engine.evaluate(p['nodes']['PL'])
        engine.ledger.withdraw('-.حجز');self.assertFalse(engine.verify_receipt(old));self.assertFalse(gc.goal_done(p,'PL',old))
        engine.ledger.restore('-.حجز');self.assertEqual(engine.evaluate(p['nodes']['PL']).value.name,'N')
        engine.ledger.approve('-.حجز',gp.FACT_REVIEWER,3)
        self.assertTrue(gc.goal_done(p,'PL'));self.assertFalse(engine.verify_receipt(old))
    def test_independent_direct_route_survives_missing_text(self):
        p=gp.build_profile(gc.LAYERS);activate(p,['clock','direct','frame'])
        board=gc.cumulative_goals(p,['verified'])
        self.assertTrue(board['requested_goals_done']);self.assertEqual(board['frontier'],[])
        self.assertEqual(board['goals']['said1']['fde'],'N')
    def test_source_and_world_sensor_separated(self):
        p=gp.build_profile(gc.LAYERS);data=gc.source_catalog()['data']
        activate(p,[x for x in data['start'] if x!='sensor'])
        e=p['engine'];self.assertEqual(e.evaluate(p['nodes']['implied']).value.name,'T')
        self.assertEqual(e.evaluate(p['nodes']['verified']).value.name,'N')
        self.assertEqual(e.evaluate(p['nodes']['said1']).value.name,'T')
    def test_direct_route_has_separate_missing_set(self):
        p=gp.build_profile(gc.LAYERS);activate(p,['clock','frame'])
        r=gp.algebraic_residual(p,'verified')
        self.assertEqual(r['minimum_cardinality'],1)
        plans=r['residual_dnf']['or']
        self.assertTrue(any([n['installed_witness_ids'] for n in x['and']]==[['direct']] for x in plans))
        self.assertGreater(len(plans),1)
    def test_negative_eligibility_is_not_world_negation(self):
        p=gp.build_profile(gc.DEFINITIONS)
        self.assertIn('no contraposition',p['metadata']['goal_semantics'])
        self.assertFalse(p['metadata']['world_truth_established'])
    def test_tampered_witness_binding_not_approved(self):
        p=gp.build_profile(gc.DEFINITIONS);p['witnesses']['same.object']['source_binding']['frame']='foreign'
        self.assertFalse(gp.check_witness(p,'same.object'))
    def test_source_tamper_rejected(self):
        original=gc._read
        with patch.object(gc,'_read',side_effect=lambda n:original(n)+b' ' if n=='store.json' else original(n)):
            with self.assertRaises(NabtError):gc.source_catalog()
    def test_typed_operation_exact_frame_version(self):
        p=gp.build_profile(gc.DEFINITIONS);c=gc.contract(gc.DEFINITIONS)
        r={'schema':gc.OP_SCHEMA,'profile':gc.DEFINITIONS,'source_id':c['source_id'],'source_version':c['source_version'],'frame':c['frame'],'operation':'snapshot','targets':['PL']}
        self.assertEqual(gc.operate(p,r)['selected_goals'],['PL'])
        for key in ['source_id','source_version','frame']:
            bad={**r,key:'wrong'}
            with self.assertRaises(NabtError):gc.operate(p,bad)
        with self.assertRaises(NabtError):gc.operate(p,{**r,'authority':'proof'})
    def test_unknown_and_duplicate_goals_rejected(self):
        for targets in [['unknown'],['PL','PL'],[],[True]]:
            with self.assertRaises(NabtError):gc.validate_selection(gc.DEFINITIONS,targets)
    def test_goal_selection_resource_bound(self):
        with self.assertRaises(NabtError) as ctx:gc.validate_selection(gc.DEFINITIONS,[str(x) for x in range(22)])
        self.assertEqual(ctx.exception.code,'RESOURCE_LIMIT')
        self.assertEqual(ctx.exception.status,'DEFER')
    def test_external_caller_cannot_supply_rules(self):
        for extra in ['rules','reviewer','proof_status','module','source_path']:
            with self.assertRaises(ValueError):validate({**request(gc.DEFINITIONS),extra:'forged'})
    def test_event_budget_distinct_failure(self):
        from tools.evidence_lifecycle_v1 import ResourceLimit
        with self.assertRaises(ResourceLimit):validate(request(gc.DEFINITIONS,events=[{'action':'withdraw','witness':'same.object'}]*33))
    def test_boolean_revision_rejected(self):
        with self.assertRaises(ValueError):validate(request(gc.DEFINITIONS,events=[{'action':'approve','witness':'same.object','expected_revision':True}]))
    def test_initial_unknown_witness_rejected(self):
        with self.assertRaises(ValueError):run(request(gc.DEFINITIONS,initial=['fake']))
    def test_input_node_is_not_an_external_goal(self):
        with self.assertRaises(ValueError):run(request(gc.DEFINITIONS,target='input:حجز'))
    def test_every_source_byte_is_bound_by_ntp_snapshot(self):
        from tools.grammar_catalog.gateway import snapshot
        snap=snapshot();root=gc.ROOT
        for path in gc.SOURCE_ROOT.iterdir():
            if path.is_file():self.assertEqual(snap['files'][path.relative_to(root).as_posix()],sha256(path.read_bytes()).hexdigest())
    def test_owner_tracks_gains_losses_and_matrix_counts(self):
        initial=gc.source_catalog()['data']['defs']['PL']['support'][0]
        events=[{'action':'withdraw','witness':'-.حجز'},{'action':'restore','witness':'-.حجز'},
                {'action':'approve','witness':'-.حجز','expected_revision':3}]
        out=run(request(gc.DEFINITIONS,initial,events,'PL'));rows=out['timeline']
        self.assertEqual([r['target']['value']['name'] for r in rows],['T','N','N','T'])
        self.assertEqual(rows[1]['knowledge_delta']['completed_goals']['lost'],['L','PL'])
        self.assertEqual(rows[2]['matrix_projection']['changed_witnesses'],[])
        self.assertFalse(any(rows[-1]['previous_receipts_valid']))
        self.assertTrue(out['goal_management']['requested_goals_done'])
    def test_extra_support_does_not_count_as_new_goal(self):
        initial=gc.source_catalog()['data']['start']
        events=[{'action':'submit','witness':'direct'},{'action':'approve','witness':'direct','expected_revision':1}]
        out=run(request(gc.LAYERS,initial,events,'verified'))
        delta=out['knowledge_delta'];self.assertEqual(delta['positive_goals']['gained'],[])
        self.assertGreater(delta['new_support_paths']['verified'],0)
        self.assertEqual(len(out['goal_management']['support_paths']['verified']),2)
