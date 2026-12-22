"""Recompute the five metrics from paired source-bound projections without torch."""
import experiment_parent as archive
import argparse
from fractions import Fraction
from pathlib import Path
import json
from check_fullstep import (HERE, read, digest, check, key, score, gold_spans,
                            totals, local_patch, margins, fiber116_open, fiber116, verify)
from serving_revision import audit, STRUCTURAL_SHA256
from tools.grammar_catalog import allam116, thought116

RUN = HERE/'serving_run'
STEP = '5bf285320316ffee5936353c9b1d6a8caa2e5e578e780effb32825c812e8a7bc'
FRESH = '121636a15089908c825d5561cf09c60ae8b10213913494deae95a03908607cf5'
POLICY = '96ae1cfe2d32b66f92717919346567104658623f7c9460662d76c76974d6084a'
BASE_PROBE = '901c7b422720c124a8d126f6cb26ea62a36dea316978018b4809064cfbb44498'


def sealed(path, pin):
    raw = path.read_bytes()
    check(digest(raw)==pin, 'source mismatch '+path.name)
    return json.loads(raw)


def decision(a,b,guards):
    policy = sealed(HERE/'serving_policy.json',POLICY)
    expected = set(policy['strict_gains'] + policy['preserve'])
    check(set(a)==set(b)==expected,'missing metric')
    check(set(guards)==set(policy['required']) and all(type(v) is bool for v in guards.values()),
          'missing preservation check')
    def exact(pair):
        x,y = pair
        check(type(x) is type(y) is int and 0<=x<=y and y>0,'bad fraction')
        return Fraction(x,y)
    failed = []
    for k in sorted(expected):
        old,new = exact(a[k]),exact(b[k])
        if new<old or (k in policy['strict_gains'] and new==old):
            failed.append(k)
    failed.extend(k for k in sorted(guards) if not guards[k])
    return dict(comparison_passed=not failed, failed=failed, authority='NONE')


def micro(rows,preds,field):
    tp=fp=fn=exact=0
    for sample in rows:
        ref = gold_spans(sample)
        hyp = key(sample['text'].encode(),preds[sample['id']][field])
        tp+=len(ref & hyp)
        fp+=len(hyp-ref)
        fn+=len(ref-hyp)
        exact+=ref==hyp
    return dict(**score((tp,fp,fn)), exact=exact, documents=len(rows))


def fraction(result):
    if 'tp' in result:
        n = 2*result['tp']
        return [n,n+result['fn']+result['fp']]
    return [result['correct'],result['total']]


def evaluate(run=RUN):
    fresh = sealed(HERE/'serving_fresh.json',FRESH)
    structural = sealed(HERE/'serving_structural.json',STRUCTURAL_SHA256)
    pins = read(run/'pins.json')
    check([pins[k] for k in ('step','base_probe','fresh','structural')]==
          [STEP,BASE_PROBE,FRESH,STRUCTURAL_SHA256],'wrong weights or examples')
    records = fresh+structural
    bank = read(HERE/'needs116.json')
    check(len(fresh)==48 and len(structural)==16 and
          len({r['text'] for r in records+bank})==len(records)+len(bank),'overlap')
    check(len({r['id'] for r in records})==64,'duplicate row')
    cases = [thought116.analyze(r['text'],r['id'],{}) for r in records]
    exact = sum(fiber116_open.decode(g['tape'])==r['text'] for g,r in zip(cases,records))
    ref = margins(archive.ledger()['model'])
    cells = read(run/'cell_scores.json')
    result = dict(optimization=totals(read(run/'counts.json')),restored_sources=exact,
                  selected=read(run/'choice.json')['selection'], arms={})
    lengths = {}
    for arm in ('base','new'):
        rows = read(run/(arm+'_predictions.json'))
        tree = read(run/(arm+'_cells.json'))
        fiber116._validate_tree(tree)
        n = sum(a*b>0 for a,b in zip(margins(tree),ref,strict=True))
        info = cells[arm]
        check(info['correct']==n==info['total']==822 and
              info['sha256']==tree['weights_sha256'],'invalid bit decisions')
        if arm=='base':
            check(tree['weights_sha256']==archive.ledger()['model']['weights_sha256'],'changed base')
        lm_tokens = lm_cost = 0
        for r,p in zip(records,rows,strict=True):
            check(p['id']==r['id'] and digest(r['text'].encode())==p['source_sha256'],
                  'changed prediction context')
            for tag in ['fixed','pred']:
                allam116.check_spans(r['text'],p[tag])
            q = p['language']
            check(type(q['nll_micro']) is type(q['targets']) is type(q['next_piece']) is int and
                  0<q['targets']<=319 and q['nll_micro']>=0 and 0<=q['next_piece']<64000,
                  'invalid likelihood')
            check(q['targets']==lengths.setdefault(p['id'],q['targets']),'unaligned language pieces')
            if arm=='base' or result['selected']=='fixed':
                check(p['pred']==p['fixed'],'changed frozen control')
            lm_tokens+=q['targets']
            lm_cost+=q['nll_micro']
        preds = {p['id']:p for p in rows}
        ablation = micro(fresh,preds,'fixed')
        study = audit(structural,{k:v['pred'] for k,v in preds.items()},allam116.bind)
        study.update(representation=info,learning=micro(fresh,preds,'pred'),
                     near=micro(fresh[:24],preds,'pred'),transfer=micro(fresh[24:],preds,'pred'),
                     unchanged_readout=ablation, transfer_fixed=micro(fresh[24:],preds,'fixed'),
                     nll_micro=lm_cost, pieces=lm_tokens,
                     nll_per_piece=round(lm_cost/1e6/lm_tokens,7))
        study['scores'] = {k:fraction(study[k]) for k in
                            ['representation','learning','revision','transfer','maintenance']}
        result['arms'][arm] = study
    a,b = result['arms'].values()
    checks = dict(all_822=all(v['correct']==822 for v in cells.values()),roundtrips=exact==64,
                  projection=all(v['embedding_checks']==4692 for v in cells.values()),
                  no_extra_false_positives=b['learning']['fp']<=a['learning']['fp'],
                  heldout_language_loss=(b['pieces']==a['pieces'] and b['nll_micro']<=a['nll_micro']),
                  all_sections=pins['sections']==322,
                  **{k:v and b['guards'][k] for k,v in a['guards'].items()})
    result.update(guards=checks,decision=decision(a['scores'],b['scores'],checks))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--lean')
    cli.add_argument('--bundle',type=Path)
    args = cli.parse_args()
    report = evaluate()
    check(report==read(RUN/'comparison.json'),'unreproduced comparison')
    if args.lean:
        report['instance'] = verify(args.lean,read(RUN/'new_cells.json'))
    if args.bundle:
        new = args.bundle
        pins = read(RUN/'pins.json')
        _,audit_counts = local_patch(new/'patch', read(RUN/'counts.json'),expected_step=STEP)
        check(audit_counts==dict(embedding_overlap=1,head_overlap=25,sections=322),'changed support')
        for name,field in [('result/probe.safetensors','probe'),('result/calibrated.safetensors','head'),
                           ('readout/needs.safetensors','base_probe')]:
            check(digest((new/name).read_bytes())==pins[field],'unrecognized head')
        report['private_patch'] = audit_counts
    print(json.dumps(report,indent=2))
