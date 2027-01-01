from copy import deepcopy
from hashlib import sha256
from itertools import product
import unittest
from unittest.mock import patch
from tools.grammar_catalog.semantic_projection import project_request, known_from_ledger, opposite, owner
from tools.linguistic_truth.sources import build_inventory
from tools.linguistic_truth.runtime import _native_ledger
from nabt.cognitive_fde.core import Ledger, ReviewPolicy, Node, Atom, Stage, EvidenceRef, Rejected


def fixture():
    # Original source bytes are replayed; contextual readings below are explicitly
    # authored test premises, not an inference from bare القرء or speaker intent.
    inv = build_inventory()
    ds, rs = _native_ledger(inv)
    raw = 'القرء'
    f = {'occurrence': {'source': 'authored:semantic-bridge-fixture', 'revision': sha256(raw.encode()).hexdigest(),
         'raw': raw, 'start_byte': 0, 'end_byte': len(raw.encode()), 'referent': 'unspecified',
         'time': 'unspecified', 'context': 'authored-local-reading'}, 'expression': raw, 'convention': 'linguistic'}
    ps = owner.enumerate_candidates(f, ds, rs)
    atoms = {f'established:{d["id"]}': {'value': {'kind': 'established', 'designation': d}, 'positive': True,
             'scope': f['occurrence']['context']} for d in ds}
    for sid in ('qur_tuhr', 'qur_hayd'):
        atoms[f'used:{sid}'] = {'value': {'kind': 'used', 'frame': f, 'sense': sid},
                                'positive': True, 'scope': f['occurrence']['context']}
        atoms[f'not-used:{sid}'] = opposite(atoms[f'used:{sid}'])
    request = {'frame': f, 'designations': ds, 'relations': rs, 'known': [], 'proposed': ps, 'budget': 128}
    return request, atoms

class SemanticProjection(unittest.TestCase):
    def setUp(self):
        self.r, self.a = fixture()
        self.base = [self.a['established:qur_tuhr'], self.a['established:qur_hayd']]
    def result(self, *ids):
        r = deepcopy(self.r); r['known'] = self.base + [self.a[i] for i in ids]
        return project_request(r)
    def test_source_inventory_alone_does_not_select_meaning(self):
        x = self.result(); self.assertEqual(x['status'], 'DEFER'); self.assertEqual(x['sense_claims'], [])
    def test_positive_singleton_without_exclusion_is_not_unique(self):
        x = self.result('used:qur_tuhr'); self.assertEqual(x['status'], 'DEFER')
        self.assertEqual(x['owner_result']['rows'][0]['verdict'], 'SUPPORTED_PREMISES')
    def test_explicit_local_discrimination_licenses_scoped_projection(self):
        x = self.result('used:qur_tuhr', 'not-used:qur_hayd')
        self.assertEqual(x['status'], 'CONDITIONAL_UNIQUE_SENSE')
        self.assertEqual({c['sense_id'] for c in x['sense_claims']}, {'qur_tuhr'})
        self.assertFalse(x['native_checked']); self.assertFalse(x['world_truth_established'])
        self.assertFalse(x['grammar_path_certified']); self.assertFalse(x['speaker_intent_in_world_established'])
    def test_contradiction_blocks_and_additions_do_not_resolve_it(self):
        x = self.result('used:qur_tuhr', 'not-used:qur_tuhr', 'not-used:qur_hayd')
        self.assertEqual(x['status'], 'CONFLICT'); self.assertFalse(x['sense_claims'])
        self.assertIsNone(x['candidate_traces'][0]['add_only_minimal_completion'])
    def test_conflicted_rival_is_not_clean_exclusion(self):
        x = self.result('used:qur_tuhr', 'used:qur_hayd', 'not-used:qur_hayd')
        self.assertEqual(x['status'], 'CONFLICT'); self.assertFalse(x['sense_claims'])
    def test_omission_is_not_closure(self):
        r = deepcopy(self.r); r['known'] = self.base + [self.a['used:qur_tuhr'], self.a['not-used:qur_hayd']]
        r['proposed'] = r['proposed'][:1]
        self.assertEqual(project_request(r)['status'], 'DEFER_SCOPE_NOT_CLOSED')
    def test_no_proposal_is_not_a_closure_certificate(self):
        self.r['proposed'] = None
        self.assertEqual(project_request(self.r)['status'], 'DEFER_SCOPE_NOT_CLOSED')
    def test_budget_exhaustion_has_no_positive_partial_claim(self):
        self.r['budget'] = 0
        x = project_request(self.r); self.assertEqual(x['status'], 'RESOURCE_EXHAUSTED'); self.assertFalse(x['sense_claims'])
    def test_foreign_occurrence_cannot_supply_local_cue(self):
        foreign = deepcopy(self.a['used:qur_tuhr']); foreign['value']['frame']['occurrence']['source'] = 'other-source'
        self.r['known'] = self.base + [foreign, self.a['not-used:qur_hayd']]
        self.assertFalse(project_request(self.r)['sense_claims'])
    def test_cross_context_atom_cannot_supply_cue(self):
        foreign = deepcopy(self.a['used:qur_tuhr']); foreign['scope'] = 'other'
        self.r['known'] = self.base + [foreign, self.a['not-used:qur_hayd']]
        self.assertFalse(project_request(self.r)['sense_claims'])
    def test_changed_raw_revision_rejected(self):
        self.r['frame']['occurrence']['raw'] = 'إنّ'
        with self.assertRaises(ValueError): project_request(self.r)
    def test_boolean_span_rejected(self):
        self.r['frame']['occurrence']['start_byte'] = False
        with self.assertRaises(ValueError): project_request(self.r)
    def test_bare_inna_sara_illa_never_invent_semantic_rules(self):
        for raw in ('إنّ', 'صار', 'إلا'):
            r = deepcopy(self.r); r['frame']['expression'] = raw
            r['frame']['occurrence'].update(raw=raw, revision=sha256(raw.encode()).hexdigest(), end_byte=len(raw.encode()))
            r['proposed'] = []; r['known'] = []
            x = project_request(r)
            self.assertFalse(x['sense_claims']); self.assertEqual(x['status'], 'DEFER')
    def test_missing_plan_is_exact_minimum_for_one_fixed_conjunction(self):
        x = self.result('used:qur_tuhr'); trace = x['candidate_traces'][0]
        self.assertEqual(trace['add_only_minimal_completion'], [self.a['not-used:qur_hayd']])
        self.assertEqual(self.result('used:qur_tuhr', 'not-used:qur_hayd')['status'], 'CONDITIONAL_UNIQUE_SENSE')
    def test_exhaustive_signed_discrimination_oracle(self):
        # Independent declarative Boolean oracle, not production recurrence.
        for pu, nu, ph, nh in product((False, True), repeat=4):
            ids = [key for flag,key in zip((pu,nu,ph,nh),('used:qur_tuhr','not-used:qur_tuhr','used:qur_hayd','not-used:qur_hayd')) if flag]
            got = {x['sense_id'] for x in self.result(*ids)['sense_claims']}
            expected = ({'qur_tuhr'} if pu and not nu and nh and not ph else set()) | ({'qur_hayd'} if ph and not nh and nu and not pu else set())
            self.assertEqual(got, expected)
    def test_withdraw_restore_requires_new_review_and_never_revives_old_ref(self):
        scope = self.r['frame']['occurrence']['context']
        ledger = Ledger(ReviewPolicy(frozenset({('authored-review','FACT','fixture-reviewer',scope)})))
        bindings = {k:self.a[k] for k in ['established:qur_tuhr','established:qur_hayd','used:qur_tuhr','not-used:qur_hayd']}
        for identity, atom in bindings.items():
            node = Node(Stage.INPUT, Atom(owner.canonical_json(atom['value']), (), atom['positive']), scope)
            ledger.submit(identity,kind='FACT',scope=scope,source='authored-review',source_revision=1,node=node)
            ledger.approve(identity,'fixture-reviewer',1)
        def run():
            r = deepcopy(self.r); r['known'] = known_from_ledger(ledger, bindings); return project_request(r)['status']
        old = EvidenceRef('used:qur_tuhr',1)
        states = [run()]; ledger.withdraw(old.id); states.append(run())
        ledger.restore(old.id); states.append(run())
        with self.assertRaises(Rejected): ledger.approve(old.id,'fixture-reviewer',1)
        ledger.approve(old.id,'fixture-reviewer',3); states.append(run())
        self.assertEqual(states,['CONDITIONAL_UNIQUE_SENSE','DEFER','DEFER','CONDITIONAL_UNIQUE_SENSE'])
        self.assertFalse(ledger.valid(old)); self.assertTrue(ledger.valid(EvidenceRef(old.id,3)))
        replay = Ledger.replay(ledger.policy,ledger.events)
        self.assertEqual(known_from_ledger(replay,bindings),known_from_ledger(ledger,bindings))
    def test_lexical_attestation_withdrawal_blocks_projection(self):
        self.r['known'] = [self.a['established:qur_hayd'], self.a['used:qur_tuhr'], self.a['not-used:qur_hayd']]
        self.assertFalse(project_request(self.r)['sense_claims'])


class InternalOwnerBinding(unittest.TestCase):
    """Synthetic dependency fixture: these tests never claim native execution."""
    def setUp(self):
        from tools.grammar_catalog.semantic_projection import assess_from_owner
        from nabt import lafz_raw_cells
        self.assess, self.raw_cells = assess_from_owner, lafz_raw_cells
        self.r, atoms = fixture()
        self.raw = 'قُرْءُ'.encode()
        self.r['frame']['occurrence'].update(raw=self.raw.decode(), revision=sha256(self.raw).hexdigest(), end_byte=len(self.raw))
        self.r['known'] = [atoms[k] for k in ('established:qur_tuhr','established:qur_hayd','used:qur_tuhr','not-used:qur_hayd')]
        self.sid = self.r['frame']['occurrence']['source']
        result = owner.evaluate_request(self.r)
        report = {'native_checked':True,'acquisition_scan_complete':True,'context':{'profile_id':'linguistic'},
                  'source':{'source_id':self.sid,'raw_text':self.raw.decode(),'sha256':sha256(self.raw).hexdigest(),'bytes':len(self.raw)},
                  'occurrences':[{'native_request':self.r,'native_result':result,'candidates':result['rows']}]}
        digest = sha256(owner.canonical_json(report).encode()).hexdigest()
        app = {'accepted':True,'frame':self.r['frame'],'owner_result_ref':'/owner_report/occurrences/0/candidates/0',
               'owner_report_sha256':digest,'source_id':self.sid,'source_sha256':sha256(self.raw).hexdigest(),
               'concept_reference':{'owner':{'sense_id':'qur_tuhr'}},
               'identity_alignment':{'status':'EXACT_EXISTING_OWNER_ID'}}
        self.usage = {'source':{'id':self.sid,'text':self.raw.decode(),'sha256':sha256(self.raw).hexdigest()},
                      'owner_report':report,'owner_report_sha256':digest,'applications':[app],
                      'status':'SCOPED_SOURCE_USE_APPLICATIONS'}
        self.kw = {'source_id':self.sid,'source_version':'authored-fixture-v1',
                   'occurrences':[{'id':'lexical-occurrence','byte_start':0,'byte_end':len(self.raw)}]}
        self.projection = lafz_raw_cells.project(self.raw,**self.kw)
    def test_unbound_source_claim_remains_residual(self):
        got = self.assess(self.raw,self.sid,self.usage)
        self.assertFalse(got['sense_claims']); self.assertEqual(len(got['unlinked_source_claims']),1)
        self.assertEqual(got['Residuals'][0]['reason'],'MISSING_EXACT_PROJECTED_OCCURRENCE')
    def test_exact_projection_links_occurrence_without_grammar_promotion(self):
        got = self.assess(self.raw,self.sid,self.usage,raw_projection=self.projection,projection_request=self.kw)
        self.assertEqual(got['status'],'SCOPED_SOURCE_SENSE_CLAIMS')
        self.assertEqual(got['sense_claims'][0]['raw_occurrence_key'],self.projection['occurrences'][0]['key'])
        self.assertFalse(got['grammar_path_certified']); self.assertFalse(got['world_truth_established'])
    def test_selected_shorter_span_is_not_full_owner_occurrence(self):
        kw={**self.kw,'occurrences':[{'id':'first-cell','byte_start':0,'byte_end':len('قُ'.encode())}]}
        projected=self.raw_cells.project(self.raw,**kw)
        got=self.assess(self.raw,self.sid,self.usage,raw_projection=projected,projection_request=kw)
        self.assertFalse(got['sense_claims']); self.assertTrue(got['Residuals'])
    def test_modified_raw_projection_is_rejected_even_with_same_raw_hash(self):
        changed=deepcopy(self.projection);changed['authority']='SEMANTIC_LICENSE'
        with self.assertRaisesRegex(ValueError,'RAW_PROJECTION_REPLAY_DIFFERS'):
            self.assess(self.raw,self.sid,self.usage,raw_projection=changed,projection_request=self.kw)
    def test_independent_projection_request_is_mandatory(self):
        with self.assertRaisesRegex(ValueError,'INDEPENDENT_PROJECTION_REQUEST_REQUIRED'):
            self.assess(self.raw,self.sid,self.usage,raw_projection=self.projection)
    def test_foreign_source_report_rejected(self):
        with self.assertRaisesRegex(ValueError,'OWNER_SOURCE_BINDING_DIFFERS'):
            self.assess(self.raw,'other-source',self.usage,raw_projection=self.projection,projection_request=self.kw)
    def test_editorial_sense_alignment_is_not_promoted(self):
        self.usage['applications'][0]['identity_alignment']['status']='SCOPED_EDITORIAL_ALIGNMENT'
        got=self.assess(self.raw,self.sid,self.usage,raw_projection=self.projection,projection_request=self.kw)
        self.assertFalse(got['sense_claims'])
    def test_tampered_owner_result_rejected(self):
        self.usage['owner_report']['occurrences'][0]['native_result']['complete_proposal']=False
        with self.assertRaisesRegex(ValueError,'OWNER_REPORT_DIGEST_DIFFERS'):
            self.assess(self.raw,self.sid,self.usage,raw_projection=self.projection,projection_request=self.kw)


class ProjectionReviewControls(unittest.TestCase):
    def setUp(self):
        sample = InternalOwnerBinding(); sample.setUp()
        self.sample = sample
    def recompute_digest(self):
        s=self.sample
        value=sha256(owner.canonical_json(s.usage['owner_report']).encode()).hexdigest()
        s.usage['owner_report_sha256']=value
        for app in s.usage['applications']:app['owner_report_sha256']=value
    def result(self):
        s=self.sample
        return s.assess(s.raw,s.sid,s.usage,raw_projection=s.projection,projection_request=s.kw)
    def test_original_owner_conflict_is_not_hidden_by_local_supported_claim(self):
        self.sample.usage['status']='CONFLICT'
        result=self.result()
        self.assertEqual(result['status'],'CONFLICT')
        self.assertEqual(len(result['sense_claims']),1)
        self.assertEqual(result['owner_status'],'CONFLICT')
    def test_distinct_conflicting_occurrence_preserves_clean_claim_and_conflict(self):
        s=self.sample;word=s.raw;raw=word+b' '+word
        first=deepcopy(s.r)
        first['frame']['occurrence'].update(raw=raw.decode(),revision=sha256(raw).hexdigest())
        second=deepcopy(first)
        second['frame']['occurrence'].update(start_byte=len(word)+1,end_byte=len(raw))
        used=next(a for a in second['known'] if a['value']['kind']=='used' and a['positive'])
        second['known'].append(opposite(used))
        rows=[]
        for request in (first,second):
            response=owner.evaluate_request(request)
            rows.append({'native_request':request,'native_result':response,'candidates':response['rows']})
        s.usage['owner_report']['occurrences']=rows
        s.usage['owner_report']['source'].update(raw_text=raw.decode(),sha256=sha256(raw).hexdigest(),bytes=len(raw))
        s.usage['source'].update(text=raw.decode(),sha256=sha256(raw).hexdigest())
        s.usage['applications'][0].update(frame=first['frame'],source_sha256=sha256(raw).hexdigest())
        s.usage['status']='CONFLICT';s.raw=raw
        s.kw['occurrences']=[{'id':'first','byte_start':0,'byte_end':len(word)},
                             {'id':'second','byte_start':len(word)+1,'byte_end':len(raw)}]
        s.projection=s.raw_cells.project(raw,**s.kw);self.recompute_digest()
        result=self.result()
        self.assertEqual(result['status'],'CONFLICT');self.assertEqual(len(result['sense_claims']),1)
        self.assertEqual(len(result['projection_traces']),2)
        self.assertEqual(result['projection_traces'][1]['status'],'CONFLICT')
        self.assertEqual(result['owner_bridge_report'],s.usage)
    def test_omitted_or_reordered_owner_candidate_rows_are_not_silently_consumed(self):
        s=self.sample;original=deepcopy(s.usage)
        for mutate in (lambda rows:rows[:1],lambda rows:list(reversed(rows)),lambda rows:rows+[rows[0]]):
            s.usage=deepcopy(original)
            occurrence=s.usage['owner_report']['occurrences'][0]
            occurrence['candidates']=mutate(occurrence['candidates']);self.recompute_digest()
            with self.assertRaisesRegex(ValueError,'OWNER_CANDIDATE_INVENTORY_DIFFERS'):self.result()
    def test_duplicate_original_derivations_are_preserved(self):
        r,atoms=fixture()
        r['designations'].append(deepcopy(r['proposed'][0]['designation']))
        r['proposed']=owner.enumerate_candidates(r['frame'],r['designations'],r['relations'])
        r['known']=[atoms[k] for k in ('established:qur_tuhr','established:qur_hayd','used:qur_tuhr','not-used:qur_hayd')]
        result=project_request(r)
        self.assertEqual(len(result['owner_result']['rows']),3)
        self.assertEqual(len(result['candidate_traces']),3)
        self.assertEqual(len(result['sense_claims']),2)
        self.assertEqual({c['sense_id'] for c in result['sense_claims']},{'qur_tuhr'})
    def test_all_subsets_verify_fixed_conjunction_minimal_completion(self):
        r,atoms=fixture()
        requirements=[atoms[k] for k in ('established:qur_tuhr','used:qur_tuhr','not-used:qur_hayd')]
        for mask in range(8):
            known=[a for i,a in enumerate(requirements) if mask & (1<<i)]
            r['known']=known
            trace=project_request(r)['candidate_traces'][0]
            wanted=[a for i,a in enumerate(requirements) if not mask & (1<<i)]
            self.assertEqual(trace['add_only_minimal_completion'],wanted)
            for added_mask in range(8):
                additions=[a for i,a in enumerate(requirements) if added_mask & (1<<i)]
                r['known']=known+additions
                ready=project_request(r)['candidate_traces'][0]['ready']
                self.assertEqual(ready,(mask|added_mask)==7)
                if ready:self.assertGreaterEqual(len(additions),len(wanted))
            r['known']=known+wanted
            self.assertTrue(project_request(r)['candidate_traces'][0]['ready'])
    def test_unrelated_candidate_conflict_does_not_disappear_behind_clean_projection(self):
        r,atoms=fixture()
        r['known']=[atoms[k] for k in ('established:qur_tuhr','established:qur_hayd','used:qur_tuhr','not-used:qur_hayd')]
        r['known'].append(opposite(atoms['established:qur_hayd']))
        result=project_request(r)
        self.assertEqual(result['status'],'CONFLICT')
        self.assertEqual({c['sense_id'] for c in result['sense_claims']},{'qur_tuhr'})
        self.assertEqual(result['candidate_traces'][1]['owner_verdict'],'CONFLICT')
    def test_any_opposition_prevents_add_only_repair_of_selected_guard(self):
        r,atoms=fixture()
        requirements=[atoms[k] for k in ('established:qur_tuhr','used:qur_tuhr','not-used:qur_hayd')]
        for contrary in requirements:
            for added_mask in range(8):
                r['known']=[opposite(contrary)]+[a for i,a in enumerate(requirements) if added_mask & (1<<i)]
                trace=project_request(r)['candidate_traces'][0]
                self.assertFalse(trace['ready']);self.assertIsNone(trace['add_only_minimal_completion'])
    def test_ledger_change_during_collection_rejects_mixed_snapshot(self):
        r,atoms=fixture();atom=atoms['used:qur_tuhr'];scope=atom['scope']
        ledger=Ledger(ReviewPolicy(frozenset({('review','FACT','reviewer',scope)})))
        node=Node(Stage.INPUT,Atom(owner.canonical_json(atom['value']),(),True),scope)
        ledger.submit('support',kind='FACT',scope=scope,source='review',source_revision=1,node=node)
        ledger.approve('support','reviewer',1);valid=ledger.valid
        def withdrawing(ref):
            answer=valid(ref);ledger.withdraw(ref.id);return answer
        with patch.object(ledger,'valid',side_effect=withdrawing),self.assertRaisesRegex(ValueError,'LEDGER_CHANGED_DURING_PROJECTION'):
            known_from_ledger(ledger,{'support':atom})
        self.assertFalse(known_from_ledger(ledger,{'support':atom}))

if __name__ == '__main__': unittest.main()
