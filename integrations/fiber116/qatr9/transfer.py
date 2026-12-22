"""The first challenge became exposed. Only 'extra' remains a transfer check for revision 2."""
from adjudicate import profile,judgment,D,digest
from evaluate import metrics,get
from revision import revised
import json
def test():
    if digest((D/'extra.json').read_bytes())!='bbffcdb4fe5970e7016127943352e557109688f44be9419925365d9c279d5fa4': raise ValueError('changed panel')
    old={r['base'] for k in ['train','diagnosis','holdout'] for r in get(k)}
    assert not old.intersection(r['base'] for r in get('extra'))
    scores={}
    for key in ('holdout','extra'):
        records=[]
        for r in get(key):
            t=r['base']
            m=revised(t)
            if m['operator'] is not None:assert m['k']==r['k']
            records.append(dict(id=r['id'],gold=r['op'],predictions={'original':profile(t)['operator'],'revision':m['operator']},reason=m['reason']))
        scores[key]=dict(original=metrics(records,'original'),revision=metrics(records,'revision'),records=records)
    return scores
if __name__=='__main__':
    out=test(); f=D/'transfer.json'
    if f.exists():assert get('transfer')==out
    else:f.write_text(json.dumps(out,indent=1)+'\n')
    for k,v in out.items():
        print(k,v['revision'])
        print([r for r in v['records'] if (r['predictions']['revision'] or 'DEFER')!=r['gold']])
