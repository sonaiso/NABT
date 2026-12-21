"""Generate two text-free review sheets or measure disagreement; never grants authority."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

META = ['key','source','sent_id','sha256_text','start_utf8','end_utf8']
FIELDS = ['usage','possible','agent_type','notes']
CHOICES = {
    'usage': {'goal','state','cause','other','uncertain'},
    'possible': {'organic','survival','kin','reverence','other','unknown','na'},
    'agent_type': {'person','group','institution','nonhuman','unspecified','na'},
}


def inventory(path):
    audit = json.loads(path.read_bytes())
    result = {}
    for source,report in audit['samples'].items():
        for occ in report['occurrences']:
            a,b,_ = occ['range']
            meta = [source,occ['id'],occ['sha256'],str(a),str(b)]
            code = sha256('|'.join(meta).encode()).hexdigest()[:16]
            if code in result:
                raise ValueError('duplicate ID')
            result[code] = dict(zip(META,[code]+meta,strict=True))
    return result


def sheet(rows,path,seed):
    with path.open('x',encoding='utf-8-sig',newline='') as fd:
        writer = csv.DictWriter(fd,fieldnames=META+FIELDS)
        writer.writeheader()
        for code in sorted(rows,key=lambda x:sha256((seed+x).encode()).digest()):
            writer.writerow(rows[code])


def load(rows,path):
    result = {}
    with path.open(encoding='utf-8-sig',newline='') as fd:
        reader = csv.DictReader(fd)
        if reader.fieldnames != META+FIELDS:
            raise ValueError('unexpected headers')
        for row in reader:
            k = row['key']
            if k in result or {x:row[x] for x in META} != rows[k] or None in row:
                raise ValueError('changed identity')
            values = {}
            for name,choices in CHOICES.items():
                entries = row[name].split('|') if name=='possible' else [row[name]]
                if len(set(entries))!=len(entries) or not set(entries)<=choices:
                    raise ValueError('incomplete or invalid review')
                if name=='possible' and len(entries)>1 and set(entries)&{'na','unknown'}:
                    raise ValueError('unknown or na must stand alone')
                values[name] = '|'.join(sorted(entries))
            result[k] = values
    if result.keys()!=rows.keys():
        raise ValueError('missing reviews')
    return result


def compare(rows,a,b):
    left,right = load(rows,a),load(rows,b)
    n = len(rows)
    fields = {}
    for name in CHOICES:
        c = Counter(v[name] for v in left.values())
        d = Counter(v[name] for v in right.values())
        disagreements = [k for k in rows if left[k][name]!=right[k][name]]
        observed = 1-len(disagreements)/n
        expected = sum(c[x]*d[x] for x in c)/(n*n)
        fields[name]=dict(exact_agreement=observed,
                          kappa=(observed-expected)/(1-expected) if expected<1 else None,
                          disagreement_ids=disagreements)
    return dict(n=n,fields=fields,identity_verified=False,authority='NONE')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('audit',type=Path)
    p.add_argument('a',type=Path)
    p.add_argument('b',type=Path)
    p.add_argument('--compare',action='store_true')
    args = p.parse_args()
    rows = inventory(args.audit)
    if args.a.resolve()==args.b.resolve() or not rows:
        raise ValueError('two paths and nonempty audit required')
    if args.compare:
        print(json.dumps(compare(rows,args.a,args.b),indent=2))
    else:
        if any(path.exists() for path in (args.a,args.b)):
            raise FileExistsError('choose unused paths')
        sheet(rows,args.a,'a116')
        sheet(rows,args.b,'b116')


if __name__=='__main__':
    main()
