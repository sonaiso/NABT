"""Export a replay slice from the pinned NABT checkout. No target reader in inference."""
import json
from pathlib import Path
from hashlib import sha256
import numpy as np

from tools.grammar_catalog import awamil_occurrence as rules
from tools.grammar_catalog.operations import ROOT, exact_terms
from tools.grammar_catalog.fiber116_open import encode, decode
from tools.lexical_training import awamil_occurrence_model as old
from tools.lexical_training.train_awamil_occurrence import rows, blank, fingerprint, token_index
import tape

D = Path(__file__).resolve().parent


def main():
    model = (ROOT / old.PATH).read_bytes()
    assert sha256(model).hexdigest() == old.MODEL_SHA
    classes, params = old.decode(model)
    bank = json.loads((D/'schemas.json').read_bytes())
    tr = rows('train')
    tr += [blank('«'+r['text']+'»') for r in tr[::3]]
    assert fingerprint(tr) == '75ab8d3f4a8b4568cf6fbe70071810d8492ee6e82f0a1371820b76c093831709'
    data = {'train':tr, 'lexical':rows('heldout'), 'event':rows('event'), 'fresh':[]}
    for s in bank.values():
        t = s['example']
        tt = exact_terms(t)
        data['fresh'].append(dict(text=t, factor=s['id'], relation=s['relation'],
                                  governor=token_index(tt,s['cue_utf8']),
                                  dependent=token_index(tt,s['target_utf8'])))
    data['raw'] = [dict(r,text=tape.bare(r['text'])) for r in data['fresh']]
    data['quoted'] = [blank('«'+r['text']+'»') for r in data['fresh']]
    # One occurrence reading per item. A second reading must be retained separately.
    allrows = sum(data.values(), [])
    stimuli = [r['text'] for r in allrows]
    for t in stimuli + [r['text'] for r in json.loads((D/'speech.json').read_bytes())]:
        assert tape.encode(t) == encode(t) and decode(encode(t)) == t
        assert tape.terms(t) == [(a['surface'], a['utf8_span']) for a in exact_terms(t)]
    x = np.zeros((len(stimuli), old.WIDTH))
    ref, matches = [], []
    for i,t in enumerate(stimuli):
        for col,val in old.observed(t)[1].items():
            x[i,col] = val
        out = old.predict(t,(classes,params))
        ref.append([classes[k].index(out[k]) for k in classes])
        if i >= len(tr):
            found, status = rules.read(t)
            matches.append([[r['factor'],r['relation']] for r in found])
    packet = dict(model_sha=old.MODEL_SHA, train_sha=fingerprint(tr), classes=classes,
                  data=data, authored=matches)
    raw = json.dumps(packet,ensure_ascii=False,separators=(',',':')).encode()
    (D/'stimuli.json').write_bytes(raw+b'\n')
    np.savez_compressed(D/'observed.npz', x=x, digest=sha256(raw).hexdigest(),
                        reference=np.array(ref,dtype='uint8'), **params)
    print({k:len(v) for k,v in data.items()}, {k:len(v) for k,v in classes.items()})


if __name__ == '__main__':
    main()
