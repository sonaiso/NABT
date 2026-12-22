"""Recompute the post-step A116 states, then refit only a private preview."""
import experiment_parent as archive
import argparse
from pathlib import Path
import json
import base64
import numpy as np
import torch
import sentencepiece as sp

import all_layers as al
import refit
from check_fullstep import RUN, STEP, read, digest, write
from tools.grammar_catalog import fiber116

@torch.no_grad()
def extract(model_dir, patch_dir, output):
    al.require(digest((patch_dir/'fullstep.json').read_bytes())==STEP,'wrong full step')
    model = al.Reader(model_dir)
    patch = al.Patch(patch_dir,model)
    tok=sp.SentencePieceProcessor(model_file=str(model_dir/'tokenizer.model'))
    groups=al.tests(tok)
    emb=patch.transform(al.EMB,model.read(al.EMB))
    detail=al.coordinates(emb,archive.ledger())
    al.require(detail['different']==0,'disturbed source projection')
    for group in groups:
        group['x']=emb[group['ids']]
    del emb
    for i in range(32):
        w=model.layer(i)
        for key in w:
            w[key]=patch.transform(f'model.layers.{i}.'+key,w[key])
        for group in groups:
            group['x']=al.block(group['x'],w)
            al.check_finite(group['x'])
        del w
        al.say('reproject',i)
    scale=patch.transform(al.NORM,model.read(al.NORM))
    h=torch.empty((126,4096),dtype=torch.bfloat16)
    for group in groups:
        h[group['keys']]=al.norm(group['x'][group['coords']],scale)
    head=patch.transform(al.GEN,al.source_head(model,0,2000))[3:11]
    array=h.contiguous().view(torch.uint16).numpy()
    words=head.contiguous().view(torch.uint16).numpy()
    np.savez_compressed(output,h=array,words=words)
    al.require(refit.compile_tree(array,words)==read(RUN/'updated_margins.json'),
               'inconsistent second forward pass')

def calibrate(states, output):
    al.require(not output.exists(), 'new preview directory required')
    with np.load(states,allow_pickle=False) as bundle:
        h,old=bundle['h'],bundle['words']
    al.require(h.shape==(126,4096) and old.shape==(8,4096) and h.dtype==old.dtype==np.uint16,
               'invalid calibration matrix')
    prior=refit.compile_tree(h,old)
    al.require(prior==read(RUN/'updated_margins.json'),'unrecognized states')
    bits=[[int(c) for c in format(i,'07b')] for i in range(116)]
    bits.extend([[v]*7 for v in (0,0,0,1,1,0,0,1,1,0)])
    targets=2*np.array(bits)-1
    # Old anchors are not activations of this updated backbone: never use
    # stale constraints as evidence of retention. Only refit the 126 inputs.
    words=refit.fit(refit.widen(h),np.empty((0,4096)),refit.widen(old),targets)
    candidate=refit.compile_tree(h,words)
    fiber116._validate_tree(candidate)
    book=archive.ledger()
    parent=book['model']
    rows=archive.rows()
    initial=refit.decode(rows)
    al.require(digest(words.tobytes())==candidate['weights_sha256'],'wrong projection')
    rows.update(data=base64.b64encode(words.tobytes()).decode(),sha256=candidate['weights_sha256'],
                notice='HUMAIN ALLaM. Private A116 readout recalibrated after one full step. Not released.')
    book['model']=candidate
    book['notice']='ALLaM A116 private preview after recalibration. No release authority.'
    fiber116._digits(book['projection'])
    ref=refit.signed_margins(parent)
    scores=[refit.signed_margins(tree)*np.sign(ref) for tree in [prior,candidate]]
    output.mkdir(exist_ok=False)
    write(output/'rows.json',rows)
    write(output/'fiber116_v1.json',book)
    result=dict(installed=False,authority='NONE',calibration_probes=126,heldout_probes=0,
                step=STEP,parent_ledger=archive.LEDGER,
                ledger=digest((output/'fiber116_v1.json').read_bytes()),
                readout=candidate['weights_sha256'],prior=prior['weights_sha256'],
                fit_changed=int((words!=old).sum()),relative_to_installed=int((words!=initial).sum()),
                correct=[int((m>0).sum()) for m in scores],
                minimum_signed_margin=[int(m.min()) for m in scores],
                other_task_retention='not verified after internal changes')
    write(output/'refit_metrics.json',dict(
        kind='unreleased_full_step_preview', tensor=rows['tensor'],row_ids=list(range(3,11)),
        before_sha256=parent['weights_sha256'], after_sha256=candidate['weights_sha256'],
        ledger_sha256=result['ledger'], changed=int((words!=initial).sum()),
        changed_per_row=(words!=initial).sum(1).tolist(), values=int(words.size),
        calibration_states=126, replay_states=0, unchanged=None, current_backbone_step=STEP,
        raw_before_calibration=prior['weights_sha256'], correct_margins=result['correct'],
        heldout=False, installed=False))
    write(output/'preview.json',result)
    write(output/'candidate_margins.json',candidate)
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path)
    p.add_argument('patch',type=Path)
    p.add_argument('states',type=Path)
    p.add_argument('preview',type=Path)
    args=p.parse_args()
    al.require(not args.states.exists() and args.states.suffix=='.npz' and not args.preview.exists(),
               'new output paths required')
    al.setup()
    extract(args.model,args.patch,args.states)
    calibrate(args.states,args.preview)
