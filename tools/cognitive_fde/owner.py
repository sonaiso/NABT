"""Installed FDE owner. External access uses the sole NTP gateway boundary."""
from __future__ import annotations
from copy import deepcopy
from tools.evidence_lifecycle_v1 import ResourceLimit as BoundaryResourceLimit
from nabt.cognitive_fde.core import Ledger, Rejected, ResourceLimit, EvidenceRef, node_data
from nabt.cognitive_fde.fde import FDEEngine, receipt_data

SCHEMA='nabt.cognitive-fde.request.v1'
RESULT='nabt.cognitive-fde.result.v1'
MAX_EVENTS=32
MAX_INITIAL=64

def _require(condition,message):
    if not condition: raise ValueError(message)

def validate(payload):
    from .profiles import profile_ids
    required={'schema','profile','initial','events'}
    _require(type(payload) is dict and required<=payload.keys() and set(payload)<=required|{'target'},
             'FDE requires only schema/profile/initial/events/optional target')
    _require(payload['schema']==SCHEMA,'Unknown installed FDE request schema')
    _require(type(payload['profile']) is str and payload['profile'] in profile_ids(),'Unknown installed FDE profile')
    _require(type(payload['initial']) is list and all(type(x) is str and x for x in payload['initial']),
             'Initial witnesses must be fixed IDs')
    _require(len(set(payload['initial']))==len(payload['initial']),'Duplicate initial witness')
    if len(payload['initial'])>MAX_INITIAL: raise BoundaryResourceLimit('FDE initial witness budget exceeded')
    _require(type(payload['events']) is list,'FDE events must be a list')
    if len(payload['events'])>MAX_EVENTS: raise BoundaryResourceLimit('FDE event budget exceeded')
    for event in payload['events']:
        _require(type(event) is dict,'FDE event must be an object')
        action=event.get('action')
        _require(type(action) is str and action in ('submit','approve','withdraw','restore'),'Unknown FDE lifecycle action')
        expected={'action','witness','expected_revision'} if action=='approve' else {'action','witness'}
        _require(set(event)==expected,'Unexpected FDE event fields; no caller authority accepted')
        _require(type(event['witness']) is str and bool(event['witness']),'Exact witness ID required')
        if action=='approve':
            _require(type(event['expected_revision']) is int and event['expected_revision']>0,
                     'Approval revision must be a positive integer, not a boolean')
    if 'target' in payload:
        _require(type(payload['target']) is str and payload['target'],'Exact installed node key required')
    return deepcopy(payload)

def run(payload):
    from .profiles import build_profile,check_witness,algebraic_residual,concept_map,goals_snapshot,sufficiency_snapshot
    from tools.check_fde_refinement import verify_source_binding
    request=validate(payload)
    kernel_binding=verify_source_binding()
    profile=build_profile(request['profile'])
    # Pin the source/profile identity before initial facts or lifecycle events.
    # The typed view reads this same owner after replay; it builds no profile.
    typed_source_identity=None
    if request['profile'] in ('linguistic.asad.figurative.v1','linguistic.asad.conflict.v1'):
        from .typed_support import profile_identity,wire
        typed_source_identity=wire(profile_identity(profile))
    engine=profile['engine']
    _require(isinstance(engine,FDEEngine),'Installed profile must provide native FDE engine')
    witnesses,nodes=profile['witnesses'],profile['nodes']
    target_id=request.get('target',profile['target'])
    _require(target_id in nodes,'Target is not a registered profile node')
    if 'target_ids' in profile['metadata']:
        _require(target_id in profile['metadata']['target_ids'],'Target is not an installed goal')
    selected=request['initial']+[e['witness'] for e in request['events']]
    _require(all(i in witnesses for i in selected),'Unknown fixed source witness')
    target=nodes[target_id];timeline=[];deferred=[];prior=[]
    projection=None
    if 'support_token_families' in profile['metadata']:
        from nabt.cognitive_fde.support_matrix import SupportMatrix, IncrementalProjection
        projection=IncrementalProjection(SupportMatrix.compile(profile['metadata']['support_token_families']))
    def submit(identity):
        s=witnesses[identity]
        return engine.ledger.submit(identity,kind='FACT',scope=s['node'].scope,source=s['source'],
                                    source_revision=s['source_revision'],node=s['node'])
    def approve(identity,revision):
        s=witnesses[identity];e=engine.ledger.records.get(identity)
        _require(e is not None and e.node==s['node'] and e.source==s['source'] and
                 e.source_revision==s['source_revision'],'Witness identity/source differs from installed testimony')
        _require(e.revision==revision and e.state=='PENDING','Stale approval or witness is not pending')
        if not check_witness(profile,identity):
            deferred.append({'witness':identity,'revision':revision,'reason':'SOURCE_VERIFICATION_NOT_ESTABLISHED'})
            return False
        engine.ledger.approve(identity,s['reviewer'],revision)
        return True
    def record(action,applied=True):
        receipt=engine.evaluate(target)
        timeline.append({'action':action,'applied':applied,'ledger_version':engine.ledger.version,
            'target':receipt_data(receipt),'nodes':{k:receipt_data(engine.evaluate(n)) for k,n in nodes.items()},
            'relations':{i:receipt_data(engine.evaluate_relation(i)) for i in engine.rules},
            'previous_receipts_valid':[engine.verify_receipt(old) for old in prior]})
        goals=goals_snapshot(profile,target_id)
        if goals is not None:
            previous=timeline[-2].get('goal_management') if len(timeline)>1 else None
            delta={}
            for name in ('positive_goals','clean_goals','completed_goals'):
                before=set(previous[name]) if previous else set()
                after=set(goals[name])
                delta[name]={'gained':sorted(after-before),'lost':sorted(before-after)}
            def path_keys(paths):
                return {tuple((ref['id'],ref['revision']) for ref in sorted(path,key=lambda r:(r['id'],r['revision']))) for path in paths}
            delta['new_support_paths']={key:len(path_keys(paths)-path_keys(previous['support_paths'][key] if previous else []))
                                        for key,paths in goals['support_paths'].items()}
            timeline[-1]['goal_management']=goals
            timeline[-1]['knowledge_delta']=delta
            live={w for w in projection.matrix.columns if w in engine.ledger.records and
                  engine.ledger.valid(EvidenceRef(w,engine.ledger.records[w].revision))}
            projected=projection.update(live)
            _require(projected['outputs']=={key:row['positive_supported'] for key,row in goals['goals'].items()},
                     'Support matrix and FDE positive provenance differ')
            timeline[-1]['matrix_projection']=projected
        sufficiency=sufficiency_snapshot(profile,target_id)
        if sufficiency is not None:timeline[-1]['sufficiency']=sufficiency
        prior.append(receipt)
    try:
        for identity in request['initial']:
            ref=submit(identity);approve(identity,ref.revision)
        record({'action':'initial','witnesses':request['initial']})
        for event in request['events']:
            action,identity=event['action'],event['witness'];applied=True
            if action=='submit': submit(identity)
            elif action=='approve': applied=approve(identity,event['expected_revision'])
            elif action=='withdraw': engine.ledger.withdraw(identity)
            else: engine.ledger.restore(identity)
            record(event,applied)
        final=engine.evaluate(target);graph=engine.graph_snapshot(tuple(nodes.values()))
        completion=engine.completion_report(target);negative_completion=engine.completion_report(target,False)
        replay=FDEEngine(Ledger.replay(engine.ledger.policy,engine.ledger.events),tuple(engine.rules.values()),max_proofs=engine.max_proofs)
        replay_equal=replay.graph_snapshot(tuple(nodes.values()))==graph
        _require(replay_equal,'Internal event replay differs from final graph')
    except ResourceLimit as error: raise BoundaryResourceLimit(str(error)) from error
    except (Rejected,KeyError) as error: raise ValueError('Invalid FDE lifecycle: '+str(error)) from error
    result={'schema':RESULT,'request':request,'profile':request['profile'],'status':final.status,
        'target_id':target_id,'target':receipt_data(final),'graph':graph,'completion':completion,
        'negative_completion':negative_completion,'algebraic_residual':algebraic_residual(profile,target_id),
        'concept_map':concept_map(profile),'timeline':timeline,'event_replay_equal':replay_equal,
        'ledger_events':engine.ledger.events,'review_deferrals':deferred,'kernel_source_binding':kernel_binding,
        'source_profile':profile['metadata'],
        'installed_witnesses':{i:{'node':node_data(s['node']),'source':s['source'],
            'source_revision':s['source_revision'],'source_binding':s['source_binding']} for i,s in witnesses.items()},
        'authority':profile.get('authority','FIXED_SOURCE_BOUND_LINGUISTIC_PROFILE_WITH_FDE_SUPPORT_REPLAY'),
        'limits':{'caller_rules_accepted':False,'caller_reviewers_accepted':False,'unrestricted_arabic_parser':False,
            'whole_runtime_refinement_proved':False,'source_truth_is_independent':True,'weights_modified':False},
        'world_truth_established':False}
    if projection is not None:
        result['goal_management']=timeline[-1]['goal_management']
        result['support_matrix']=projection.matrix.data()
        result['knowledge_delta']=timeline[-1]['knowledge_delta']
    if 'sufficiency' in timeline[-1]:result['sufficiency']=timeline[-1]['sufficiency']
    if typed_source_identity is not None:
        from .typed_support import project
        try:
            result['typed_support']=project(profile,request,typed_source_identity,result)
        except ResourceLimit as error:
            raise BoundaryResourceLimit(str(error)) from error
        except (Rejected,KeyError) as error:
            raise ValueError('Invalid FDE typed support: '+str(error)) from error
    return result
