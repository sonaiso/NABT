"""After-freeze challenge. Old native baseline optional to regenerate from NABT."""
import argparse
import json
import numpy as np
from hashlib import sha256

import reader
import joint
from tape import bare,terms
from experiment import primitive, write, fields


def export():
    from tools.lexical_training import awamil_occurrence_model as old
    from tools.grammar_catalog import awamil_occurrence as owner
    raw = (old.ROOT/old.PATH).read_bytes()
    assert sha256(raw).hexdigest()==old.MODEL_SHA
    fitted = old.decode(raw)
    def replay(t):
        res = old.predict(t,fitted)
        return {k:res[k] for k in joint.KEYS}
    prospective=reader.read('prospective.json')
    extra={'input':sha256((reader.D/'prospective.json').read_bytes()).hexdigest()}
    for k,f in [('written',str),('bare',bare)]:
        outputs = [replay(f(r['text'])) for r in prospective]
        extra[k] = {'predictions':outputs,'correct':fields(prospective,outputs)}
    write('prospective_native.json',extra)
    result = {kind:[dict(native=replay(t),authored=owner.read(t)[1]) for t in texts] for kind,texts in variants().items()}
    write('challenge_native.json',dict(weights=old.MODEL_SHA,
              inputs=sha256((reader.D/'blind.json').read_bytes()).hexdigest(),results=result))


def variants():
    fresh = reader.read('blind.json')
    return {kind:[f(r['text']) for r in fresh] for kind,f in [('written',str),('bare',bare)]}


def run():
    extra = reader.read('prospective_native.json')
    assert extra['input']==sha256((reader.D/'prospective.json').read_bytes()).hexdigest()
    for k in ['written','bare']:
        assert extra[k]['correct']==fields(reader.read('prospective.json'),extra[k]['predictions'])
    ref = reader.read('challenge_native.json')
    assert ref['inputs']==sha256((reader.D/'blind.json').read_bytes()).hexdigest()
    pack = reader.read('stimuli.json')
    assert ref['weights']==pack['model_sha']
    fresh = reader.read('blind.json')
    banned = {primitive(r['text']) for part in pack['data'].values() for r in part}
    seen = {primitive(r['text']) for r in fresh}
    assert not (seen & banned) and len(seen)==len(fresh)
    labels = pack['classes']
    possible = [all(r[k] in vs for k,vs in labels.items()) for r in fresh]
    catalog = reader.read('coupling.json')
    allowed = [any(all(r[k]==p[k] for k in labels) for p in catalog) for r in fresh]
    output = {'total':len(fresh),'within_heads':sum(possible),'within_training_tuples':sum(allowed),
              'variants':{}, 'cases':[]}
    for kind,texts in variants().items():
        rows = joint.project(texts)
        old = [r['native'] for r in ref['results'][kind]]
        new = [r['independent'] for r in rows]
        post = [r['reranked'] or dict.fromkeys(labels) for r in rows]
        result = {'native':fields(fresh,old),'independent':fields(fresh,new),
                  'coupled':fields(fresh,post),'within_heads_coupled':fields(
                       [r for r,b in zip(fresh,possible) if b],[r for r,b in zip(post,possible) if b])}
        output['variants'][kind]=result
        for t,r,p,q,b,g in zip(texts,fresh,new,post,possible,allowed):
            output['cases'].append(dict(text=t,kind=kind,gold=[r[k] for k in joint.KEYS],
                        independent=[p[k] for k in joint.KEYS],coupled=[q[k] for k in joint.KEYS],
                        within_heads=b,within_training_tuples=g))
    write('challenge_results.json',output)
    print({k:v for k,v in output.items() if k!='cases'})


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--native',action='store_true')
    if parser.parse_args().native:
        export()
    run()
