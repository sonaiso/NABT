"""Private, bounded inference subprocess. Never accepts a checkpoint from a request."""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sys

resource.setrlimit(resource.RLIMIT_CPU, (840,845))
# The existing Reader maps a shard for each of the nine tensors in a layer.
# File-backed virtual address ranges can exceed the checkpoint size many times.
# Limit virtual mappings for this process only. The owner worker stays at 4 GiB.
VIRTUAL_BYTES = 64*1024**3
resource.setrlimit(resource.RLIMIT_AS, (VIRTUAL_BYTES,VIRTUAL_BYTES))
import serving_model as m
from serving_model import al,tn,require


def serve(text):
    bundle = Path(os.environ['NABT_ALLAM_BUNDLE'])
    path = Path(os.environ['NABT_ALLAM_MODEL'])
    mode = os.environ.get('NABT_ALLAM_PROFILE','base')
    require(mode in ('base','candidate') and bundle.is_absolute() and path.is_absolute(),
            'profile must be installed by the operator')
    require(type(text) is str and 0<len(text.encode())<=2048,'bad source')
    model,tok = m.source_model(path)
    aligned,groups = m.inputs([text],tok)
    patch = None
    if mode=='candidate':
        pins = al.read(m.HERE/'serving_run/pins.json')
        for file, field in [('patch/fullstep.json','step'), ('result/probe.safetensors','probe'),
                            ('result/calibrated.safetensors','head')]:
            require(al.digest(bundle/file)==pins[field],'unrecognized candidate')
        patch = al.Patch(bundle/'patch',model)
        params = al.load_file(bundle/'result/probe.safetensors')
        head = al.load_file(bundle/'result/calibrated.safetensors')['head8']
        require(sha256(head.view(al.torch.uint8).numpy().tobytes()).hexdigest()==
                al.read(m.HERE/'serving_run/cell_scores.json')['new']['sha256'],'bad head')
        step,probe = pins['step'],pins['probe']
    else:
        params = tn.reload_params(bundle/'readout',al.ADAPTER)
        step,probe,head = None,al.ADAPTER,al.installed_rows8()
    require(head.shape==(8,4096) and head.dtype==al.torch.bfloat16,'head shape')
    for group in groups:
        group['arms'] = (mode,)
    m.forward(model,{mode:patch},groups,verify_embedding_inverse=False)
    spans, = m.extract([text],aligned,groups,mode,params)
    lm, = m.vocabulary(model,patch,head,aligned,groups,mode)
    sections = patch.done() if patch else 0
    require(sections==(322 if patch else 0),'partial patch')
    require(all(model.stat(path/k)==v for k,v in model.identity.items()),'changed model input')
    return dict(source_sha256=sha256(text.encode()).hexdigest(),profile=mode,
                parameters=al.TOTAL,blocks=32,vocabulary=64000,patch_sections=sections,
                step=step,probe=probe,model=model.pins,language=lm,proposals=spans,
                head=sha256(head.view(al.torch.uint8).numpy().tobytes()).hexdigest())


if __name__=='__main__':
    al.setup()
    source = json.loads(sys.stdin.buffer.read(16384))
    print(json.dumps(serve(source),ensure_ascii=False,allow_nan=False))
