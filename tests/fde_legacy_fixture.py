"""Authored educational fixture, not a claim about a real learner or institution."""
from dataclasses import asdict
from nabt.cognitive_fde.core import *

SCOPE='demo:course-A:unit-1:2026-12-31'
FACT_SOURCE='fixture:assessment'
RULE_SOURCE='fixture:curriculum'

def fixture(active=None,negative=False,alternative=False):
    def n(s,p,positive=True): return Node(s,Atom(p,('ليلى','الوحدة-1'),positive),SCOPE)
    facts={k:n(Stage.INPUT,k) for k in ('entity_known','definition_known','completed','passed','blocked')}
    c=n(Stage.CONCEPTION,'learner_task_conceived')
    l=n(Stage.LINKING,'completion_bound')
    i=n(Stage.INTERPRETATION,'requirements_met')
    j=n(Stage.JUDGMENT,'eligible')
    rules=[Rule('conceive',(facts['entity_known'],facts['definition_known']),c,'law:conceive'),
           Rule('link',(c,facts['completed']),l,'law:link'),
           Rule('interpret',(l,facts['passed']),i,'law:interpret'),
           Rule('judge',(i,),j,'law:judge')]
    if negative:
        nl=n(Stage.LINKING,'blocking_bound'); ni=n(Stage.INTERPRETATION,'blocking_applies')
        rules += [Rule('link_negative',(c,facts['blocked']),nl,'law:link_negative'),
                  Rule('interpret_negative',(nl,),ni,'law:interpret_negative'),
                  Rule('judge_negative',(ni,),j.opposite(),'law:judge_negative')]
    policy=ReviewPolicy(frozenset([(FACT_SOURCE,'FACT','fact-reviewer',SCOPE),
                                   (RULE_SOURCE,'RULE','rule-reviewer',SCOPE)]))
    ledger=Ledger(policy)
    rows={k:v for k,v in facts.items() if k!='blocked' or negative}
    if alternative: rows['passed_alternative']=facts['passed']
    enabled=set(rows)|{r.witness_id for r in rules} if active is None else set(active)
    for id,node in rows.items():
        if id in enabled:
            ledger.submit(id,kind='FACT',scope=SCOPE,source=FACT_SOURCE,source_revision=1,node=node)
            ledger.approve(id,'fact-reviewer',1)
    for r in rules:
        if r.witness_id in enabled:
            ledger.submit(r.witness_id,kind='RULE',scope=SCOPE,source=RULE_SOURCE,source_revision=1,rule_commitment=r.commitment)
            ledger.approve(r.witness_id,'rule-reviewer',1)
    return Engine(ledger,rules),j,facts

def receipt_data(r):
    return dict(target=node_data(r.target),status=r.status,ledger_version=r.ledger_version,
                law_commitment=r.law_commitment,
                positive_supports=[[asdict(x) for x in sorted(p.support)] for p in r.positive],
                negative_supports=[[asdict(x) for x in sorted(p.support)] for p in r.negative])

def run_demo():
    active={'entity_known','definition_known','completed','law:conceive','law:link','law:interpret','law:judge'}
    e,target,facts=fixture(active)
    timeline=[]
    def record(event): timeline.append(dict(event=event,**receipt_data(e.evaluate(target))))
    record('missing_information')
    req=e.requests(target)[0]
    request=dict(id=req.id,reason=req.reason,question_ar=req.question_ar,
                 required=node_data(req.need.node),ledger_version=req.ledger_version)
    ref=e.answer(req,'passed',source=FACT_SOURCE,source_revision=1,claim=req.need.node)
    record('answer_pending_review')
    e.ledger.approve(ref.id,'fact-reviewer',ref.revision)
    accepted=e.evaluate(target); old=accepted.positive[0]; sample=e.training_sample(accepted)
    record('answer_reviewed')
    e.ledger.withdraw('passed'); record('witness_withdrawn')
    sample_valid_after_withdraw=e.revalidate_sample(sample)
    restored=e.ledger.restore('passed'); record('witness_restored_pending')
    e.ledger.approve(restored.id,'fact-reviewer',restored.revision)
    record('restored_witness_reviewed_fresh_replay')
    alternate,t,_=fixture(alternative=True)
    alternate.ledger.withdraw('passed')
    conflict,ct,_=fixture(negative=True)
    replay=Engine(Ledger.replay(e.ledger.policy,e.ledger.events),tuple(e.rules.values()))
    return dict(schema='nabt.cognitive.companion.demo.v1',source='AUTHORED_FIXTURE',
                knowledge_request=request,timeline=timeline,
                old_proof_revived=e.verify_proof(old),
                training_sample_valid_after_withdrawal=sample_valid_after_withdraw,
                alternative_after_withdrawal=receipt_data(alternate.evaluate(t)),
                contradictory_evidence=receipt_data(conflict.evaluate(ct)),
                event_replay_equal=replay.evaluate(target)==e.evaluate(target),
                events=e.ledger.events,weights_modified=False,world_truth_established=False)

if __name__=='__main__':
    print(json.dumps(run_demo(),ensure_ascii=False,indent=2))
