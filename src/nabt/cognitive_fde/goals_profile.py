"""All uploaded SLGE definitions and layer formulas as conditional FDE goals.

Source atoms are authored premise valuations for the attached model. Checking
membership and bytes is not an authentication of their truth in the world.
"""
from copy import deepcopy
from .core import Atom,Node,Stage,Ledger,ReviewPolicy,Rejected,node_data
from .fde import FDEEngine,FDERule,Ref,Not,And,Or,formula_data
from .goals_contract import PROFILE_IDS,DEFINITIONS,profile_definition,contract,source_catalog,goals_snapshot

SCHEMA='nabt.slge-goals.profile.v1'
LAW_SOURCE='installed:slge-attachment-conditional-dnf:v1'
LAW_REVIEWER='installed:slge-conditional-profile-policy'
FACT_REVIEWER='installed:slge-fixed-valuation-review'


def profile_ids():return PROFILE_IDS


def _literal(token):
 if token.startswith('+.'):return token[2:],True
 if token.startswith('-.'):return token[2:],False
 if token.startswith('not:'):return token[4:],False
 return token,True


def _opposite_id(token):
 if token.startswith('+.'):return '-.'+token[2:]
 if token.startswith('-.'):return '+.'+token[2:]
 if token.startswith('not:'):return token[4:]
 return 'not:'+token


def _balanced(operator,terms):
 """Reassociate a nonempty sequence without changing its ordered leaves.

 FDE conjunction/disjunction are associative (ComputedFDE). Balancing keeps
 the fixed attachment formulas within the existing gateway JSON depth bound.
 """
 if len(terms)==1:return terms[0]
 middle=len(terms)//2
 return operator(_balanced(operator,terms[:middle]),_balanced(operator,terms[middle:]))


def _dnf(family,token_nodes):
 alternatives=[]
 for members in family:
  if not members:raise Rejected('source requires an explicit nonempty support')
  alternatives.append(_balanced(And,[Ref(token_nodes[token]) for token in members]))
 if not alternatives:raise Rejected('source requires a finite explicit support family')
 return _balanced(Or,alternatives)


def build_profile(profile_id):
 definition=profile_definition(profile_id);scope=definition['scope'];source=definition['source']
 nodes={};labels={};witnesses={};rules=[];token_nodes={}
 families=definition['families'];original_tokens=sorted({token for family in families.values() for row in family for token in row})
 origins={token:[{'target':key,'support_index':index,'token':token} for key,family in families.items()
  for index,row in enumerate(family) if token in row] for token in original_tokens}
 def make(key,stage,predicate,label):
  n=Node(stage,Atom(predicate,(source['source_id'],source['version'],source['frame'])),scope)
  nodes[key]=n;labels[key]=label;return n
 for token in original_tokens:
  base,positive=_literal(token);key='input:'+base
  if key not in nodes:make(key,Stage.INPUT,'slge-premise:'+base,'فرضية المصدر: '+base)
  token_nodes[token]=nodes[key] if positive else nodes[key].opposite()
 for token in sorted(set(original_tokens)|{_opposite_id(t) for t in original_tokens}):
  base,positive=_literal(token);node=nodes['input:'+base] if positive else nodes['input:'+base].opposite()
  original=token if token in origins else _opposite_id(token)
  witnesses[token]={'node':node,'source':'attached:slge:valuation:'+base,'source_revision':1,
   'reviewer':FACT_REVIEWER,'source_binding':{'kind':'ATTACHMENT_FORMULA_ATOM_VALUATION',
    'source_id':source['source_id'],'source_version':source['version'],'frame':scope,
    'raw_html_sha256':source['raw_html_sha256'],'store_sha256':source['store_sha256'],
    'store_byte_span':[source['store_start_byte'],source['store_end_byte']],
    'literal':token,'assignment':'POSITIVE_HYPOTHESIS' if positive else 'NEGATIVE_HYPOTHESIS',
    'assignment_is_authored_fixture':True,'external_truth_asserted':False,
    'is_original_support_literal':token in origins,'original_literal_occurrences':origins[original]}}
 def rule(key,condition,output):rules.append(FDERule(key,condition,output,'law:'+key))
 for key,family in families.items():
  label=definition['labels'][key]
  c=make('conceived:'+key,Stage.CONCEPTION,'slge-conceived:'+key,'تصور: '+label)
  link=make('linked:'+key,Stage.LINKING,'slge-linked:'+key,'ربط: '+label)
  interpretation=make('interpreted:'+key,Stage.INTERPRETATION,'slge-interpreted:'+key,'تفسير: '+label)
  target=make(key,Stage.JUDGMENT,'slge-goal:'+key,'أهلية تعريفية بحسب صيغة السند: '+label)
  expression=_dnf(family,token_nodes)
  rule(key+':conceive',expression,c);rule(key+':conceive_negative',Not(expression),c.opposite())
  for stage,prior,out in [('link',c,link),('interpret',link,interpretation),('judge',interpretation,target)]:
   rule(key+':'+stage,Ref(prior),out);rule(key+':'+stage+'_negative',Not(prior),out.opposite())
 grants={(LAW_SOURCE,'RULE',LAW_REVIEWER,scope)}
 grants.update((w['source'],'FACT',FACT_REVIEWER,scope) for w in witnesses.values())
 ledger=Ledger(ReviewPolicy(frozenset(grants)))
 for item in rules:
  ledger.submit(item.witness_id,kind='RULE',scope=scope,source=LAW_SOURCE,source_revision=1,rule_commitment=item.commitment)
  ledger.approve(item.witness_id,LAW_REVIEWER,1)
 engine=FDEEngine(ledger,rules)
 metadata={'schema':SCHEMA,'profile_id':profile_id,'scope':scope,'node_labels_ar':labels,
  'source':source,'target_ids':list(families),'support_token_families':deepcopy(families),
  'token_witness_ids':{t:t for t in original_tokens},'original_support_tokens':original_tokens,
  'dependency_alternatives':definition['dependency_alternatives'],
  'source_rows':definition['source_rows'],'operational_contract':contract(profile_id),
  'coverage':{'definitions':10 if profile_id==DEFINITIONS else 0,'formula_targets':0 if profile_id==DEFINITIONS else 11,
   'uploaded_layers':None if profile_id==DEFINITIONS else 5,'cognitive_stages':4},
  'rule_acceptance':'INSTALLED_CONDITIONAL_DNF_POLICY_WITH_BOTH_SIGN_PROPAGATION',
  'premise_semantics':'Authored signed valuations of exact attached atoms; not certified external facts.',
  'goal_semantics':'DEFINED_SUPPORT_ELIGIBILITY_IFF_UPLOADED_DNF: the negative channel refutes this defined eligibility formula, not an arbitrary real-world consequent; no contraposition.',
  'formation_training_scope':'Uploaded weights/trained examples are retained source data; no training was rerun or inferred.',
  'dependency_semantics':'Expanded uploaded supports encode derivations; dependency DAG is planning metadata, never reinjected judgments.',
  'reservation_policy':'-.حجز is explicit negative evidence; absent reservation is N, not no reservation.',
  'initial_fact_count':0,'world_truth_established':False,'whole_runtime_refinement_proved':False}
 return {'engine':engine,'nodes':nodes,'witnesses':witnesses,'metadata':metadata,
  'target':definition['default_target'],'authority':'USER_ATTACHMENT_CONDITIONAL_GOAL_MODEL_ONLY'}


def check_witness(profile,witness_id):
 try:
  current=build_profile(profile['metadata']['profile_id'])
  if witness_id not in current['witnesses'] or profile['witnesses'][witness_id]!=current['witnesses'][witness_id]:return False
  binding=current['witnesses'][witness_id]['source_binding']
  return bool(binding['original_literal_occurrences']) and binding['external_truth_asserted'] is False
 except (KeyError,TypeError,ValueError,OSError):return False


def describe_profile(profile):
 return {'metadata':deepcopy(profile['metadata']),'target':profile['target'],
  'nodes':{k:node_data(n) for k,n in profile['nodes'].items()},
  'witnesses':{k:{**{a:b for a,b in w.items() if a!='node'},'node':node_data(w['node'])} for k,w in profile['witnesses'].items()},
  'rules':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
   'license_witness':r.witness_id,'commitment':r.commitment} for r in profile['engine'].rules.values()]}


def algebraic_residual(profile,target_key=None):
 target_key=target_key or profile['target']
 if target_key not in profile['nodes']:raise Rejected('unknown installed SLGE node')
 engine=profile['engine'];node=profile['nodes'][target_key];completion=engine.completion_report(node)
 def augment(need):
  row=deepcopy(need);matches=[k for k,w in profile['witnesses'].items() if row['kind']=='FACT' and node_data(w['node'])==row.get('node')]
  row.update(installed_witness_ids=matches,scope=profile['metadata']['scope'],
   availability='FIXED_CONDITIONAL_VALUATION_REVIEW_REQUIRED' if matches else 'NO_INSTALLED_BRIDGE',
   witness_kind='SOURCE_BOUND_SIGNED_PREMISE',request_text='حدد الشاهد ذي الإشارة والنطاق والإصدار الصحيح، ثم أعد الفحص؛ غياب الشاهد ليس نفيًا.')
  return row
 result={'schema':'nabt.slge.goal-residual.v1','target_key':target_key,
  'ledger_version':engine.ledger.version,'law_commitment':engine.law_commitment,
  'status':completion['receipt']['value']['name'],'completion':completion,
  'minimum_cardinality':completion['minimum_cardinality'],
  'residual_dnf':{'or':[{'and':[augment(n) for n in group]} for group in completion['all_inclusion_minimal']]},
  'cost_scope':'Distinct missing assertions/rule approvals in this finite conditional profile only',
  'addition_only_limit':'An added positive path does not erase a negative path; T can become B.',
  'reservation_missing_is_negative_evidence':False,'world_truth_established':False}
 if not engine.verify_completion_report(completion,node):raise Rejected('SLGE residual became stale')
 return result


def concept_map(profile):
 engine=profile['engine'];version=engine.ledger.version
 result={'schema':'nabt.slge.goal-concept-map.v1','profile_id':profile['metadata']['profile_id'],
  'ledger_version':version,'nodes':[{'id':key,'node':node_data(n),'label_ar':profile['metadata']['node_labels_ar'][key],
   'fde':engine.evaluate(n).value.name,'open_bridge':False} for key,n in profile['nodes'].items()],
  'relations':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
   'license':r.witness_id,'fde':engine.evaluate_relation(r.id).value.name,
   'meaning':'CONDITIONAL_ATTACHMENT_DNF_TRANSITION'} for r in engine.rules.values()],
  'dependency_alternatives':profile['metadata']['dependency_alternatives'],
  'support_token_families':profile['metadata']['support_token_families'],
  'source':profile['metadata']['source'],'coverage':profile['metadata']['coverage'],
  'layer_and_stage_axes_are_distinct':True,'world_truth_established':False}
 if engine.ledger.version!=version:raise Rejected('SLGE map became stale')
 return result
