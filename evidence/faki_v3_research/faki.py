"""Finite FAKI research audit. NOT NTP, not a linguistic authority or registry.
Evidence atoms are requests for evidence; adding them in the lab is simulation.
No model-proposed claim can promote itself. Only native owner may license.
"""
from itertools import combinations
from dataclasses import dataclass
from hashlib import sha256
import json
def canon(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def digest(x):return sha256(canon(x)).hexdigest()
@dataclass(frozen=True)
class Rule:
    id:str
    requires:frozenset
    conclusion:str
    blockers:frozenset=frozenset()
    scope:str='LAB'
    authority:str='SIMULATION'
def closure(initial,rules,*,scope='LAB',negative=frozenset()):
    """Least fixed point for declared finite positive Horn rules with fixed
    independent negative blockers; conflict never counts as clean support."""
    known=set(initial)-set(negative);trace=[]
    while True:
        step=False
        for r in rules:
            if r.scope!=scope or r.authority!='SIMULATION':continue
            if r.conclusion not in known and r.conclusion not in negative and r.requires<=known and not r.blockers.intersection(negative):
                known.add(r.conclusion);trace.append((r.id,r.conclusion,sorted(r.requires)));step=True
        if not step:return frozenset(known),trace

def powerset(xs):
    xs=tuple(sorted(xs))
    if len(xs)>14:raise ValueError('bounded universe: max 14 atoms')
    for i in range(len(xs)+1):
        for m in combinations(xs,i):yield frozenset(m)

def solve(initial,rules,goal,universe,negative=frozenset(),target_allowed=True):
    initial=frozenset(initial);negative=frozenset(negative);universe=frozenset(universe)
    if initial&universe:raise ValueError('prior contains missing atom')
    if goal in initial or goal in universe:raise ValueError('target leakage')
    if not target_allowed:
        return dict(status='REJECTED_TARGET_SCOPE',domain_size=0,minimal=[],existing=False,complete=False,authority='NONE')
    options=[];count=0;closes=0
    existing=goal in closure(initial,rules,negative=negative)[0]
    for adds in powerset(universe):
        count+=1
        if goal not in closure(initial|adds,rules,negative=negative)[0]:continue
        closes+=1
        if not any(m<=adds for m in options):options.append(adds)
    status='EXISTING_EXPLANATION' if existing else ('DEFER_ALTERNATIVES' if len(options)>1 else 'DEFER_EVIDENCE' if options else 'RESIDUAL_NO_SOLUTION_IN_SCOPE')
    return dict(status=status,domain_size=count,closing_subsets=closes,minimal=[sorted(x) for x in options],existing=existing,complete=True,authority='NONE',order='set inclusion; incomparable retained; no cardinality-only dominance',initial=sorted(initial),universe=sorted(universe),goal=goal,negative=sorted(negative))

def simulate_case(case,negative=()):
    rules=[Rule(r['id'],frozenset(r['requires']),r['conclusion'],frozenset(r.get('blockers',[])),r.get('scope','LAB'),r.get('authority','SIMULATION')) for r in case['rules']]
    return solve(case['initial'],rules,case['goal'],case['universe'],frozenset(negative),case.get('target_allowed',True))
def binding(contract,known,negative,scope):
    """Structural check, not a real owner receipt. The input identity and
    scope must be preserved; unknown blocker status is a missing premise."""
    if contract['scope']!=scope:return {'state':'DEFER','missing':['scope_alignment'],'authority':'NONE'}
    vals=set(known);neg=set(negative)
    req=set(contract['necessary_conditions'])|set(contract['sufficient_conditions'])|set(contract['absence_witnesses'])
    conflict=req&neg
    if conflict:return {'state':'CONFLICT' if conflict&vals else 'BLOCK','missing':sorted(conflict),'authority':'NONE'}
    if set(contract['impediments'])&vals:return {'state':'BLOCK','missing':['impediment_removal'],'authority':'NONE'}
    missing=req-vals
    if missing:return {'state':'DEFER','missing':sorted(missing),'authority':'NONE'}
    return {'state':'CONDITIONAL_SIMULATION','missing':[],'authority':'NONE'}

def validate_proposal(payload,origins):
    """Jais/RAG proposal-only input validation. No PK write, no external I/O."""
    fields={'title','origin','goal','residual','proposed_change'}
    if type(payload) is not dict or set(payload)!=fields or any(type(v) is not str or not v.strip() for v in payload.values()) or payload['origin'] not in origins:
        return {'state':'REJECTED_STRUCTURE','authority':'NONE'}
    return {'state':'CANDIDATE','authority':'NONE','pk_admission':False,'candidate':dict(payload),'missing':['NoWeaker','independent_evidence','native_owner_receipt']}
