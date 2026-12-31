"""Typed, attachment-scoped goal operations over existing FDE receipts."""
from dataclasses import dataclass
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
from nabt.errors import NabtError,resource_limit
from .fde import receipt_data, Ref, And
ROOT=Path(__file__).resolve().parents[3]
SOURCE_ROOT=ROOT/'evidence/fde_goals_v1/source'
MANIFEST_SHA256='8523f94422c485af99e69997326255ec1eeb10945defdff2cb0911d5e856e6e4'
DEFINITIONS='goals.slge.definitions.v1'
LAYERS='goals.slge.layers.v1'
PROFILE_IDS=(DEFINITIONS,LAYERS)
OP_SCHEMA='nabt.slge.goal-operation.v1'
MAX_GOALS=21
OPERATIONS=('snapshot','complete','frontier')
LAYER_DEPS={'form1':[[]],'form2':[[]],'abstract':[[]],
 'read1':[['form1','abstract']],'read2':[['form2','abstract']],
 'said1':[['read1']],'said2':[['read2']],'fact1':[['said1']],
 'fact2':[['said2']],'implied':[['said1','said2']],
 'verified':[[],['fact1','fact2','implied']]}


def _read(name):
 p=SOURCE_ROOT/name
 if SOURCE_ROOT.is_symlink() or p.is_symlink() or not p.resolve().is_relative_to(SOURCE_ROOT.resolve()):
  raise NabtError('SOURCE_BINDING','Fixed source path escaped')
 return p.read_bytes()


def source_catalog():
 raw=_read('manifest.json')
 if sha256(raw).hexdigest()!=MANIFEST_SHA256:raise NabtError('SOURCE_BINDING','Fixed manifest changed')
 manifest=json.loads(raw);html=_read('SLGE_Matrices_AR.html');store=_read('store.json')
 if (sha256(html).hexdigest()!=manifest['raw_html_sha256'] or sha256(store).hexdigest()!=manifest['store_sha256'] or
  html[manifest['store_start_byte']:manifest['store_end_byte']]!=store):
  raise NabtError('SOURCE_BINDING','Uploaded source bytes or exact embedded store changed')
 data=json.loads(store)
 if len(data['defs'])!=10 or len(data['formula'])!=11:raise NabtError('SOURCE_BINDING','Attachment goal coverage changed')
 return {'manifest':manifest,'data':data}


def profile_definition(profile_id):
 if type(profile_id) is not str or profile_id not in PROFILE_IDS:raise NabtError('UNKNOWN_PROFILE','Unknown installed goal profile')
 source=source_catalog();data=source['data']
 if profile_id==DEFINITIONS:
  families={key:deepcopy(row['support']) for key,row in data['defs'].items()}
  labels={key:row['name'] for key,row in data['defs'].items()}
  dependencies={key:[list(row['parents'])] for key,row in data['defs'].items()};default='PL'
 else:
  families=deepcopy(data['formula']);labels={key:data['labels'][key] for key in families}
  dependencies=deepcopy(LAYER_DEPS);default='verified'
 return {'profile_id':profile_id,'source':source['manifest'],'families':families,'labels':labels,
  'dependency_alternatives':dependencies,'default_target':default,
  'scope':profile_id+':'+source['manifest']['store_sha256'],
  'source_rows':deepcopy(data['defs'] if profile_id==DEFINITIONS else data['stages'])}


def contract(profile_id):
 definition=profile_definition(profile_id);source=definition['source']
 return {'schema':'nabt.slge.operational-contract.v1','profile_id':profile_id,
  'source_id':source['source_id'],'source_version':source['version'],'frame':definition['scope'],
  'target_ids':list(definition['families']),'operations':list(OPERATIONS),
  'inputs':'Exact installed targets and current FDE ledger; no caller code or grants',
  'outputs':['four_valued_goal_states','version_bound_supports','minimal_missing_sets','dependency_frontier'],
  'errors':['UNKNOWN_PROFILE','UNKNOWN_GOAL','CROSS_SCOPE','INVALID_GOAL_OPERATION','SOURCE_BINDING','RESOURCE_LIMIT'],
  'resource_bounds':{'selected_goals':MAX_GOALS,'owner_events':32,'initial_witnesses':64,'engine_proof_budget':10000,
   'ntp_cpu_seconds':120,'ntp_wall_seconds':180,'ntp_max_result_bytes':8388608},
  'rule_phases':{'formation':'Uploaded DNF is a conditional authored model',
   'adoption':'Installed profile license, not proof of historical external adoption',
   'application':'Exact source/frame/version and approved premise revisions in this ledger',
   'revision':'Withdraw/restore/current-revision review; old references do not revive'},
  'authority':'ATTACHMENT_CONDITIONAL_MODEL_NOT_WORLD_TRUTH','whole_runtime_refinement_proved':False}


@dataclass(frozen=True)
class GoalOperation:
 profile:str
 source_id:str
 source_version:str
 frame:str
 operation:str
 targets:tuple[str,...]


def validate_selection(profile_id,target_ids):
 definition=profile_definition(profile_id)
 if type(target_ids) not in (list,tuple) or not target_ids or any(type(x) is not str for x in target_ids):
  raise NabtError('INVALID_GOAL_OPERATION','A nonempty exact target list is required')
 if len(target_ids)>MAX_GOALS:raise resource_limit('Goal selection budget exceeded',maximum=MAX_GOALS)
 if len(set(target_ids))!=len(target_ids):raise NabtError('INVALID_GOAL_OPERATION','Duplicate target')
 if any(x not in definition['families'] for x in target_ids):raise NabtError('UNKNOWN_GOAL','Target is outside fixed profile')
 return tuple(target_ids)


def validate_operation(request):
 fields={'schema','profile','source_id','source_version','frame','operation','targets'}
 if type(request) is not dict or set(request)!=fields or request['schema']!=OP_SCHEMA:
  raise NabtError('INVALID_GOAL_OPERATION','Exact versioned goal operation required')
 spec=contract(request['profile'])
 if any(request[key]!=spec[key] for key in ('source_id','source_version','frame')):
  raise NabtError('CROSS_SCOPE','Source/version/frame mismatch')
 if type(request['operation']) is not str or request['operation'] not in OPERATIONS:
  raise NabtError('INVALID_GOAL_OPERATION','Unknown installed operation')
 return GoalOperation(request['profile'],request['source_id'],request['source_version'],request['frame'],
  request['operation'],validate_selection(request['profile'],request['targets']))


def goal_done(profile,target_id,receipt=None):
 metadata=profile['metadata'];definition=profile_definition(metadata['profile_id'])
 if target_id not in definition['families']:raise NabtError('UNKNOWN_GOAL','Unknown goal')
 engine=profile['engine'];node=profile['nodes'][target_id]
 if node.scope!=definition['scope']:raise NabtError('CROSS_SCOPE','Goal node belongs to another frame')
 current=engine.evaluate(node);receipt=current if receipt is None else receipt
 if receipt!=current or not engine.verify_receipt(receipt) or receipt.value.name!='T':return False
 from .verified_kernel import goal_complete
 plans=[[(value.t,value.f) for parent in plan
         for value in [engine.evaluate(profile['nodes'][parent]).value]]
        for plan in definition['dependency_alternatives'][target_id]]
 return goal_complete((receipt.value.t,receipt.value.f),plans,
                      receipt==current,engine.verify_receipt(receipt))


def cumulative_goals(profile,targets=None):
 metadata=profile['metadata'];definition=profile_definition(metadata['profile_id'])
 selected=tuple(definition['families']) if targets is None else validate_selection(metadata['profile_id'],targets)
 engine=profile['engine'];version=engine.ledger.version;rows={}
 for key in definition['families']:
  node=profile['nodes'][key]
  if node.scope!=definition['scope']:raise NabtError('CROSS_SCOPE','Goal node belongs to another frame')
  receipt=engine.evaluate(node);completion=engine.completion_report(node)
  rows[key]={'id':key,'label_ar':definition['labels'][key],'fde':receipt.value.name,
   'positive_supported':receipt.value.t,'clean':receipt.value.name=='T','done':goal_done(profile,key,receipt),
   'receipt':receipt_data(receipt),'dependencies':sorted({p for plan in definition['dependency_alternatives'][key] for p in plan}),
   'dependency_alternatives':definition['dependency_alternatives'][key],
   'completion':completion,'minimum_cardinality':completion['minimum_cardinality']}
 closure=set(selected)
 for _ in range(MAX_GOALS):
  expanded=closure|{p for key in closure for plan in definition['dependency_alternatives'][key] for p in plan}
  if expanded==closure:break
  closure=expanded
 active={key for key in selected if not rows[key]['done']}
 for _ in range(MAX_GOALS):
  expanded=active|{p for key in active for plan in definition['dependency_alternatives'][key] for p in plan if not rows[p]['done']}
  if expanded==active:break
  active=expanded
 frontier=[key for key in definition['families'] if key in active and not rows[key]['done'] and
  any(all(rows[p]['clean'] for p in plan) for plan in definition['dependency_alternatives'][key])]
 result={'schema':'nabt.slge.cumulative-goals.v1','profile_id':metadata['profile_id'],
  'ledger_version':version,'law_commitment':engine.law_commitment,'frame':definition['scope'],
  'selected_goals':list(selected),'structural_dependency_union':[k for k in definition['families'] if k in closure],
  'structural_union_is_not_mandatory_plan':True,'goals':rows,'frontier':frontier,
  'optional_structural_gaps':[key for key in definition['families'] if key in closure and key not in active and not rows[key]['done']],
  'positive_goals':[k for k,r in rows.items() if r['positive_supported']],
  'clean_goals':[k for k,r in rows.items() if r['clean']],
  'completed_goals':[k for k,r in rows.items() if r['done']],
  'requested_goals_done':all(rows[k]['done'] for k in selected),
  'support_paths':{k:r['receipt']['positive_supports'] for k,r in rows.items()},
  'negative_support_paths':{k:r['receipt']['negative_supports'] for k,r in rows.items()},
  'contract':contract(metadata['profile_id']),
  'monotonicity':'Positive support is monotone under additions; clean T may become B; withdrawal may remove support.',
  'world_truth_established':False}
 joint=Ref(profile['nodes'][selected[0]])
 for key in selected[1:]:joint=And(joint,profile['nodes'][key])
 result['joint_completion']=engine.completion_report(joint)
 result['joint_completion_scope']='Positive support for the selected conjunction; shared witnesses counted once, conflicts still require review.'
 if engine.ledger.version!=version:raise NabtError('INVALID_GOAL_OPERATION','Ledger changed during goal snapshot')
 return result


def dependency_frontier(profile):return cumulative_goals(profile)['frontier']
def goals_snapshot(profile):return cumulative_goals(profile)


def operate(profile,request):
 operation=validate_operation(request)
 if profile['metadata']['profile_id']!=operation.profile or profile['metadata']['scope']!=operation.frame:
  raise NabtError('CROSS_SCOPE','Profile and typed operation frames differ')
 result=cumulative_goals(profile,operation.targets)
 if operation.operation=='frontier':return {'schema':'nabt.slge.goal-frontier.v1','frame':result['frame'],'ledger_version':result['ledger_version'],'frontier':result['frontier']}
 if operation.operation=='complete':return {'schema':'nabt.slge.goal-completions.v1','frame':result['frame'],'ledger_version':result['ledger_version'],'completions':{k:result['goals'][k]['completion'] for k in operation.targets},'joint_completion':result['joint_completion']}
 return result
