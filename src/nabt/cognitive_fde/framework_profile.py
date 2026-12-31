"""Fixed authored binary-to-concept contract observations; no neural training."""
from copy import deepcopy
from hashlib import sha256
import json
from .core import Atom,Node,Stage,Ledger,ReviewPolicy,Rejected,node_data
from .fde import FDEEngine,FDERule,Ref,Or,formula_data,T,F,N,B
from .framework_contract import phi,hard_mask,adjudicate_candidates,completeness_record,absence_of_preventer,COMPLETENESS_ID,GUARD_NAMES

PROFILE_ID='framework.binary-to-concept.v1'
SCHEMA='nabt.framework-profile.v1'
LAW_SOURCE='installed:binary-to-concept-authored-contract.v1'
LAW_REVIEWER='installed:framework-conditional-policy-review'
FACT_REVIEWER='installed:framework-fixed-demonstration-check'
SCOPE=PROFILE_ID+':authored-fixtures-v1'
GAPS={'general_binary_to_root':'LEXICAL_ROOT_BRIDGE_UNSPECIFIED',
 'full_neural_bridge':'TRAINED_MODEL_AND_CONSTRAINT_INTEGRATION_UNESTABLISHED',
 'end_to_end_general':'GENERAL_CARRIER_SEMANTIC_COMPOSITION_CONTRACT_UNSPECIFIED'}


def _digest(value):
 return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def profile_ids():return (PROFILE_ID,)


def _candidate(identity,value):
 constraints={key:T for key in GUARD_NAMES};constraints['condition']=value
 return {'id':identity,'constraints':constraints}


def _observations():
 identity={'marked':phi('كَتَبَ'.encode(),source_id='framework:marked:v1'),
  'unmarked':phi('كتب'.encode(),source_id='framework:unmarked:v1'),
  'unsupported':phi('أَ'.encode(),source_id='framework:unsupported:v1')}
 mask=hard_mask([1,100,500,1000],[_candidate('allowed',T),_candidate('refuted',F),_candidate('unknown',N),_candidate('conflicted',B)])
 no_admitted=hard_mask([2,3],[_candidate('unknown',N),_candidate('conflicted',B)])
 certificate=completeness_record(COMPLETENESS_ID)
 bound={'source_id':certificate['source_id'],'source_sha256':certificate['source_sha256'],'completeness_id':COMPLETENESS_ID}
 unique=adjudicate_candidates([1,100],[_candidate('alpha',T),_candidate('beta',F)],**bound)
 pending=adjudicate_candidates([1,100],[_candidate('alpha',T),_candidate('beta',N)],**bound)
 return {'identity':identity,'masking':{'four_values':mask,'none_admitted':no_admitted,
  'bounded_unique':unique,'pending_alternative':pending,
  'absence_unknown':absence_of_preventer(N).name,'absence_negative_evidence':absence_of_preventer(F).name}}


def _check_identity(observation):
 marked=observation['marked'];unmarked=observation['unmarked'];unsupported=observation['unsupported']
 return (marked['status']=='CARRIER_IDENTITY_VERIFIED' and marked['source']['raw_hex']=='كَتَبَ'.encode().hex() and
  marked['source']['utf8_roundtrip_verified'] is True and marked['candidates'][0]['roundtrip_verified'] is True and
  marked['candidates'][0]['root'] is None and unmarked['status']=='DEFER' and
  len(unmarked['carrier_requirements'])==3 and all(r['kind']=='EXPLICIT_VOCALIZATION_REQUIRED' for r in unmarked['carrier_requirements']) and
  unsupported['status']=='DEFER' and unsupported['carrier_requirements'][0]['kind']=='ORTHOGRAPHIC_OR_CARRIER_BRIDGE_REQUIRED')


def _check_masking(observation):
 mask=observation['four_values'];none=observation['none_admitted']
 return ([r['fde'] for r in mask['candidates']]==['T','F','N','B'] and
  [r['probability'] for r in mask['candidates']]==[1.0,0.0,0.0,0.0] and
  mask['admitted']==['allowed'] and mask['deferred']==['unknown'] and mask['conflicting']==['conflicted'] and
  none['status']=='CONFLICT' and all(r['probability']==0.0 for r in none['candidates']) and
  observation['bounded_unique']['status']=='VERIFIED_UNIQUE' and
  observation['pending_alternative']['status']=='CONDITIONAL_UNIQUE' and
  observation['pending_alternative']['unresolved_alternatives']==['beta'] and
  observation['absence_unknown']=='N' and observation['absence_negative_evidence']=='T')


CHECKERS={'identity_observation':_check_identity,'masking_observation':_check_masking}


def build_profile(profile_id):
 if type(profile_id) is not str or profile_id!=PROFILE_ID:raise Rejected('unknown installed framework profile')
 observations=_observations();nodes={};labels={};witnesses={};rules=[]
 def make(key,stage,label):
  n=Node(stage,Atom(key,(PROFILE_ID,)),SCOPE);nodes[key]=n;labels[key]=label;return n
 for key,layer,label in [('identity_observation','identity','الرصد المحسوب لهوية البايتات والخلايا المحدودة'),
  ('masking_observation','masking','الرصد المحسوب لحجب المرشحين مع حفظ النقص والتعارض')]:
  n=make(key,Stage.INPUT,label)
  witnesses[key]={'node':n,'source':'installed:framework-fixture:'+layer+':v1','source_revision':1,
   'reviewer':FACT_REVIEWER,'source_binding':{'kind':'COMPUTED_AUTHORED_FIXED_DEMONSTRATION',
    'layer':layer,'observation_sha256':_digest(observations[layer]),'observation':observations[layer],
    'checker_id':key,'scope':SCOPE,'general_coverage_claim':False}}
 def rule(key,condition,output):rules.append(FDERule(key,condition,output,'law:'+key))
 targets={'identity_contract':'هوية UTF8 والخلايا A116 في الأمثلة المحدودة',
  'masking_contract':'عقد الحجب والاختيار المشروط في الأمثلة المحدودة',
  'general_binary_to_root':'استخراج الجذر العام من الثنائي: جسر معجمي ناقص',
  'full_neural_bridge':'جسر شبكة مدربة تحت القيود: غير منشأ في هذه الإضافة',
  'end_to_end_general':'الاكتمال العام من البايتات إلى المفهوم: عقد وجسور ناقصة'}
 for key,label in targets.items():
  c=make('conceived:'+key,Stage.CONCEPTION,'تصور: '+label)
  link=make('linked:'+key,Stage.LINKING,'ربط: '+label)
  interpretation=make('interpreted:'+key,Stage.INTERPRETATION,'تفسير: '+label)
  target=make(key,Stage.JUDGMENT,'حكم: '+label)
  if key in ('identity_contract','masking_contract'):
   witness='identity_observation' if key=='identity_contract' else 'masking_observation'
   rule(key+':conceive',Ref(nodes[witness]),c);rule(key+':link',Ref(c),link)
  else:
   rule(key+':identify_goal',Or(nodes['identity_observation'],nodes['masking_observation']),c)
   # No licensed carrier-to-root, trained-network, or general composition edge.
  rule(key+':interpret',Ref(link),interpretation);rule(key+':judge',Ref(interpretation),target)
 grants={(LAW_SOURCE,'RULE',LAW_REVIEWER,SCOPE)}
 grants.update((w['source'],'FACT',FACT_REVIEWER,SCOPE) for w in witnesses.values())
 ledger=Ledger(ReviewPolicy(frozenset(grants)))
 for item in rules:
  ledger.submit(item.witness_id,kind='RULE',scope=SCOPE,source=LAW_SOURCE,source_revision=1,rule_commitment=item.commitment)
  ledger.approve(item.witness_id,LAW_REVIEWER,1)
 engine=FDEEngine(ledger,rules)
 metadata={'schema':SCHEMA,'profile_id':PROFILE_ID,'scope':SCOPE,'node_labels_ar':labels,
  'rule_acceptance':'AUTHORED_BOUNDED_CONDITIONAL_CONTRACT_NOT_UNIVERSAL_PROOF','initial_fact_count':0,
  'layer_observations':observations,'first_generating_gaps':GAPS,
  'layer_separation':{'binary':'UTF8 identity and framed A116 cell identity only',
   'lexical':'Root/morphology/inflection remain unresolved without explicit bridge',
   'neural':'Pure supplied-logit mask interface; no model execution or training',
   'algebraic':'Existing FDE constraints and residual requirements; no scored candidate becomes proof'},
  'guard_schema':sorted(GUARD_NAMES),'evidence_guard_kind':'FDE_ADEQUACY_PROPOSITION_NOT_SCALAR_K',
  'uniqueness_scope':'Conditional on supplied guards and, when present, installed finite candidate-space completeness',
  'callable_checker_allowlist':list(CHECKERS),
  'truth_boundaries':{'root_encoded_in_unicode_bits':False,'trained_model_executed':False,
   'weights_updated':False,'general_arabic_verified':False,'world_truth_established':False}}
 return {'engine':engine,'nodes':nodes,'witnesses':witnesses,'metadata':metadata,
  'target':'end_to_end_general','authority':'FIXED_AUTHORED_BINARY_TO_CONCEPT_CONTRACT_OBSERVATIONS_ONLY'}


def check_witness(profile,witness_id):
 try:
  current=build_profile(profile['metadata']['profile_id'])
  if witness_id not in CHECKERS or profile['witnesses'][witness_id]!=current['witnesses'][witness_id]:return False
  return CHECKERS[witness_id](current['witnesses'][witness_id]['source_binding']['observation']) is True
 except (KeyError,TypeError,ValueError,OSError):return False


def describe_profile(profile):
 return {'metadata':deepcopy(profile['metadata']),'target':profile['target'],
  'nodes':{k:node_data(n) for k,n in profile['nodes'].items()},
  'witnesses':{k:{**{a:b for a,b in w.items() if a!='node'},'node':node_data(w['node'])} for k,w in profile['witnesses'].items()},
  'rules':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
   'license_witness':r.witness_id,'commitment':r.commitment} for r in profile['engine'].rules.values()]}


def algebraic_residual(profile,target_key=None):
 target_key=target_key or profile['target']
 if target_key not in profile['nodes']:raise Rejected('unknown framework target')
 engine=profile['engine'];target=profile['nodes'][target_key];completion=engine.completion_report(target)
 def augment(need):
  row=deepcopy(need);row['scope']=SCOPE
  matches=[k for k,w in profile['witnesses'].items() if row['kind']=='FACT' and node_data(w['node'])==row.get('node')]
  row['installed_witness_ids']=matches
  if row['kind']=='MODEL_GAP':
   key=next((k for k in GAPS if k in row.get('node',{}).get('predicate','')),None)
   row.update(gap_id=GAPS.get(key,'UNSPECIFIED_BRIDGE'),availability='NON_EXECUTABLE_MODEL_GAP',
    witness_kind='SOURCE_BOUND_SEMANTIC_OR_TRAINED_SYSTEM_BRIDGE',
    request_text='حدد عقد هذا الجسر وشواهده ومجاله؛ هوية البايتات ودرجات المرشحين لا تكفيان لإثباته.')
  elif row['kind']=='FACT':
   row.update(availability='FIXED_DEMONSTRATION_REPLAY_REQUIRED' if matches else 'NO_INSTALLED_WITNESS',
    witness_kind='COMPUTED_AUTHORED_FIXED_DEMONSTRATION',request_text='أعد حساب المثال المثبت وافحص العقد المحدود قبل اعتماد الشاهد.')
  return row
 result={'schema':'nabt.framework-residual.v1','target_key':target_key,'ledger_version':engine.ledger.version,
  'law_commitment':engine.law_commitment,'status':completion['receipt']['value']['name'],
  'completion':completion,'minimum_cardinality':completion['minimum_cardinality'],
  'residual_dnf':{'or':[{'and':[augment(n) for n in group]} for group in completion['all_inclusion_minimal']]},
  'first_generating_gap':GAPS.get(target_key),'first_generating_gaps':GAPS,
  'scope':'INSTALLED_PROFILE_REQUIREMENTS_ONLY; MODEL_GAP is not a quantified global proof obligation',
  'root_inferred_from_bits':False,'neural_model_executed':False,'general_completion_established':False,
  'world_truth_established':False}
 if not engine.verify_completion_report(completion,target):raise Rejected('framework residual became stale')
 return result


def concept_map(profile):
 engine=profile['engine'];version=engine.ledger.version
 result={'schema':'nabt.framework-concept-map.v1','profile_id':PROFILE_ID,'ledger_version':version,
  'nodes':[{'id':key,'node':node_data(n),'label_ar':profile['metadata']['node_labels_ar'][key],
   'fde':engine.evaluate(n).value.name,'open_bridge':key.startswith('linked:') and key.split(':',1)[1] in GAPS}
   for key,n in profile['nodes'].items()],
  'relations':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
   'license':r.witness_id,'fde':engine.evaluate_relation(r.id).value.name,
   'meaning':'BOUNDED_AUTHORED_CONTRACT_TRANSITION'} for r in engine.rules.values()],
  'layer_observations':deepcopy(profile['metadata']['layer_observations']),
  'first_generating_gaps':GAPS,'neural_model_executed':False,'world_truth_established':False}
 if engine.ledger.version!=version:raise Rejected('framework concept map became stale')
 return result
