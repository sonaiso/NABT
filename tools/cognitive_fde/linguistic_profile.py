"""Installed, occurrence-bound linguistic profiles over the existing use owner.

The Arabic clauses are authored demonstrations. Designation reports come from
NABT's pinned source inventory; usage comes from its existing bounded reader
and native checker. No formula supplies actual mental intent or world truth.
"""
from __future__ import annotations
from copy import deepcopy
from hashlib import sha256
import json

from nabt.cognitive_fde.core import Atom, Ledger, Node, ReviewPolicy, Stage, node_data, Rejected
from nabt.cognitive_fde.fde import FDEEngine, FDERule, Ref, Not, And, Or, formula_data
from tools.linguistic_truth.sources import build_inventory, INVENTORY_SHA256
from tools.linguistic_truth.runtime import acquire

SCHEMA = 'nabt.computed-linguistic-profile.v1'
LAW_SOURCE = 'installed:nabt:computed-linguistic-profile.v1'
LAW_REVIEWER = 'installed:linguistic-contract-review'
FACT_REVIEWER = 'installed:source-owner-replay'
PROFILE_DEFINITIONS = {
    'linguistic.asad.literal.v1': {
        'text': 'أعني بالأسد الحيوان المفترس.', 'expression': 'الأسد',
        'designations': ('asad_animal',), 'relation': 'asad_animal_to_brave',
        'target': 'literal_use'},
    'linguistic.asad.figurative.v1': {
        'text': 'أعني بالأسد الرجل الشجاع لا الحيوان المفترس.', 'expression': 'الأسد',
        'designations': ('asad_animal',), 'relation': 'asad_animal_to_brave',
        'target': 'figurative_use'},
    'linguistic.asad.conflict.v1': {
        'text': 'أعني بالأسد الحيوان المفترس ولا أعني به الحيوان المفترس.',
        'expression': 'الأسد', 'designations': ('asad_animal',),
        'relation': 'asad_animal_to_brave', 'target': 'literal_use'},
    'linguistic.qur.ambiguous.v1': {
        'text': 'القرء', 'expression': 'القرء',
        'designations': ('qur_tuhr', 'qur_hayd'), 'relation': None,
        'target': 'classification_supported'},
}


def _digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,
                             separators=(',',':'),allow_nan=False).encode()).hexdigest()


def profile_ids(): return tuple(PROFILE_DEFINITIONS)


def _conjoin(*items):
    result = Ref(items[0]) if isinstance(items[0],Node) else items[0]
    for item in items[1:]: result = And(result,item)
    return result


def build_profile(profile_id):
    if type(profile_id) is not str or profile_id not in PROFILE_DEFINITIONS:
        raise Rejected('unknown installed linguistic profile')
    definition=deepcopy(PROFILE_DEFINITIONS[profile_id])
    inventory=build_inventory()
    sources={row['designation_id']:row for row in inventory['designations']}
    relations={row['relation_id']:row for row in inventory['relations']}
    source_id='fde-profile:'+profile_id
    report=acquire(definition['text'],profile_id='linguistic',source_id=source_id,
                   subject='authored-speaker',time='unspecified',context=profile_id)
    if report.get('source',{}).get('raw_text')!=definition['text']:
        raise Rejected('existing linguistic owner did not preserve source')
    occurrences=[o for o in report.get('occurrences',()) if o['expression']==definition['expression']]
    if len(occurrences)!=1: raise Rejected('profile requires one exact installed occurrence')
    occurrence=occurrences[0]
    scope=profile_id+':'+report['source']['sha256']
    nodes={}; facts={}; witnesses={}; rules=[]; labels={}
    def make(key,stage,predicate,label,args=()):
        node=Node(stage,Atom(predicate,(occurrence['occurrence_id'],)+tuple(args)),scope)
        nodes[key]=node; labels[key]=label
        return node
    def fact(key,predicate,label,args=()):
        node=make(key,Stage.INPUT,predicate,label,args); facts[key]=node
        return node
    def witness(key,node,binding,source):
        witnesses[key]={'node':node,'source':source,'source_revision':1,
                        'reviewer':FACT_REVIEWER,'source_binding':binding}
    surface=fact('surface','source_occurrence_identified','وقوع اللفظ المربوط ببايتات المصدر')
    convention=fact('convention','conversation_convention','اصطلاح التخاطب المعلن',('linguistic',))
    witness('surface',surface,{'kind':'source_occurrence','source':report['source'],
                               'span':occurrence['span'],'occurrence_id':occurrence['occurrence_id']},source_id)
    witness('convention',convention,{'kind':'explicit_profile_assumption','profile':'linguistic',
                                    'scope':scope,'authority':'INSTALLED_CONTEXT_ASSUMPTION'},LAW_SOURCE)
    relation_node=None
    if definition['relation']:
        relation=relations[definition['relation']]
        relation_node=fact('relation','figurative_relation_attested','علاقة المجاز المروية في المصدر',(relation['relation_id'],))
        witness('relation',relation_node,{'kind':'source_relation_report','inventory_sha256':INVENTORY_SHA256,
                                         'record':relation},'inventory:'+INVENTORY_SHA256)
    candidate_rows=[]
    for designation_id in definition['designations']:
        designation=sources[designation_id]
        designation_key='designation' if len(definition['designations'])==1 else 'designation_'+designation_id.split('_',1)[1]
        designation_node=fact(designation_key,'designation_attested','تقرير الوضع: '+designation['gloss'],(designation['sense_id'],))
        witness(designation_key,designation_node,{'kind':'source_designation_report','inventory_sha256':INVENTORY_SHA256,
                                                'record':designation},'inventory:'+INVENTORY_SHA256)
        candidate_rows.append({'sense':designation['sense_id'],'gloss':designation['gloss'],
                               'kind':'literal','designation':designation_node,'designation_id':designation_id})
        if definition['relation']:
            relation=relations[definition['relation']]
            candidate_rows.append({'sense':relation['target_sense_id'],'gloss':relation['target_gloss'],
                                   'kind':'figurative','designation':designation_node,'designation_id':designation_id})
    usage_nodes={}
    for candidate in candidate_rows:
        sense=candidate['sense']
        usage_nodes[sense]=fact('use:'+sense,'declared_use','استعمال معلن: '+candidate['gloss'],(sense,))
    for premise in report.get('acquired_premises',()):
        if premise.get('kind')!='intended_use' or premise.get('occurrence_id')!=occurrence['occurrence_id']:
            continue
        sense=premise['sense_id']
        if sense not in usage_nodes: continue
        node=usage_nodes[sense] if premise['positive'] else usage_nodes[sense].opposite()
        if sense=='asad_animal': key='usage_original' if premise['positive'] else 'exclusion_original'
        elif sense=='asad_brave': key='usage_other' if premise['positive'] else 'exclusion_other'
        else: key=('usage_' if premise['positive'] else 'exclusion_')+sense.split('_',1)[1]
        witness(key,node,{'kind':'native_checked_usage','source':report['source'],
                         'occurrence_id':occurrence['occurrence_id'],'premise':premise,
                         'reader_law':report['law_id'],'native_checked':report['native_checked'],
                         'native_request_sha256':_digest(occurrence.get('native_request')),
                         'native_result_sha256':_digest(occurrence.get('native_result'))},source_id)
    def rule(key,condition,output):
        rules.append(FDERule(key,condition,output,'law:'+key))
    interpretations=[]
    for candidate in candidate_rows:
        sense=candidate['sense']; prefix='sense:'+sense
        c=make('conceived:'+sense,Stage.CONCEPTION,'sense_conceived','تصور معنى '+candidate['gloss'],(sense,))
        c_inputs=[surface,convention,candidate['designation']]
        if candidate['kind']=='figurative': c_inputs.append(relation_node)
        rule(prefix+':conceive',_conjoin(*c_inputs),c)
        link=make('bound:'+sense,Stage.LINKING,'occurrence_sense_bound','ربط الوقوع بمعنى '+candidate['gloss'],(sense,))
        rule(prefix+':bind',And(c,usage_nodes[sense]),link)
        rule(prefix+':bind_negative',And(c,Not(usage_nodes[sense])),link.opposite())
        interpretation=make('interpreted:'+sense,Stage.INTERPRETATION,'use_classification','تفسير '+candidate['kind']+': '+candidate['gloss'],(sense,candidate['kind']))
        condition=Ref(link)
        if candidate['kind']=='figurative':
            condition=_conjoin(link,relation_node,Not(usage_nodes['asad_animal']))
        rule(prefix+':interpret',condition,interpretation)
        # Explicit denial of using this sense supports only denial of this
        # exact candidate. Missing conditions never supply negative evidence.
        rule(prefix+':interpret_negative',Not(link),interpretation.opposite())
        judgment=make('judgment:'+sense,Stage.JUDGMENT,'licensed_linguistic_use','حكم استعمال '+candidate['gloss'],(sense,candidate['kind']))
        rule(prefix+':judge',Ref(interpretation),judgment)
        rule(prefix+':judge_negative',Not(interpretation),judgment.opposite())
        interpretations.append(interpretation)
        if sense=='asad_animal': nodes['literal_use']=judgment; labels['literal_use']='الحقيقة اللغوية للمعنى الأصلي في هذا الوقوع'
        if sense=='asad_brave': nodes['figurative_use']=judgment; labels['figurative_use']='المجاز المرخص في هذا الوقوع'
    combined=make('classification_supported',Stage.JUDGMENT,'some_use_classification_supported','وجود تفسير لغوي مسند ضمن البدائل')
    expression=Ref(interpretations[0])
    for item in interpretations[1:]: expression=Or(expression,item)
    rule('classify:any',expression,combined)
    make('speaker_intent',Stage.JUDGMENT,'actual_mental_intent','القصد النفسي الفعلي: يحتاج جسرًا مستقلًا')
    make('world_truth',Stage.JUDGMENT,'external_world_truth','صدق القضية في الخارج: يحتاج شاهد واقع مستقلًا')
    grants={(LAW_SOURCE,'RULE',LAW_REVIEWER,scope)}
    grants.update((w['source'],'FACT',FACT_REVIEWER,scope) for w in witnesses.values())
    ledger=Ledger(ReviewPolicy(frozenset(grants)))
    for item in rules:
        ledger.submit(item.witness_id,kind='RULE',scope=scope,source=LAW_SOURCE,source_revision=1,rule_commitment=item.commitment)
        ledger.approve(item.witness_id,LAW_REVIEWER,1)
    engine=FDEEngine(ledger,rules)
    metadata={'schema':SCHEMA,'profile_id':profile_id,'scope':scope,
              'authorship':'BOUNDED_AUTHORED_ARABIC_DEMONSTRATION',
              'source':report['source'],'source_inventory_sha256':INVENTORY_SHA256,
              'existing_owner':'tools.linguistic_truth.runtime.acquire',
              'existing_owner_report':report,'occurrence':occurrence['occurrence_id'],
              'node_labels_ar':labels,'candidate_senses':[{'sense_id':r['sense'],'gloss':r['gloss'],'kind':r['kind']} for r in candidate_rows],
              'initial_fact_count':0,'rule_acceptance':'INSTALLED_REVIEWED_CONDITIONAL_PROFILE',
              'truth_boundaries':{'source_byte_identity':True,'bounded_explicit_use_only':True,
                                  'source_author_is_infallible':False,'actual_mental_intent_established':False,
                                  'world_truth_established':False,'all_arabic_complete':False,
                                  'occurrence_sense_general_bridge_proved':False},
              'reuse':{'formal_modules':['Nabt.LinguisticTruth','Nabt.LexicalDenotation','Nabt.SemanticInference','Nabt.SourceSemantics'],
                       'runtime_paths':['tools/linguistic_truth/runtime.py','tools/linguistic_truth/sources.py'],
                       'source_passage_ids':sorted({pid for r in candidate_rows for pid in sources[r['designation_id']]['passage_ids']}|
                                                  (set(relations[definition['relation']]['passage_ids']) if definition['relation'] else set()))}}
    return {'engine':engine,'nodes':nodes,'witnesses':witnesses,'metadata':metadata,'target':definition['target']}


def check_witness(profile,witness_id):
    """Replay fixed source and native usage checker before approving testimony."""
    try:
        current=build_profile(profile['metadata']['profile_id'])
        actual=profile['witnesses'][witness_id]
        expected=current['witnesses'][witness_id]
        if actual!=expected: return False
        binding=expected['source_binding']
        if binding['kind']=='native_checked_usage':
            if binding['native_checked'] is not True: return False
            owner=current['metadata']['existing_owner_report']
            if owner['native_checked'] is not True: return False
            premise=binding['premise']
            if premise not in owner['acquired_premises']: return False
            raw=owner['source']['raw_text'].encode()
            for key in ('cue_span','sense_span'):
                span=premise[key]
                chunk=raw[span['start_byte']:span['end_byte']]
                if chunk.decode()!=span['raw_text'] or sha256(chunk).hexdigest()!=span['sha256']:
                    return False
        return binding['kind'] in {'source_occurrence','explicit_profile_assumption',
                                   'source_designation_report','source_relation_report','native_checked_usage'}
    except (KeyError,TypeError,ValueError,OSError):
        return False


def describe_profile(profile):
    return {'metadata':deepcopy(profile['metadata']), 'target':profile['target'],
            'nodes':{k:node_data(v) for k,v in profile['nodes'].items()},
            'witnesses':{k:{**{x:y for x,y in v.items() if x!='node'},'node':node_data(v['node'])}
                         for k,v in profile['witnesses'].items()},
            'rules':[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
                      'license_witness':r.witness_id,'commitment':r.commitment}
                     for r in profile['engine'].rules.values()]}


def algebraic_residual(profile,target_key=None):
    target_key=target_key or profile['target']
    if target_key not in profile['nodes']: raise Rejected('unknown fixed linguistic target')
    engine=profile['engine']; target=profile['nodes'][target_key]
    completion=engine.completion_report(target)
    def augment(need):
        row=deepcopy(need)
        matches=[]
        for key,w in profile['witnesses'].items():
            if row['kind']=='FACT' and node_data(w['node'])==row.get('node'): matches.append(key)
        if row['kind']=='FACT':
            row['installed_witness_ids']=matches
            row['availability']='FIXED_WITNESS_REPLAY_REQUIRED' if matches else 'EXTERNAL_WITNESS_REQUIRED'
        return row
    terms=[{'and':[augment(n) for n in group]} for group in completion['all_inclusion_minimal']]
    result={'schema':'nabt.computed-linguistic-residual.v1','target_key':target_key,
            'ledger_version':engine.ledger.version,'law_commitment':engine.law_commitment,
            'equation':'positive_support(target) = OR_d AND_e available(e); current approved support is substituted',
            'residual_dnf':{'or':terms},'minimum_cardinality':completion['minimum_cardinality'],
            'status':completion['receipt']['value']['name'],'completion':completion,
            'algebraic_completion_kind':'MINIMAL_LICENSED_REQUIREMENT_RESIDUAL',
            'semantic_claim':'A residual is a hypothesis/request; computing it does not assert its missing facts.',
            'actual_mental_intent_established':False,'world_truth_established':False}
    if not engine.verify_completion_report(completion,target): raise Rejected('residual became stale')
    return result


def concept_map(profile):
    """Executable graph and explicitly open broader linguistic bridges."""
    engine=profile['engine']; version=engine.ledger.version
    rows=[]
    for key,node in profile['nodes'].items():
        value=engine.evaluate(node).value
        rows.append({'id':key,'node':node_data(node),'label_ar':profile['metadata']['node_labels_ar'][key],
                     'fde':value.name,'implemented':True,
                     'open_bridge':key in ('speaker_intent','world_truth')})
    relations=[{'id':r.id,'condition':formula_data(r.condition),'output':node_data(r.output),
                'license':r.witness_id,'fde':engine.evaluate_relation(r.id).value.name,
                'meaning':'LICENSED_TRANSITION_APPLICABILITY'} for r in engine.rules.values()]
    result={'schema':'nabt.computed-linguistic-concept-map.v1','profile_id':profile['metadata']['profile_id'],
            'ledger_version':version,'nodes':rows,'relations':relations,
            'broader_knowledge_layers':[
                {'id':'surface','label_ar':'الدال والوقوع وهوية المصدر','existing_owner':'source occurrence / A116','profile_coverage':'EXACT_RAW_BYTES_AND_EXISTING_TOKEN_OCCURRENCE'},
                {'id':'morphosyntax','label_ar':'الصرف والإعراب والإسناد','existing_owner':'classical_roles / inflection / governors','profile_coverage':'LINKED_EXISTING_CAPABILITY_NOT_REIMPLEMENTED_OR_CERTIFIED_HERE'},
                {'id':'designation','label_ar':'الوضع والمدلول والاصطلاح','existing_owner':'tools.linguistic_truth.sources','profile_coverage':'PINNED_FINITE_SOURCE_REPORTS'},
                {'id':'usage','label_ar':'الاستعمال والمعنى المصرح به','existing_owner':'tools.linguistic_truth.runtime.acquire','profile_coverage':'BOUNDED_EXPLICIT_ARABIC_CLAUSES_WITH_NATIVE_REPLAY'},
                {'id':'classification','label_ar':'الحقيقة اللغوية والمجاز','existing_owner':'Nabt.LinguisticTruth + FDE profile','profile_coverage':'CONDITIONAL_OCCURRENCE_LOCAL_CLASSIFICATION'},
                {'id':'mental_intent','label_ar':'قصد المتكلم النفسي','profile_coverage':'OPEN_NO_LICENSED_BRIDGE'},
                {'id':'world','label_ar':'صدق الخبر ووجود المسمى','profile_coverage':'OPEN_INDEPENDENT_WORLD_EVIDENCE_REQUIRED'}],
            'source_passage_ids':profile['metadata']['reuse']['source_passage_ids'],
            'interpretation_note':'Linguistic truth is use within convention; it is distinct from factual truth of a proposition.',
            'world_truth_established':False,'all_arabic_complete':False}
    if engine.ledger.version!=version: raise Rejected('concept map became stale')
    return result
