"""Compute finite evidence denominators. No imports or execution from source archives."""
from collections import Counter, defaultdict
from csv import DictReader
from hashlib import sha256
from io import StringIO
from itertools import product
from math import comb
from pathlib import Path
from zipfile import ZipFile
import argparse
import json

BASE = '951ef5f00ce8aa79c63ecc339c90ec39ee57e5ab022c77998c91ecc2bc6fb0a6'
OTHER = '5aa911e963f4bdd08a7fbcb8c6f9af3d890100686b695d57f0248f5ed692da76'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def checked(path, expected):
    need(sha256(path.read_bytes()).hexdigest() == expected, 'wrong evidence archive')
    return ZipFile(path)


def count(rows, key):
    return Counter(r[key] for r in rows)


def matrix(cells):
    links = defaultdict(set)
    drops = defaultdict(set)
    for c in cells:
        if c['scope'] not in ('NO_HIT', 'SURFACE_ONLY'):
            links[c['sense']].add(c['work'])
        if c['after_source_withdrawal'] == 'DEFER':
            drops[c['sense']].add(c['work'])
    senses = {c['sense'] for c in cells}
    return dict(cells=len(cells), by_scope=count(cells, 'scope'),
                matches={k:sum(int(r[k]) > 0 for r in cells)
                         for k in ('exact', 'primary', 'extended')},
                by_distinct_linked_files=Counter(str(len(links[k])) for k in senses),
                without_link=sorted(k for k in senses if not links[k]),
                self_contained_reference_sets=sum(x['using_local_refs']=='100' for x in cells),
                withdrawal_affected_readings=len(drops),
                affected_by_file=Counter(w for works in drops.values() for w in works),
                affected_by_multiple=sorted(k for k,v in drops.items() if len(v)>1))


def takmil(z):
    def tsv(name):
        return list(DictReader(StringIO(z.read('takmil/' + name + '.tsv').decode()), delimiter='\t'))
    modes = ('ibtida', 'wasl', 'fasl', 'waqf')
    files, positions = tsv('atlas/editions'), tsv('registry/positions')
    profiles, forms = tsv('registry/profiles'), tsv('additions/forms')
    matrix_rows = tsv('registry/coverage')
    source = {x['work'] for x in files}
    senses = {x['sense'] for x in profiles}
    expected = set(product(senses,source))
    need(len(matrix_rows)==len(expected) and
         {(x['sense'],x['work']) for x in matrix_rows}==expected,'bad join')
    need(all(x['authority']=='NONE' for x in matrix_rows),'unexpected promotion')
    need(senses=={s for x in forms for s in x['senses'].split()},'bad form mapping')
    old = tsv('bayan/carrier/forms')
    need({x['form'] for x in forms}=={x['id'] for x in old},'baseline changed')
    mult = [r for r in forms if len(r['senses'].split())>1]
    pairs = tsv('usage/pairs')
    need(sum(comb(len(r['senses'].split()),2) for r in mult)==len(pairs),'uncovered pair')
    decisions = json.loads(z.read('takmil/usage/decisions.json'))
    positive = [x for x in decisions if x['accepted']]
    by_text = {r['text'] for r in positive}
    refs = tsv('registry/heads')
    need(source=={x['work'] for x in positions} and len(positions)==len(files),'wrong assets')
    keys = ('not_in_query', 'anchor_only', 'unassigned_sites', 'cited_heads')
    for x in positions:
        need(sum(int(x[k]) for k in keys)==int(x['indexed']),'overlapping site buckets')
    totals = {k:sum(int(x[k]) for x in positions) for k in keys+('indexed',)}
    need(len({(x['work'],x['ordinal']) for x in refs})==totals['cited_heads'],'linked heads')
    totals['receipts']=len(refs)
    queries = tsv('registry/queries')
    routes = tsv('general/before_after')
    moves = tsv('general/transfers')
    return dict(schema='nabt.takmil.audit.v1', input_sha256=BASE,
        scope='pinned research data only', production_accuracy=None,
        assets=dict(files=len(files),families=len({x['family'] for x in files}),
                    by_category=count(files,'category'),lane_files=count(files,'family')['Lane'],
                    historical_independence_established=False,
                    raw_files=count(files,'checked_raw')['1'],
                    raw_occurrences=sum(int(x['occurrences']) for x in files if x['checked_raw']=='1')),
        occurrences=totals,
        registry=dict(forms=len(forms), readings=len(profiles),
            previous_forms_with_four_paths=count(old,'status')['SSSS'],
            current_forms_with_four_paths=sum(all(r[m] for m in modes) for r in forms),
            ambiguous_forms=len(mult), readings_on_ambiguous_forms=sum(len(r['senses'].split()) for r in mult),
            distinct_addresses={m:len({r[m] for r in forms}) for m in modes},
            fields_empty={k:sum(not r[k] for r in profiles) for k in ('mental','qualities','powers')},
            questions=len(queries), vectors=count(queries,'vector')),
        matrix=matrix(matrix_rows),books_only=matrix([x for x in matrix_rows if x['category']=='book']),
        transfers=dict(questions=len(routes),
            changed_by_target=count([r for r in routes if r['before_vector']!=r['after_vector']],'after'),
            file_pairs=len(moves),reference_set_in_one_file=count(moves,'all_refs_local')['1'],
            sensitive_on_withdrawal=count(moves,'survives_withdrawal')['0']),
        shared=dict(form_pairs=len(pairs),supported_words=sorted({x['word'] for x in pairs if x['attributed']!='DEFER'}),
            supported_pairs=sum(x['attributed']!='DEFER' for x in pairs)),
        context=dict(scenarios=len(decisions),attributed=len(positive),
            attributed_by_route=Counter(x['frame']['route'] for x in positive),
            distinct_texts=len({r['text'] for r in decisions}),attributed_texts=len(by_text),
            both_outcomes=len(by_text & {x['text'] for x in decisions if not x['accepted']}),
            conflict=sum(bool(x['conflict']) for x in decisions),missing=sum(bool(x['missing']) for x in decisions)))


def awzan(z):
    def item(key):
        return json.loads(z.read('Awzan21/awzan21/'+key+'/summary.json'))
    inheritance, economy = item('inheritance'), item('economy')
    s=inheritance['scores']
    h=s['total']
    need(h['exact']+h['wrong']+h['abstain']==h['n']==inheritance['targets_by_split'][2],'morphology denominator')
    need(h['baseline']+h['gain']-h['loss']==h['exact'],'paired scores')
    return dict(input_sha256=OTHER, scope='separate morphological observations only',
                test_roots=inheritance['roots'][2],pairs=h,
                overlapping_slices={k:s[k] for k in ('weak','hamza','geminate')},
                ranking=dict(n=economy['held'],roots=economy['held_roots'],
                             correct={k:v['correct'] for k,v in economy['top'].items()}))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('takmil', type=Path)
    ap.add_argument('--awzan21',type=Path)
    a=ap.parse_args()
    with checked(a.takmil, BASE) as z:
        out=takmil(z)
    if a.awzan21:
        with checked(a.awzan21, OTHER) as z:
            out['separate_awzan21']=awzan(z)
    print(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=2))


if __name__=='__main__':
    main()
