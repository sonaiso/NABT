"""Provenance-carrying {not, and, or} FDE over the finite NABT stage graph.

Rules are separately licensed transitions, not material implications. Approval
is an external trust premise. FDE propagation and final acceptance are separate.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from itertools import product
from types import MappingProxyType
from .core import (EvidenceRef, Ledger, Need, Node, Rejected, ResourceLimit,
                   Rule, Stage, digest, node_data, positive_int, text)
from . import verified_kernel

FDE_LAW_VERSION = 'nabt.cognitive.fde/0.2'

@dataclass(frozen=True)
class FDEValue:
    t: bool
    f: bool
    def __post_init__(self):
        if type(self.t) is not bool or type(self.f) is not bool:
            raise Rejected('FDE bits must be booleans')
    @property
    def name(self):
        return {(False,False):'N',(True,False):'T',(False,True):'F',(True,True):'B'}[(self.t,self.f)]
    @property
    def status(self):
        return {'N':'UNVERIFIED','T':'VERIFIED','F':'REFUTED','B':'CONFLICT'}[self.name]
    @property
    def designated(self): return self.t
    @property
    def uncontested(self): return self.t and not self.f
    def neg(self): return FDEValue(*verified_kernel.neg((self.t,self.f)))
    def conj(self, other):
        if not isinstance(other,FDEValue): raise Rejected('FDE value required')
        return FDEValue(*verified_kernel.conj((self.t,self.f),(other.t,other.f)))
    def disj(self, other):
        if not isinstance(other,FDEValue): raise Rejected('FDE value required')
        return FDEValue(*verified_kernel.disj((self.t,self.f),(other.t,other.f)))
    def __invert__(self): return self.neg()
    def __and__(self,other): return self.conj(other)
    def __or__(self,other): return self.disj(other)

N=FDEValue(False,False)
T=FDEValue(True,False)
F=FDEValue(False,True)
B=FDEValue(True,True)

class Expr:
    def __invert__(self): return Not(self)
    def __and__(self,other): return And(self,other)
    def __or__(self,other): return Or(self,other)

@dataclass(frozen=True)
class Ref(Expr):
    node: Node
    def __post_init__(self):
        if not isinstance(self.node,Node): raise Rejected('exact scoped node required')

@dataclass(frozen=True)
class Not(Expr):
    arg: Expr
    def __post_init__(self): object.__setattr__(self,'arg',as_formula(self.arg))

@dataclass(frozen=True)
class And(Expr):
    left: Expr
    right: Expr
    def __post_init__(self):
        object.__setattr__(self,'left',as_formula(self.left))
        object.__setattr__(self,'right',as_formula(self.right))

@dataclass(frozen=True)
class Or(Expr):
    left: Expr
    right: Expr
    def __post_init__(self):
        object.__setattr__(self,'left',as_formula(self.left))
        object.__setattr__(self,'right',as_formula(self.right))

Formula=Ref|Not|And|Or

def as_formula(value):
    if isinstance(value,Node): return Ref(value)
    if type(value) in (Ref,Not,And,Or): return value
    raise Rejected('expected Ref, Not, And, Or, or Node')

def formula_nodes(value):
    stack=[(as_formula(value),0)]; nodes=set(); count=0
    while stack:
        expr,depth=stack.pop(); count+=1
        if depth>128 or count>100000: raise ResourceLimit('formula structure limit')
        if isinstance(expr,Ref): nodes.add(expr.node)
        elif isinstance(expr,Not): stack.append((expr.arg,depth+1))
        else: stack.extend(((expr.left,depth+1),(expr.right,depth+1)))
    return tuple(sorted(nodes,key=lambda n:repr(node_data(n))))

def formula_data(value):
    expr=as_formula(value); formula_nodes(expr)
    def walk(x):
        if isinstance(x,Ref): return dict(op='ref',node=node_data(x.node))
        if isinstance(x,Not): return dict(op='not',arg=walk(x.arg))
        return dict(op='and' if isinstance(x,And) else 'or',left=walk(x.left),right=walk(x.right))
    return walk(expr)

def _check_scope(expr):
    nodes=formula_nodes(expr)
    if len({n.scope for n in nodes})!=1: raise Rejected('formula must have one explicit scope')
    return nodes

@dataclass(frozen=True)
class FDERule:
    id: str
    condition: Expr
    output: Node
    witness_id: str
    def __post_init__(self):
        text(self.id); text(self.witness_id)
        if not isinstance(self.output,Node): raise Rejected('typed output required')
        condition=as_formula(self.condition); object.__setattr__(self,'condition',condition)
        nodes=_check_scope(condition)
        if self.output.stage==Stage.INPUT: raise Rejected('cannot overwrite source evidence')
        if any(n.scope!=self.output.scope for n in nodes): raise Rejected('cross-scope rule')
        if any(n.stage>=self.output.stage for n in nodes): raise Rejected('cyclic/backward rule')
        if max(n.stage for n in nodes)!=self.output.stage-1: raise Rejected('rule must include preceding stage')
    @property
    def commitment(self):
        return digest(dict(law=FDE_LAW_VERSION,id=self.id,condition=formula_data(self.condition),
                           output=node_data(self.output),witness_id=self.witness_id))

def rule_condition(rule):
    if isinstance(rule,FDERule): return rule.condition
    if isinstance(rule,Rule):
        result=Ref(rule.inputs[0])
        for node in rule.inputs[1:]: result=And(result,Ref(node))
        return result
    raise Rejected('typed Rule or FDERule required')

@dataclass(frozen=True)
class RelationTarget:
    rule_id: str
    def __post_init__(self): text(self.rule_id)

Support=frozenset[EvidenceRef]
Family=tuple[Support,...]

@dataclass(frozen=True)
class FDEReceipt:
    target: Expr|RelationTarget
    value: FDEValue
    status: str
    ledger_version: int
    law_commitment: str
    positive_supports: Family
    negative_supports: Family
    @property
    def positive(self): return self.positive_supports
    @property
    def negative(self): return self.negative_supports

class _Budget:
    def __init__(self,limit): self.limit=limit; self.used=0
    def tick(self):
        self.used+=1
        if self.used>self.limit: raise ResourceLimit('FDE support/plan budget exhausted; no judgment made')

def _element_key(item):
    if isinstance(item,EvidenceRef): return ('evidence',item.id,str(item.revision))
    if isinstance(item,Need):
        return ('need',item.kind,repr(node_data(item.node)) if item.node else '',item.rule_id or '')
    raise Rejected('unknown support or need element')

def _set_key(items): return (len(items),tuple(sorted(_element_key(x) for x in items)))

def _minimize(values,budget):
    out=[]
    for value in values:
        budget.tick()
        if any(x<=value for x in out): continue
        out=[x for x in out if not value<x]+[value]
    return tuple(sorted(out,key=_set_key))

def _either(left,right,budget): return _minimize((*left,*right),budget)
def _both(left,right,budget): return _minimize((a|b for a,b in product(left,right)),budget)

def receipt_data(receipt):
    target=(dict(kind='relation',rule_id=receipt.target.rule_id) if isinstance(receipt.target,RelationTarget)
            else dict(kind='formula',formula=formula_data(receipt.target)))
    return dict(target=target,value=dict(t=receipt.value.t,f=receipt.value.f,name=receipt.value.name),
                status=receipt.status,ledger_version=receipt.ledger_version,law_commitment=receipt.law_commitment,
                positive_supports=[[asdict(r) for r in sorted(s)] for s in receipt.positive_supports],
                negative_supports=[[asdict(r) for r in sorted(s)] for s in receipt.negative_supports],
                designated_for_fde=receipt.value.designated,uncontested_positive=receipt.value.uncontested,
                world_truth_established=False)

class FDEEngine:
    """Finite grounded DAG. Missing positive evidence never implies negation."""
    def __init__(self,ledger,rules,max_proofs=10000):
        if not isinstance(ledger,Ledger): raise Rejected('typed ledger required')
        rules=tuple(rules)
        for rule in rules: rule_condition(rule)
        if len({r.id for r in rules})!=len(rules): raise Rejected('duplicate rule ID')
        if len({r.witness_id for r in rules})!=len(rules): raise Rejected('one bound license per rule')
        self.ledger=ledger
        self.rules=MappingProxyType({r.id:r for r in rules})
        self.max_proofs=positive_int(max_proofs)
        self.law_commitment=digest(dict(law=FDE_LAW_VERSION,rules=sorted(r.commitment for r in rules)))

    def rule_ref(self,rule):
        evidence=self.ledger.records.get(rule.witness_id)
        if (evidence is not None and evidence.kind=='RULE' and
            evidence.scope==rule.output.scope and evidence.rule_commitment==rule.commitment and
            self.ledger.valid(EvidenceRef(evidence.id,evidence.revision))):
            return EvidenceRef(evidence.id,evidence.revision)
        return None

    def _license_needs(self,rule):
        if self.rule_ref(rule) is not None: return (frozenset(),)
        evidence=self.ledger.records.get(rule.witness_id)
        compatible=(evidence is None or (evidence.kind=='RULE' and
                    evidence.scope==rule.output.scope and evidence.rule_commitment==rule.commitment))
        kind='RULE' if compatible else 'RULE_BINDING_CONFLICT'
        # A fixed immutable ID with a different binding cannot be repaired by
        # approving/restoring it. A new reviewed rule version is required.
        return (frozenset((Need(kind,rule_id=rule.id),)),)

    def _formula_supports(self,expr,available,budget):
        tree,nodes=self._kernel_tree(expr)
        environment=tuple((available.get(n,()),available.get(n.opposite(),())) for n in nodes)
        supports=verified_kernel.fold(tree,environment,
            lambda pair:(pair[1],pair[0]),
            lambda left,right:(_both(left[0],right[0],budget),_either(left[1],right[1],budget)),
            lambda left,right:(_either(left[0],right[0],budget),_both(left[1],right[1],budget)))
        # The source-bound pure kernel is used on every actual condition and
        # queried formula, not only by an offline equivalence test.
        values=tuple((bool(available.get(n)),bool(available.get(n.opposite()))) for n in nodes)
        expected=verified_kernel.evaluate(tree,values)
        actual=(bool(supports[0]),bool(supports[1]))
        if actual!=expected:
            raise Rejected('FDE kernel/provenance value mismatch')
        return supports

    @staticmethod
    def _kernel_tree(expr):
        signed=formula_nodes(expr)
        canonical={n if n.atom.positive else n.opposite() for n in signed}
        nodes=tuple(sorted(canonical,key=lambda n:repr(node_data(n))))
        indices={n:i for i,n in enumerate(nodes)}
        def encode(value):
            if isinstance(value,Ref):
                n=value.node
                base=n if n.atom.positive else n.opposite()
                atom=('atom',indices[base])
                return atom if n.atom.positive else ('not',atom)
            if isinstance(value,Not): return ('not',encode(value.arg))
            if isinstance(value,And): return ('and',encode(value.left),encode(value.right))
            if isinstance(value,Or): return ('or',encode(value.left),encode(value.right))
            raise Rejected('unsupported formula')
        return encode(expr),nodes

    def _derive(self,budget):
        version=self.ledger.version; available={}
        for evidence in tuple(self.ledger.records.values()):
            ref=EvidenceRef(evidence.id,evidence.revision)
            if evidence.kind=='FACT' and self.ledger.valid(ref):
                available[evidence.node]=_either(available.get(evidence.node,()),
                                                 (frozenset((ref,)),),budget)
        for stage in list(Stage)[1:]:
            for rule in self.rules.values():
                if rule.output.stage!=stage: continue
                ref=self.rule_ref(rule)
                if ref is None: continue
                positive,_=self._formula_supports(rule_condition(rule),available,budget)
                output=_both(positive,(frozenset((ref,)),),budget)
                available[rule.output]=_either(available.get(rule.output,()),output,budget)
        if self.ledger.version!=version: raise Rejected('ledger changed during derivation; replay')
        return available

    def derive(self):
        """Fresh signed-node supports; this method itself is not an admission gate."""
        return self._derive(_Budget(self.max_proofs))

    def _relation_supports(self,rule,available,budget):
        positive,negative=self._formula_supports(rule_condition(rule),available,budget)
        ref=self.rule_ref(rule)
        license_positive=(frozenset((ref,)),) if ref is not None else ()
        # Relation = license AND condition. License has no negative-evidence
        # interface, so relation-negative supports are condition-negative ones.
        return _both(license_positive,positive,budget),negative

    def _make_receipt(self,target,positive,negative,version):
        value=FDEValue(bool(positive),bool(negative))
        if self.ledger.version!=version: raise Rejected('ledger changed during evaluation; replay')
        return FDEReceipt(target,value,value.status,version,self.law_commitment,positive,negative)

    def evaluate(self,target):
        if isinstance(target,RelationTarget): return self.evaluate_relation(target.rule_id)
        target=as_formula(target); _check_scope(target)
        version=self.ledger.version; budget=_Budget(self.max_proofs)
        available=self._derive(budget)
        positive,negative=self._formula_supports(target,available,budget)
        return self._make_receipt(target,positive,negative,version)

    def evaluate_relation(self,rule_id):
        if rule_id not in self.rules: raise Rejected('unknown relation/rule ID')
        version=self.ledger.version; budget=_Budget(self.max_proofs)
        available=self._derive(budget)
        positive,negative=self._relation_supports(self.rules[rule_id],available,budget)
        return self._make_receipt(RelationTarget(rule_id),positive,negative,version)

    def verify_receipt(self,receipt):
        if not isinstance(receipt,FDEReceipt): return False
        if receipt.ledger_version!=self.ledger.version or receipt.law_commitment!=self.law_commitment:
            return False
        try: return receipt==self.evaluate(receipt.target)
        except (Rejected,ResourceLimit,KeyError,TypeError,AttributeError): return False

    def verify_support(self,target,support,polarity=True):
        if type(polarity) is not bool or type(support) is not frozenset: return False
        if not support or any(not isinstance(ref,EvidenceRef) for ref in support): return False
        if not all(self.ledger.valid(ref) for ref in support): return False
        try:
            receipt=self.evaluate(target)
            return support in (receipt.positive_supports if polarity else receipt.negative_supports)
        except (Rejected,ResourceLimit,KeyError,TypeError,AttributeError): return False

    def _missing(self,target,polarity,budget,available,cache):
        key=(target,polarity)
        if key in cache: return cache[key]
        if isinstance(target,Ref):
            node=target.node if polarity else target.node.opposite()
            if available.get(node): result=(frozenset(),)
            elif node.stage==Stage.INPUT: result=(frozenset((Need('FACT',node=node),)),)
            else:
                alternatives=()
                for rule in self.rules.values():
                    if rule.output!=node: continue
                    license_need=self._license_needs(rule)
                    condition_need=self._missing(rule_condition(rule),True,budget,available,cache)
                    alternatives=_either(alternatives,_both(license_need,condition_need,budget),budget)
                result=alternatives or (frozenset((Need('MODEL_GAP',node=node),)),)
        elif isinstance(target,Not):
            result=self._missing(target.arg,not polarity,budget,available,cache)
        else:
            left=self._missing(target.left,polarity,budget,available,cache)
            right=self._missing(target.right,polarity,budget,available,cache)
            conjunction=isinstance(target,And)==polarity
            result=_both(left,right,budget) if conjunction else _either(left,right,budget)
        cache[key]=result
        return result

    def missing_sets(self,target,polarity=True):
        """Inclusion-minimal support plans; MODEL_GAP remains diagnostic.

        Plans add requested support, not absence of contrary support. Only
        explicit negative evidence can satisfy a negative fact need.
        """
        return self._batch_missing(((target,polarity),))[0]

    def relation_missing_sets(self,rule_id,polarity=True):
        return self.missing_sets(RelationTarget(rule_id),polarity)

    def _batch_missing(self,queries):
        """Share one derivation, charging its cost against each original query."""
        version=self.ledger.version
        available=None
        spent=0
        reports=[]
        for target,polarity in queries:
            if type(polarity) is not bool: raise Rejected('support polarity must be boolean')
            relation=isinstance(target,RelationTarget)
            if relation:
                if target.rule_id not in self.rules: raise Rejected('unknown relation/rule ID')
                rule=self.rules[target.rule_id]
                expr=rule_condition(rule)
            else:
                expr=as_formula(target)
                _check_scope(expr)
            budget=_Budget(self.max_proofs)
            if available is None:
                available=self._derive(budget)
                spent=budget.used
            else:
                budget.used=spent
            result=self._missing(expr,polarity,budget,available,{})
            if relation and polarity:
                result=_both(result,self._license_needs(rule),budget)
            if self.ledger.version!=version: raise Rejected('ledger changed during gap analysis')
            reports.append(result)
        return tuple(reports)

    def signed_residuals(self,targets):
        """Both polarities over a single pinned graph, without mixing alternatives."""
        rows=self._batch_missing((t,p) for t in targets for p in (True,False))
        return tuple(zip(rows[::2],rows[1::2],strict=True))

    @staticmethod
    def executable_plans(plans):
        return tuple(p for p in plans if all(n.kind in ('FACT','RULE') for n in p))

    @classmethod
    def cardinality_minima(cls,plans):
        plans=cls.executable_plans(plans)
        if not plans: return ()
        smallest=min(map(len,plans))
        return tuple(p for p in plans if len(p)==smallest)

    def minimum_missing_sets(self,target,polarity=True):
        return self.cardinality_minima(self.missing_sets(target,polarity))

    def relation_minimum_missing_sets(self,rule_id,polarity=True):
        return self.cardinality_minima(self.relation_missing_sets(rule_id,polarity))

    def completion_report(self,target,polarity=True):
        receipt=self.evaluate(target)
        plans=self.missing_sets(target,polarity)
        if not self.verify_receipt(receipt): raise Rejected('ledger changed during completion report')
        executable=self.executable_plans(plans); smallest=self.cardinality_minima(plans)
        opposite=receipt.value.f if polarity else receipt.value.t
        def need_data(need):
            item=dict(kind=need.kind)
            if need.node is not None:
                item['node']=node_data(need.node)
                records=[e for e in self.ledger.records.values() if e.kind=='FACT' and e.node==need.node]
                states={e.state for e in records}
                item['reason']=('PENDING_REVIEW' if 'PENDING' in states else
                                'WITHDRAWN' if 'WITHDRAWN' in states else need.kind)
                item['candidate_evidence']=[dict(id=e.id,revision=e.revision,state=e.state) for e in records]
            if need.rule_id is not None:
                item['rule_id']=need.rule_id
                r=self.rules[need.rule_id]; e=self.ledger.records.get(r.witness_id)
                item['witness_id']=r.witness_id
                item['reason']=('IMMUTABLE_BINDING_CONFLICT' if need.kind=='RULE_BINDING_CONFLICT' else
                                'PENDING_REVIEW' if e is not None and e.state=='PENDING' else
                                'WITHDRAWN' if e is not None and e.state=='WITHDRAWN' else 'MISSING_LICENSE')
            return item
        def plan_data(plan): return [need_data(n) for n in sorted(plan,key=_element_key)]
        result=dict(schema='nabt.fde.completion.v1',receipt=receipt_data(receipt),
                    ledger_version=receipt.ledger_version,law_commitment=receipt.law_commitment,
                    requested_support='positive' if polarity else 'negative',
                    all_inclusion_minimal=[plan_data(x) for x in plans],
                    executable_inclusion_minimal=[plan_data(x) for x in executable],
                    minimum_cardinality_plans=[plan_data(x) for x in smallest],
                    minimum_cardinality=len(smallest[0]) if smallest else None,
                    opposite_support_present=opposite,conflict_requires_review=opposite,
                    completion_guarantee='requested support only; opposite support may remain or emerge',
                    application_policy='recompute current report; submit/restore each exact assertion or license; independently review; then replay',
                    cost_model='one unit per distinct missing FACT assertion or RULE approval; MODEL_GAP and RULE_BINDING_CONFLICT are non-executable')
        if self.ledger.version!=receipt.ledger_version:
            raise Rejected('ledger changed while assembling completion metadata')
        return result

    def verify_completion_report(self,report,target,polarity=True):
        if not isinstance(report,dict): return False
        if report.get('ledger_version')!=self.ledger.version or report.get('law_commitment')!=self.law_commitment:
            return False
        try: return report==self.completion_report(target,polarity)
        except (Rejected,ResourceLimit,KeyError,TypeError,AttributeError): return False

    def graph_snapshot(self,nodes=()):
        version=self.ledger.version; known=set(nodes)
        if any(not isinstance(n,Node) for n in known): raise Rejected('typed graph nodes required')
        for evidence in self.ledger.records.values():
            if evidence.node is not None: known.add(evidence.node)
        for rule in self.rules.values():
            known.add(rule.output); known.update(formula_nodes(rule_condition(rule)))
        canonical={n if n.atom.positive else n.opposite() for n in known}
        node_rows=[receipt_data(self.evaluate(n)) for n in sorted(canonical,key=lambda n:repr(node_data(n)))]
        relation_rows=[]
        for id in sorted(self.rules):
            row=receipt_data(self.evaluate_relation(id)); row['rule_id']=id
            row['condition']=formula_data(rule_condition(self.rules[id]))
            row['output']=node_data(self.rules[id].output)
            row['meaning']='license AND condition; applicability of this transition, not output truth'
            relation_rows.append(row)
        if self.ledger.version!=version: raise Rejected('ledger changed during graph snapshot')
        return dict(schema='nabt.fde.graph.v1',ledger_version=version,law_commitment=self.law_commitment,
                    nodes=node_rows,relations=relation_rows,world_truth_established=False)
