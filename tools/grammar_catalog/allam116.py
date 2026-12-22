"""NTP side of the optional, source-bound ALLaM inference contract."""
from hashlib import sha256
import json
import os
import re
import subprocess
import sys

from tools.evidence_lifecycle_v1 import strict_loads
from . import thought116, thought_lexicon, fiber116_open, fiber116
from .operations import ROOT

HERE = ROOT/'integrations/fiber116'
LABELS = frozenset(thought_lexicon.CUE_TYPES.values())


def requested(request):
    p = request['payload']
    if request['route']=='relations.analyze' and 'allam' in p.get('thought116',{}):
        raise ValueError('Use the NTP envelope for full neural inference')
    return (request['route']=='ntp' and p['operation']=='relations.analyze'
            and p['input'].get('thought116',{}).get('allam') is True)


def check_spans(text, spans):
    if type(spans) is not list or len(spans)>320:
        raise ValueError('Invalid proposal list')
    raw = text.encode()
    ends = {len(text[:m.end()].encode()) for m in re.finditer(r'\S+',text)}
    starts = {len(text[:m.start()].encode()) for m in re.finditer(r'\S+',text)}
    previous = 0
    for s in spans:
        if type(s) is not dict or set(s)!={'label','start','end','surface'}:
            raise ValueError('Invalid proposal')
        a,b = s['start'],s['end']
        if (type(a) is not int or type(b) is not int or not previous<=a<b
                or a not in starts or b not in ends or type(s['surface']) is not str
                or s['surface'].encode()!=raw[a:b] or type(s['label']) is not str
                or s['label'] not in LABELS):
            raise ValueError('Proposal does not name a whole source span')
        previous = b


def project(text,graph,spans):
    """Intersect suggestions with currently supported term, scope and reading nodes."""
    check_spans(text,spans)
    if (graph['source_sha256']!=sha256(text.encode()).hexdigest()
            or fiber116_open.decode(graph['tape'])!=text):
        raise ValueError('Neural source mismatch')
    hits = {(s['label'],s['start'],s['end']):i for i,s in enumerate(spans)}
    nodes = graph['nodes']
    def live(k):
        return nodes.get(k,{}).get('status')=='PASS'
    def supports(root, term):
        # A residual term of a rejected reason never supported a predication.
        return root==term or any(supports(c,term) for c in nodes[root]['children'])
    grounds, matches = [],[]
    for row in graph['statements']:
        j = row['judgment']
        if j not in graph['active_judgments'] or not live(j) or not live(row['node']):
            continue
        scope = row['scope']
        if nodes[j]['data']['scope']!=scope:
            raise ValueError('Unbound judgment')
        for i in range(row['first'],row['last']+1):
            term = graph['terms'][i-1]
            if not live(f's{i}'):
                continue
            kind = nodes[f'c{i}']['data']['kind']
            label = thought_lexicon.CUE_TYPES.get(kind)
            key = (label,*term['utf8_span'])
            if key not in hits:
                continue
            why = row['motive']
            role = f'c{i}'
            if why and nodes[why]['data']['cue']==i:
                data = nodes[why]['data']
                if not (live(why) and data['scope']==scope and data['kind']==kind==label):
                    continue
                grounds.append(dict(judgment=j,motive=why,cue=i,surface=term['surface'],
                                    kind=kind,utf8_span=term['utf8_span'],scope=scope))
                role = why
            elif label=='clarification':
                if not row['second'] or not live(row['second']):
                    continue
                role = row['second']
            elif label=='negation':
                if row['polarity']!='negated':
                    continue
                role = row['node']
            elif not supports(row['node'],f's{i}'):
                continue
            matches.append(dict(proposal=hits[key],term=i,scope=scope,node=role,
                                predication=row['node'],judgment=j))
    return dict(links=matches,grounds=grounds,authority='NONE',world_truth=None,
                actual_motive=None,action=None,exhaustive=False)


def bind(text,graph,spans):
    return project(text,graph,spans)['grounds']


def infer(text):
    # A fresh process on every gateway replay. No shell, caller paths, or stored answers.
    env = dict(os.environ, OMP_NUM_THREADS='3', OPENBLAS_NUM_THREADS='1', MALLOC_ARENA_MAX='2')
    if not env.get('NABT_ALLAM_MODEL') or not env.get('NABT_ALLAM_BUNDLE'):
        raise ValueError('ALLaM local checkpoint or bundle not installed')
    try:
        r = subprocess.run([sys.executable,'-B',str(HERE/'serve_one.py')],cwd=ROOT,env=env,
                           input=json.dumps(text,ensure_ascii=False).encode(),timeout=900,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    except subprocess.TimeoutExpired as err:
        raise TimeoutError('ALLaM runtime budget exceeded') from err
    except (subprocess.SubprocessError,OSError) as err:
        raise ValueError('ALLaM inference failed or exceeded budget') from err
    return strict_loads(r.stdout,maximum_bytes=131072)


def validate_report(report,graph):
    mode = os.environ.get('NABT_ALLAM_PROFILE','base')
    names = {'profile','blocks','parameters','vocabulary','step','probe','patch_sections',
             'model','language','head','source_sha256','proposals'}
    if mode not in ('base','candidate') or type(report) is not dict or set(report)!=names:
        raise ValueError('Malformed ALLaM receipt')
    meta = json.loads((HERE/'needs_run/metrics.json').read_bytes())
    step,probe = None,meta['adapter_sha256']
    if mode=='base':
        head = fiber116._ledger()['model']['weights_sha256']
        if json.loads((HERE/'rows.json').read_bytes())['sha256'] != head:
            raise ValueError('Installed ALLaM projection mismatch')
    else:
        pins = json.loads((HERE/'serving_run/pins.json').read_bytes())
        step,probe = pins['step'],pins['probe']
        head = json.loads((HERE/'serving_run/cell_scores.json').read_bytes())['new']['sha256']
    lm = report['language']
    if (type(lm) is not dict or set(lm)!={'nll_micro','targets','next_piece'}
            or not all(type(i) is int for i in lm.values()) or lm['nll_micro']<0
            or not 0<lm['targets']<=319 or not 0<=lm['next_piece']<64000):
        raise ValueError('Invalid vocabulary response')
    expected = dict(profile=mode,blocks=32,parameters=7000559616,vocabulary=64000,
                    patch_sections=322 if mode=='candidate' else 0,model=meta['model_files'],
                    step=step,probe=probe,head=head,source_sha256=graph['source_sha256'])
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in expected.items()):
        raise ValueError('Missing or stale ALLaM computation')


def attach(request,execution):
    if not requested(request) or execution['execution_status']!='EXECUTED':
        return
    p = request['payload']['input']
    graph = execution['owner_result']['owner_result']['thought116']
    text = fiber116_open.decode(graph['tape'])
    if (text!=p['text'] or graph['source_id']!=p.get('source_id','input')
            or graph['withdrawn']!=sorted(p['thought116'].get('withdraw',[]))):
        raise ValueError('ALLaM requires the original scoped reading')
    report = infer(text)
    validate_report(report,graph)
    graph['neural'] = dict(schema='nabt.allam-grounding.v1',run=report,
                           **project(text,graph,report['proposals']))
