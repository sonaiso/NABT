"""Historical v0.3 audit; no self-certification or exhaustive runtime bridge."""
from __future__ import annotations
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from nabt.cognitive_fde.core import Atom, Ledger, Node, ReviewPolicy, Stage, Rejected, node_data
from nabt.cognitive_fde.fde import FDEEngine, FDERule, Ref, Not, And, formula_data

PROFILE_ID='method.nabt-fde.v0_3.audit.v1'
SCHEMA='nabt.method-audit.profile.v1'
ROOT=Path(__file__).resolve().parents[2]
AUDIT_ROOT=ROOT/'evidence/fde_method_v1/audit_v0_3'
MANIFEST_SHA256='0b043485bda96600f3e26a4e14ccd021a28d993831b0d95bc87e68831fb57c5f'
THEOREM='Nabt.ComputedFDEPython.python_evaluate_refines_fde'
LAW_SOURCE='installed:nabt:method-audit-conditional-policy.v1'
LAW_REVIEWER='installed:method-policy-review'
FACT_REVIEWER='installed:sealed-v0.3-record-check'
FIRST_GENERATING_GAP='FULL_RUNTIME_CONTRACT_UNSPECIFIED'
PLAN_UNITS={
 'runtime_contract':('FULL_OBSERVATION_ERROR_RESOURCE_CONTRACT',(),
  'حدد عقدًا كاملاً للمشاهدات والأخطاء وحدود الموارد ومجال المدخلات للنسخة المدققة.'),
 'provenance_callbacks_refinement':('PROVENANCE_ANTICHAIN_CALLBACK_REFINEMENT',('runtime_contract',),
  'أثبت مطابقة استدعاءات الأسانيد الفعلية والاختزال إلى مضاد السلسلة للعقد المحدد.'),
 'minimal_gap_refinement':('ACTUAL_MINIMAL_GAP_ENUMERATOR_REFINEMENT',('runtime_contract','provenance_callbacks_refinement'),
  'أثبت مطابقة مولد فجوات المعلومات الفعلي، بما فيها الفشل والحدود، للعقد المحدد.'),
 'graph_assembly_refinement':('GRAPH_AND_FORMULA_ENCODING_REFINEMENT',('runtime_contract',),
  'أثبت صحة بناء الرسم وترميز العقد والعلاقات والصيغ مع حفظ النطاق والإشارة.'),
 'ledger_lifecycle_refinement':('LEDGER_REPLAY_LIFECYCLE_REFINEMENT',('runtime_contract',),
  'أثبت مطابقة السجل وإعادة التشغيل والسحب والاستعادة والاعتماد المقيد بالإصدار.'),
 'ntp_transport_refinement':('NTP_SERIALIZATION_DISPATCH_REFINEMENT',('runtime_contract',),
  'أثبت مطابقة التسلسل والتحليل والتوزيع وحدود الطلب والنتيجة عبر NTP.'),
 'composition_coverage_theorem':('COMPOSITION_AND_COVERAGE_THEOREM',
  ('runtime_contract','provenance_callbacks_refinement','minimal_gap_refinement','graph_assembly_refinement','ledger_lifecycle_refinement','ntp_transport_refinement'),
  'عرّف وأثبت مبرهنة تركيب وتغطية للعقد الكامل؛ قائمة العمل وحدها ليست هذه المبرهنة.')}
WITNESS_ASSETS={
 'audit_scope':('delivery',),
 'kernel_catalogue':('catalogue','theorem_manifest','lean_toolchain','fde_lean','semantics_lean','source_lean','refinement_lean','axiom_audit','formal_build_log'),
 'kernel_source_binding':('python_kernel','extractor','source_lean','source_binding'),
 'fde_77_tests':('fde_77_tests','test_native','test_runtime','test_linguistic','test_refinement','gateway_receipt'),
 'gateway_replay':('gateway_request','gateway_receipt','gateway_verification','catalogue'),
 'release_run_failure':('make_test_log','make_test_assessment','focused_failure_log')}


def _digest(value):
 return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _read_fixed(path):
 if path.is_symlink() or not path.resolve().is_relative_to(AUDIT_ROOT.resolve()):
  raise Rejected('audit evidence path escapes fixed bundle')
 for parent in path.parents:
  if parent==AUDIT_ROOT.parent: break
  if parent.is_symlink(): raise Rejected('audit evidence symlink rejected')
 return path.read_bytes()


def _manifest():
 raw=_read_fixed(AUDIT_ROOT/'manifest.json')
 if sha256(raw).hexdigest()!=MANIFEST_SHA256: raise Rejected('sealed audit manifest changed')
 return json.loads(raw)


def _asset(key,manifest=None):
 manifest=manifest or _manifest();record=manifest['files'][key]
 raw=_read_fixed(AUDIT_ROOT/record['path'])
 if len(raw)!=record['bytes'] or sha256(raw).hexdigest()!=record['sha256']:
  raise Rejected('sealed v0.3 evidence bytes changed: '+key)
 return raw


def _json(key,manifest=None): return json.loads(_asset(key,manifest))
def profile_ids(): return (PROFILE_ID,)


def _check_scope(manifest):
 r=_json('delivery',manifest)
 return (r['schema']=='nabt.fde.native-delivery.v0.3' and
  r['native_registration']['current_snapshot']==manifest['audited_snapshot_sha256'] and
  r['full_python_runtime_refinement'] is False and r['release_gate_passed'] is False)


def _check_catalogue(manifest):
 c=_json('catalogue',manifest);audit=_json('axiom_audit',manifest)
 rows=[r for r in c['theorems'] if r['name']==THEOREM]
 if len(rows)!=1 or rows[0]['module']!='Nabt.ComputedFDEPython': return False
 for key in ('fde_lean','semantics_lean','source_lean','refinement_lean','theorem_manifest','lean_toolchain'):
  record=manifest['files'][key]
  if c['inputs'].get(record['original_path'])!=record['sha256']: return False
 return (c['authority']=='COMPILED_DECLARATION_INDEX_ONLY' and
  rows[0]['source_sha256']==manifest['files']['refinement_lean']['sha256'] and
  audit['ok'] is True and audit['all_nabt_declarations_scanned'] is True and
  audit['project_axioms_allowed'] is False and THEOREM in audit['theorem_axioms'] and
  b'Build completed successfully' in _asset('formal_build_log',manifest))


def _check_source_binding(manifest):
 # Reuse a fixed installed extractor on data; never import sealed or caller code.
 from tools.check_fde_refinement_v0_3 import generated_source
 if sha256((ROOT/'tools/check_fde_refinement_v0_3.py').read_bytes()).hexdigest()!=manifest['files']['extractor']['sha256']:
  return False
 generated,binding=generated_source(_asset('python_kernel',manifest).decode())
 recorded=_json('source_binding',manifest)
 return (generated==_asset('source_lean',manifest).decode() and
  all(recorded[k]==v for k,v in binding.items()) and
  recorded['status']=='SOURCE_AST_BOUND' and recorded['formal_theorem']==THEOREM and
  recorded['full_python_plumbing_refinement'] is False)


def _check_tests(manifest):
 log=_asset('fde_77_tests',manifest).decode()
 if not re.search(r'\nRan 77 tests in [0-9.]+s\n\nOK\n\Z',log): return False
 if log.count(' ... ok\n')!=77: return False
 tests=_json('gateway_receipt',manifest)['proof_test_links']['tests']
 for key in ('test_native','test_runtime','test_linguistic','test_refinement'):
  record=manifest['files'][key]
  rows=[r for r in tests if r['path']==record['original_path']] if type(tests) is list else [tests[record['original_path']]]
  if len(rows)!=1 or rows[0]['sha256']!=record['sha256']: return False
 return True


def _check_gateway(manifest):
 request=_json('gateway_request',manifest);receipt=_json('gateway_receipt',manifest)
 verification=_json('gateway_verification',manifest)
 if (receipt['schema']!='nabt.io.result.v1' or receipt['status']!='EXECUTED' or
  receipt['request']!=request or receipt['request_sha256']!=_digest(request) or
  receipt['snapshot_sha256']!=manifest['audited_snapshot_sha256']): return False
 owner=receipt['execution']['owner_result'];result=owner['owner_result']
 return (request['route']=='ntp' and request['payload']['operation']=='cognitive.fde' and
  owner['operation']=='cognitive.fde' and result['event_replay_equal'] is True and
  [r['target']['value']['name'] for r in result['timeline']]==['N','N','T','N','N','T'] and
  verification['valid'] is True and verification['status']=='VERIFIED_IO_REPLAY' and
  receipt['proof_test_links']['catalogue']['sha256']==manifest['files']['catalogue']['sha256'])


def _check_failed_run(manifest):
 assessment=_json('make_test_assessment',manifest)
 log=_asset('make_test_log',manifest);focused=_asset('focused_failure_log',manifest).decode()
 return (assessment['execution_status']=='INTERRUPTED_AFTER_MISSING_PREREQUISITES' and
  assessment['full_suite_completed'] is False and assessment['full_suite_passed'] is False and
  assessment['exit_code']==130 and assessment['log']['sha256']==sha256(log).hexdigest() and
  assessment['log']['unittest_final_summary_present'] is False and b' ... ERROR' in log and
  'FileNotFoundError' in focused and 'examples/io_gateway/report_rank.json' in focused and
  focused.endswith('FAILED (errors=1)\n'))


# Callable objects, not names/imports supplied by a request.
CHECKERS={'audit_scope':_check_scope,'kernel_catalogue':_check_catalogue,
 'kernel_source_binding':_check_source_binding,'fde_77_tests':_check_tests,
 'gateway_replay':_check_gateway,'release_run_failure':_check_failed_run}


def _conjoin(*items):
 result=Ref(items[0]) if isinstance(items[0],Node) else items[0]
 for item in items[1:]: result=And(result,item)
 return result


def _obligations(scope):
 return [{'id':key,'witness_kind':kind,'scope':scope,'depends_on':list(dependencies),
  'request_text':request,'installed_witness_ids':[],'availability':'UNAVAILABLE_CERTIFICATE_NO_APPROVAL_PATH',
  'certificate_present':False} for key,(kind,dependencies,request) in PLAN_UNITS.items()]


def build_profile(profile_id):
 if type(profile_id) is not str or profile_id!=PROFILE_ID: raise Rejected('unknown fixed method profile')
 manifest=_manifest();scope=PROFILE_ID+':'+MANIFEST_SHA256
 nodes={};labels={};witnesses={};rules=[]
 def make(key,stage,label):
  node=Node(stage,Atom(key,(manifest['audited_snapshot_sha256'],manifest['historical_run_id'])),scope)
  nodes[key]=node;labels[key]=label;return node
 fact_labels={'audit_scope':'هوية النسخة القديمة وهدف التدقيق الثابت',
  'kernel_catalogue':'فهرس البرهان المجمّع ومصادره القديمة',
  'kernel_source_binding':'ربط مصدر Python القديم بالتمثيل الصوري المقيد',
  'fde_77_tests':'سجل نجاح 77 اختبارًا محددًا في النسخة القديمة',
  'gateway_replay':'سجل الطلب المستقل والغلاف وإعادة التحقق القديمة',
  'release_run_failure':'دليل توقف التشغيل الكلي القديم وفشل اختبار التجهيز المحدد'}
 for key,assets in WITNESS_ASSETS.items():
  node=make(key,Stage.INPUT,fact_labels[key])
  witnesses[key]={'node':node,'source':'sealed:v0.3:'+key,'source_revision':1,
   'reviewer':FACT_REVIEWER,'source_binding':{'kind':'SEALED_HISTORICAL_RECORD',
    'manifest_sha256':MANIFEST_SHA256,'audited_version':'0.3',
    'audited_snapshot_sha256':manifest['audited_snapshot_sha256'],'checker_id':key,
    'assets':{asset:deepcopy(manifest['files'][asset]) for asset in assets},'current_execution_claim':False}}
 for key,(_,_,request) in PLAN_UNITS.items(): make(key,Stage.INPUT,request)
 def rule(key,condition,output): rules.append(FDERule(key,condition,output,'law:'+key))
 target_labels={'kernel_refinement':'تنقيح النواة القديمة ضمن دلالة Python المقيدة وشروطها',
  'bounded_observation':'نجاح الاختبارات المحدودة وإعادة تحقق البوابة في الرصد القديم',
  'release_run_success':'اكتمل هذا التشغيل الكلي القديم بنجاح',
  'declared_workplan_complete':'اكتملت الوحدات السبع في خطة العمل المعلنة فقط',
  'full_runtime_refinement':'تطابق كامل التشغيل: العقد والجسر الشامل غير محددين',
  'general_arabic_applicability':'انطباق عام على العربية: لا جسر مرخص',
  'world_truth':'صدق القضايا في العالم: لا جسر مرخص'}
 for target,label in target_labels.items():
  c=make('conceived:'+target,Stage.CONCEPTION,'تصور: '+label)
  link=make('linked:'+target,Stage.LINKING,'ربط: '+label)
  interpretation=make('interpreted:'+target,Stage.INTERPRETATION,'تفسير: '+label)
  judgment=make(target,Stage.JUDGMENT,'حكم: '+label)
  if target=='release_run_success':
   rule(target+':conceive_failure',_conjoin(nodes['audit_scope'],nodes['release_run_failure']),c.opposite())
   rule(target+':link_failure',Not(c),link.opposite())
   rule(target+':interpret_failure',Not(link),interpretation.opposite())
   rule(target+':judge_failure',Not(interpretation),judgment.opposite())
  elif target in ('kernel_refinement','bounded_observation','declared_workplan_complete'):
   if target=='kernel_refinement':
    first=_conjoin(nodes['audit_scope'],nodes['kernel_catalogue']);second=_conjoin(c,nodes['kernel_source_binding'])
   elif target=='bounded_observation':
    first=_conjoin(nodes['audit_scope'],nodes['fde_77_tests']);second=_conjoin(c,nodes['gateway_replay'])
   else:
    first=_conjoin(nodes['audit_scope'],*(nodes[k] for k in PLAN_UNITS));second=Ref(c)
   rule(target+':conceive',first,c);rule(target+':link',second,link)
   rule(target+':interpret',Ref(link),interpretation);rule(target+':judge',Ref(interpretation),judgment)
  else:
   rule(target+':identify_goal',Ref(nodes['audit_scope']),c)
   # No conception-to-link rule or checklist-to-runtime bridge: MODEL_GAP.
   rule(target+':interpret',Ref(link),interpretation);rule(target+':judge',Ref(interpretation),judgment)
 grants={(LAW_SOURCE,'RULE',LAW_REVIEWER,scope)}
 grants.update((w['source'],'FACT',FACT_REVIEWER,scope) for w in witnesses.values())
 ledger=Ledger(ReviewPolicy(frozenset(grants)))
 for item in rules:
  ledger.submit(item.witness_id,kind='RULE',scope=scope,source=LAW_SOURCE,source_revision=1,rule_commitment=item.commitment)
  ledger.approve(item.witness_id,LAW_REVIEWER,1)
 engine=FDEEngine(ledger,rules)
 metadata={'schema':SCHEMA,'profile_id':PROFILE_ID,'scope':scope,'node_labels_ar':labels,
  'audited_artifact_version':'0.3','audited_snapshot_sha256':manifest['audited_snapshot_sha256'],
  'historical_run_id':manifest['historical_run_id'],'manifest_sha256':MANIFEST_SHA256,
  'manifest_path':'evidence/fde_method_v1/audit_v0_3/manifest.json','initial_fact_count':0,
  'rule_acceptance':'AUTHORED_CONDITIONAL_AUDIT_POLICY_NOT_LEAN_SELF_CERTIFICATION',
  'first_generating_gap':FIRST_GENERATING_GAP,'callable_checker_allowlist':list(CHECKERS),
  'historical_evidence_only':True,'certifies_current_v0_4':False,
  'kernel_claim_scope':'Accepted pure Python subset and arbitrary finite well-formed formulas; trusted extractor/Lean kernel/CPython; v0.3 source only.',
  'observation_claim_scope':'Sealed 77-test log and retained gateway acceptance, not universal correctness or a fresh rerun.',
  'workplan_scope':'Authored seven-unit granularity; no exhaustive contract or runtime sufficiency claim.',
  'proof_obligations':_obligations(scope),'no_self_evidence':'No derived method-profile result is an INPUT witness.',
  'negative_run_scope':'Only ThisRunCompletedSuccessfully is refuted by the sealed interrupted/failed run; runtime equivalence is not refuted.',
  'truth_boundaries':{'whole_runtime_refinement_proved':False,'all_arabic_complete':False,
   'world_truth_established':False,'runtime_contract_complete':False,'plan_implies_runtime_refinement':False}}
 return {'engine':engine,'nodes':nodes,'witnesses':witnesses,'metadata':metadata,
  'target':'full_runtime_refinement','authority':'FIXED_HISTORICAL_METHOD_AUDIT_OF_V0_3_ONLY'}


def check_witness(profile,witness_id):
 try:
  current=build_profile(profile['metadata']['profile_id'])
  if witness_id not in CHECKERS or profile['witnesses'][witness_id]!=current['witnesses'][witness_id]: return False
  manifest=_manifest()
  for asset in WITNESS_ASSETS[witness_id]: _asset(asset,manifest)
  return CHECKERS[witness_id](manifest) is True
 except (KeyError,TypeError,ValueError,OSError,UnicodeError): return False


def describe_profile(profile):
 return {'metadata':deepcopy(profile['metadata']),'target':profile['target'],
  'nodes':{k:node_data(v) for k,v in profile['nodes'].items()},
  'witnesses':{k:{**{a:b for a,b in w.items() if a!='node'},'node':node_data(w['node'])}
   for k,w in profile['witnesses'].items()},
  'rules':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
   'license_witness':r.witness_id,'commitment':r.commitment} for r in profile['engine'].rules.values()]}


def _workplan(profile):
 engine=profile['engine'];nodes=profile['nodes']
 supported={k for k in PLAN_UNITS if engine.evaluate(nodes[k]).value.t}
 missing=[k for k in PLAN_UNITS if k not in supported]
 frontier=[k for k in missing if set(PLAN_UNITS[k][1])<=supported]
 return {'scope':'DECLARED_SEVEN_UNIT_WORKPLAN_ONLY','unit_count':7,
  'missing_unit_count':len(missing),'missing_unit_ids':missing,
  'frontier':frontier,'frontier_requests':[row for row in _obligations(profile['metadata']['scope']) if row['id'] in frontier],
  'dependency_edges':[{'from':dependency,'to':key} for key,(_,dependencies,_) in PLAN_UNITS.items() for dependency in dependencies],
  'obligations':_obligations(profile['metadata']['scope']),
  'first_generating_gap':FIRST_GENERATING_GAP if 'runtime_contract' in missing else 'FULL_RUNTIME_EXHAUSTIVE_BRIDGE_UNLICENSED',
  'seven_is_global_minimum':False,'completing_plan_proves_runtime':False,
  'certificates_can_be_autoapproved':False,'current_plan_certificate_admission_available':False}


def algebraic_residual(profile,target_key=None):
 target_key=target_key or profile['target']
 if target_key not in profile['nodes']: raise Rejected('unknown fixed method target')
 engine=profile['engine'];target=profile['nodes'][target_key]
 completion=engine.completion_report(target);workplan=_workplan(profile)
 def augment(need):
  row=deepcopy(need);scope=profile['metadata']['scope']
  matches=[k for k,w in profile['witnesses'].items() if row['kind']=='FACT' and node_data(w['node'])==row.get('node')]
  row.update(scope=scope,installed_witness_ids=matches)
  if row['kind']=='FACT':
   unit=next((k for k in PLAN_UNITS if node_data(profile['nodes'][k])==row.get('node')),None)
   if unit:
    kind,dependencies,request=PLAN_UNITS[unit]
    row.update(obligation_id=unit,witness_kind=kind,depends_on=list(dependencies),request_text=request,
     availability='UNAVAILABLE_CERTIFICATE_NO_APPROVAL_PATH')
   else:
    row.update(witness_kind='SEALED_HISTORICAL_RECORD',request_text='أعد فحص سجل المصدر المثبت واعتمد إصداره الحالي ضمن النطاق نفسه.',
     availability='FIXED_WITNESS_REPLAY_REQUIRED' if matches else 'NO_INSTALLED_WITNESS')
  elif row['kind']=='MODEL_GAP':
   predicate=row.get('node',{}).get('predicate','')
   if 'full_runtime_refinement' in predicate:
    gap=FIRST_GENERATING_GAP;request='عرّف عقد التشغيل الكامل أولاً؛ لا يوجد جسر شامل مرخص من الخطة إلى صحة التشغيل.'
   elif 'general_arabic' in predicate:
    gap='GENERAL_ARABIC_BRIDGE_UNSPECIFIED';request='حدد مجال العربية ودلالتها ومعيار التغطية ثم قدم جسرًا مستقلًا؛ الأمثلة المحدودة لا تكفي.'
   elif 'world_truth' in predicate:
    gap='WORLD_EVIDENCE_AND_BRIDGE_UNSPECIFIED';request='قدم شاهدًا مستقلاً عن العالم وجسرًا محددًا من القضية إلى ذلك الشاهد.'
   else:
    gap='NO_LICENSED_POSITIVE_BRIDGE_FOR_THIS_HISTORICAL_RUN';request='لا تعِد كتابة نتيجة تشغيل قديم؛ أي تشغيل لاحق له هوية وشواهد مستقلة.'
   row.update(gap_id=gap,witness_kind='UNSPECIFIED_CONTRACT_OR_BRIDGE',request_text=request,
    availability='NON_EXECUTABLE_MODEL_GAP')
  return row
 terms=[{'and':[augment(n) for n in group]} for group in completion['all_inclusion_minimal']]
 result={'schema':'nabt.method-audit.residual.v1','target_key':target_key,
  'ledger_version':engine.ledger.version,'law_commitment':engine.law_commitment,
  'equation':'positive_support(target) = OR_d AND_e available(e), under this installed conditional profile only',
  'residual_dnf':{'or':terms},'minimum_cardinality':completion['minimum_cardinality'],
  'minimum_cardinality_scope':'INSTALLED_PROFILE_REQUIREMENT_SYMBOLS; MODEL_GAP is not an estimated proof count',
  'status':completion['receipt']['value']['name'],'completion':completion,'workplan':workplan,
  'first_generating_gap':workplan['first_generating_gap'],'dependency_frontier':workplan['frontier'],
  'full_runtime_global_minimum_known':False,'full_runtime_contract_complete':False,
  'same_run_success_repairable_by_adding_claims':False,
  'addition_only_limit':'Adding positive support cannot erase existing negative support; at best it creates B. A new run needs a new identity.',
  'semantic_claim':'Computed requests are obligations, not assertions or proof certificates.',
  'certifies_current_v0_4':False,'world_truth_established':False}
 if not engine.verify_completion_report(completion,target): raise Rejected('method residual became stale')
 return result


def concept_map(profile):
 engine=profile['engine'];version=engine.ledger.version
 rows=[{'id':key,'node':node_data(node),'label_ar':profile['metadata']['node_labels_ar'][key],
  'fde':engine.evaluate(node).value.name,'implemented':True,
  'open_bridge':key.startswith('linked:') and key.split(':',1)[1] in
   ('full_runtime_refinement','general_arabic_applicability','world_truth')}
  for key,node in profile['nodes'].items()]
 relations=[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
  'license':r.witness_id,'fde':engine.evaluate_relation(r.id).value.name,
  'meaning':'AUTHORED_CONDITIONAL_AUDIT_TRANSITION'} for r in engine.rules.values()]
 result={'schema':'nabt.method-audit.concept-map.v1','profile_id':PROFILE_ID,
  'ledger_version':version,'nodes':rows,'relations':relations,'workplan':_workplan(profile),
  'audited_artifact_version':'0.3','certifies_current_v0_4':False,
  'source_evidence_manifest':profile['metadata']['manifest_path'],
  'source_snapshot':profile['metadata']['audited_snapshot_sha256'],
  'historical_run_id':profile['metadata']['historical_run_id'],
  'interpretation_note':'Kernel proof, bounded observation, historical run outcome, and unrestricted runtime truth are separate claims. No plan-to-truth edge exists.',
  'world_truth_established':False,'whole_runtime_refinement_proved':False}
 if engine.ledger.version!=version: raise Rejected('method concept map became stale')
 return result
