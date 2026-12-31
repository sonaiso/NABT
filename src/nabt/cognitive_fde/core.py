"""Finite grounded support calculus. Approval is a trusted external premise."""
from __future__ import annotations
from dataclasses import dataclass, replace, asdict
from enum import IntEnum
from hashlib import sha256
from itertools import product
from types import MappingProxyType
import json

LAW_VERSION = "nabt.cognitive.companion/0.1"
class Stage(IntEnum):
    INPUT=0
    CONCEPTION=1
    LINKING=2
    INTERPRETATION=3
    JUDGMENT=4
class Rejected(ValueError): pass
class ResourceLimit(RuntimeError): pass

def text(x):
    if not isinstance(x,str) or not x.strip(): raise Rejected("nonempty text required")
    return x
def positive_int(x):
    if type(x) is not int or x<1: raise Rejected("positive integer, not boolean, required")
    return x
def digest(x):
    return sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

@dataclass(frozen=True)
class Atom:
    predicate:str
    args:tuple[str,...]=()
    positive:bool=True
    def __post_init__(self):
        text(self.predicate)
        if type(self.args) is not tuple or type(self.positive) is not bool: raise Rejected("typed atom required")
        for x in self.args: text(x)
    def opposite(self): return replace(self,positive=not self.positive)

@dataclass(frozen=True)
class Node:
    stage:Stage
    atom:Atom
    scope:str
    def __post_init__(self):
        if not isinstance(self.stage,Stage) or not isinstance(self.atom,Atom): raise Rejected("typed node required")
        text(self.scope)
    def opposite(self): return replace(self,atom=self.atom.opposite())
def node_data(n):
    return dict(stage=n.stage.name,predicate=n.atom.predicate,args=list(n.atom.args),positive=n.atom.positive,scope=n.scope)
def node_from(d):
    return Node(Stage[d['stage']],Atom(d['predicate'],tuple(d['args']),d['positive']),d['scope'])

@dataclass(frozen=True,order=True)
class EvidenceRef:
    id:str
    revision:int
    def __post_init__(self):
        text(self.id); positive_int(self.revision)

@dataclass(frozen=True)
class Rule:
    id:str
    inputs:tuple[Node,...]
    output:Node
    witness_id:str
    def __post_init__(self):
        text(self.id); text(self.witness_id)
        if type(self.inputs) is not tuple or not self.inputs: raise Rejected("explicit premises required")
        if self.output.stage==Stage.INPUT: raise Rejected("cannot rewrite source facts")
        if any(n.scope!=self.output.scope for n in self.inputs): raise Rejected("cross-scope rule")
        if any(n.stage>=self.output.stage for n in self.inputs): raise Rejected("cyclic/backward rule")
        if max(n.stage for n in self.inputs)!=self.output.stage-1: raise Rejected("cannot skip a stage")
    @property
    def commitment(self):
        return digest(dict(law=LAW_VERSION,id=self.id,inputs=[node_data(n) for n in self.inputs],output=node_data(self.output),witness_id=self.witness_id))

@dataclass(frozen=True)
class Evidence:
    id:str
    revision:int
    kind:str
    scope:str
    source:str
    source_revision:int
    node:Node|None=None
    rule_commitment:str|None=None
    state:str="PENDING"
    reviewer:str|None=None

@dataclass(frozen=True)
class ReviewPolicy:
    """Administrative configuration, not an OS authentication mechanism."""
    grants:frozenset[tuple[str,str,str,str]]
    def permits(self,e,reviewer):
        return (e.source,e.kind,reviewer,e.scope) in self.grants

class Ledger:
    def __init__(self,policy):
        self.policy=policy; self._records={}; self._events=[]
    @property
    def records(self): return MappingProxyType(self._records)
    @property
    def version(self): return len(self._events)
    @property
    def events(self): return json.loads(json.dumps(self._events,ensure_ascii=False))
    def submit(self,id,*,kind,scope,source,source_revision,node=None,rule_commitment=None):
        for x in (id,scope,source): text(x)
        positive_int(source_revision)
        if id in self._records: raise Rejected("immutable ID; restore or use new ID")
        if kind=='FACT':
            if not isinstance(node,Node) or node.stage!=Stage.INPUT or node.scope!=scope or rule_commitment is not None: raise Rejected("fact must bind exact scoped input")
        elif kind=='RULE':
            text(rule_commitment)
            if node is not None: raise Rejected("rule witness cannot inject a fact")
        else: raise Rejected("unknown evidence kind")
        self._records[id]=Evidence(id,1,kind,scope,source,source_revision,node,rule_commitment)
        self._events.append(dict(action='submit',id=id,kind=kind,scope=scope,source=source,source_revision=source_revision,node=node_data(node) if node else None,rule_commitment=rule_commitment))
        return EvidenceRef(id,1)
    def approve(self,id,reviewer,expected_revision):
        positive_int(expected_revision); e=self._records[id]
        if e.revision!=expected_revision or e.state!='PENDING': raise Rejected("stale approval or not pending")
        if not self.policy.permits(e,reviewer): raise Rejected("unauthorized source/reviewer/kind/scope")
        self._records[id]=replace(e,state='APPROVED',reviewer=reviewer)
        self._events.append(dict(action='approve',id=id,reviewer=reviewer,expected_revision=expected_revision))
        return EvidenceRef(id,expected_revision)
    def withdraw(self,id):
        e=self._records[id]
        if e.state=='WITHDRAWN': raise Rejected("already withdrawn")
        self._records[id]=replace(e,revision=e.revision+1,state='WITHDRAWN',reviewer=None)
        self._events.append(dict(action='withdraw',id=id))
    def restore(self,id):
        e=self._records[id]
        if e.state!='WITHDRAWN': raise Rejected("only withdrawn evidence may be restored")
        e=replace(e,revision=e.revision+1,state='PENDING',reviewer=None)
        self._records[id]=e; self._events.append(dict(action='restore',id=id))
        return EvidenceRef(id,e.revision)
    def valid(self,ref):
        e=self._records.get(ref.id)
        return bool(e and e.revision==ref.revision and e.state=='APPROVED')
    @classmethod
    def replay(cls,policy,events):
        ledger=cls(policy)
        for event in events:
            d=dict(event); action=d.pop('action')
            if action=='submit':
                d['node']=node_from(d['node']) if d['node'] else None
                ledger.submit(**d)
            elif action in ('approve','withdraw','restore'): getattr(ledger,action)(**d)
            else: raise Rejected("unknown event")
        return ledger

@dataclass(frozen=True)
class Proof:
    node:Node
    witness:EvidenceRef
    rule_id:str|None=None
    parents:tuple[Proof,...]=()
    @property
    def support(self):
        return frozenset([self.witness]).union(*(p.support for p in self.parents))

@dataclass(frozen=True)
class Receipt:
    target:Node
    status:str
    ledger_version:int
    law_commitment:str
    positive:tuple[Proof,...]
    negative:tuple[Proof,...]

@dataclass(frozen=True)
class Need:
    kind:str
    node:Node|None=None
    rule_id:str|None=None

@dataclass(frozen=True)
class KnowledgeRequest:
    id:str
    target:Node
    need:Need
    ledger_version:int
    reason:str
    question_ar:str
    alternative_groups:tuple[int,...]=()

def minimal_sets(values):
    result=[]
    for value in values:
        if any(x<=value for x in result): continue
        result=[x for x in result if not value<x]+[value]
    return tuple(result)

class Engine:
    def __init__(self,ledger,rules,max_proofs=10000):
        self.ledger=ledger
        if len({r.id for r in rules})!=len(rules): raise Rejected("duplicate rule ID")
        if len({r.witness_id for r in rules})!=len(rules): raise Rejected("one bound license per rule")
        self.rules=MappingProxyType({r.id:r for r in rules})
        self.law_commitment=digest(sorted(r.commitment for r in rules))
        self.max_proofs=positive_int(max_proofs)
        self._issued={}
    def rule_ref(self,r):
        e=self.ledger.records.get(r.witness_id)
        if (e and e.kind=='RULE' and e.scope==r.output.scope and
            e.rule_commitment==r.commitment and self.ledger.valid(EvidenceRef(e.id,e.revision))):
            return EvidenceRef(e.id,e.revision)
        return None
    def verify_proof(self,p):
        if not isinstance(p,Proof) or not self.ledger.valid(p.witness): return False
        e=self.ledger.records[p.witness.id]
        if p.rule_id is None:
            return not p.parents and p.node.stage==Stage.INPUT and e.kind=='FACT' and e.node==p.node
        r=self.rules.get(p.rule_id)
        return bool(r and r.output==p.node and self.rule_ref(r)==p.witness and
                    tuple(x.node for x in p.parents)==r.inputs and
                    all(self.verify_proof(x) for x in p.parents))
    def transition(self,rule_id,parents):
        if rule_id not in self.rules: raise Rejected("uninstalled rule")
        r=self.rules[rule_id]; ref=self.rule_ref(r)
        if ref is None: raise Rejected("rule license missing/pending/withdrawn/mismatched")
        p=Proof(r.output,ref,r.id,tuple(parents))
        if not self.verify_proof(p): raise Rejected("premise or evidence contract failed")
        return p
    def derive(self):
        proofs={}; count=0
        def insert(p):
            nonlocal count
            count+=1
            if count>self.max_proofs: raise ResourceLimit("proof budget exhausted, not an UNVERIFIED judgment")
            old=proofs.get(p.node,[])
            if any(q.support<=p.support for q in old): return
            proofs[p.node]=[q for q in old if not p.support<q.support]+[p]
        for e in self.ledger.records.values():
            ref=EvidenceRef(e.id,e.revision)
            if e.kind=='FACT' and self.ledger.valid(ref): insert(Proof(e.node,ref))
        for stage in list(Stage)[1:]:
            for r in self.rules.values():
                if r.output.stage!=stage or self.rule_ref(r) is None: continue
                for parents in product(*(proofs.get(n,()) for n in r.inputs)):
                    insert(self.transition(r.id,parents))
        return {n:tuple(v) for n,v in proofs.items()}
    def evaluate(self,target):
        if target.stage!=Stage.JUDGMENT or not target.atom.positive: raise Rejected("query a positive judgment node")
        proofs=self.derive(); pos=proofs.get(target,()); neg=proofs.get(target.opposite(),())
        status='CONFLICT' if pos and neg else 'VERIFIED' if pos else 'REFUTED' if neg else 'UNVERIFIED'
        return Receipt(target,status,self.ledger.version,self.law_commitment,pos,neg)
    def verify_receipt(self,r):
        # Replay detects new opposing proofs even when old positive leaves survive.
        if r.law_commitment!=self.law_commitment or r.ledger_version!=self.ledger.version: return False
        if not all(self.verify_proof(p) for p in r.positive+r.negative): return False
        return r==self.evaluate(r.target)
    def missing_sets(self,target):
        available=self.derive(); cache={}
        def missing(node):
            if node in available: return (frozenset(),)
            if node in cache: return cache[node]
            if node.stage==Stage.INPUT: return (frozenset([Need('FACT',node=node)]),)
            rows=[]
            for r in self.rules.values():
                if r.output!=node: continue
                extra=frozenset() if self.rule_ref(r) else frozenset([Need('RULE',rule_id=r.id)])
                for combo in product(*(missing(n) for n in r.inputs)):
                    rows.append(extra.union(*combo))
                    if len(rows)>self.max_proofs: raise ResourceLimit("missing-set search exhausted")
            result=minimal_sets(rows) if rows else (frozenset([Need('MODEL_GAP',node=node)]),)
            cache[node]=result
            return result
        return missing(target)
    def requests(self,target):
        receipt=self.evaluate(target)
        groups=()
        if receipt.status=='CONFLICT': needs={Need('RESOLVE_CONFLICT',node=target)}
        elif receipt.status in ('VERIFIED','REFUTED'): needs=set()
        else:
            groups=self.missing_sets(target)
            needs=set().union(*groups)
        out=[]
        for need in sorted(needs,key=repr):
            reason='MISSING'
            if need.kind=='FACT':
                states={e.state for e in self.ledger.records.values() if e.node==need.node}
                reason='PENDING_REVIEW' if 'PENDING' in states else 'WITHDRAWN' if 'WITHDRAWN' in states else 'MISSING'
                label=need.node.atom.predicate+'('+', '.join(need.node.atom.args)+')'
                label=('إثبات: ' if need.node.atom.positive else 'نفي صريح: ')+label
                question=f'يلزم شاهد معتمد على {label} ضمن {need.node.scope}؛ ما مصدره ومراجعته؟'
            elif need.kind=='RULE':
                reason='RULE_LICENSE'; question=f'يلزم اعتماد شروط القاعدة {need.rule_id} من مراجع القواعد دون تغييرها ضمنيًا.'
            elif need.kind=='RESOLVE_CONFLICT':
                reason='CONFLICT'; question='توجد شواهد للقول ونقيضه؛ يلزم فحص التعارض قبل الحسم.'
            else:
                reason='MODEL_GAP'; question='لا توجد قاعدة مثبتة تصل إلى المطلوب؛ يلزم تصميم ومراجعة قاعدة جديدة.'
            rid=digest(dict(target=node_data(target),need=repr(need),version=self.ledger.version,law=self.law_commitment))
            req=KnowledgeRequest(rid,target,need,self.ledger.version,reason,question,
                                 tuple(i for i,g in enumerate(groups) if need in g))
            self._issued[rid]=req; out.append(req)
        return tuple(out)
    def answer(self,request,evidence_id,*,source,source_revision,claim):
        positive_int(source_revision)
        if self._issued.get(request.id)!=request or request.ledger_version!=self.ledger.version: raise Rejected("unknown or stale request; replay")
        need=request.need
        if need.kind!='FACT': raise Rejected("rules/model/conflict require a separate review workflow")
        if claim!=need.node: raise Rejected("answer does not assert the requested exact claim/polarity/scope")
        e=self.ledger.records.get(evidence_id)
        if e:
            if e.node!=need.node or e.source!=source or e.source_revision!=source_revision: raise Rejected("restoration identity mismatch")
            if e.state=='WITHDRAWN': return self.ledger.restore(evidence_id)
            raise Rejected("pending evidence needs review, not resubmission")
        return self.ledger.submit(evidence_id,kind='FACT',scope=need.node.scope,source=source,source_revision=source_revision,node=need.node)
    def training_sample(self,r):
        if not self.verify_receipt(r) or r.status not in ('VERIFIED','REFUTED'): raise Rejected("need current uncontested replay")
        support=frozenset().union(*(p.support for p in (r.positive or r.negative)))
        return dict(kind='CANDIDATE_ONLY',target=node_data(r.target),label=r.status,
                    ledger_version=self.ledger.version,law_commitment=self.law_commitment,
                    support=[asdict(x) for x in sorted(support)],
                    source_groups=sorted({self.ledger.records[x.id].source for x in support}),weights_modified=False)
    def revalidate_sample(self,s):
        # Rebuild authoritative lineage instead of trusting sample metadata.
        try:
            fresh=self.training_sample(self.evaluate(node_from(s['target'])))
            return s==fresh
        except (KeyError,TypeError,Rejected,ValueError):
            return False
