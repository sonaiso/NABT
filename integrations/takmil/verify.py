"""Developer replay of the installed Takmil integration, never an admission service."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / 'tools/grammar_catalog/document116/takmil.json'
PROOF = HERE / 'Takmil.lean'
OP = 'takmil.evaluate'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def kernel(executable, obligations):
    lean = shutil.which(executable)
    if not lean:
        raise FileNotFoundError('Lean required for integration replay')
    lean = str(Path(lean).absolute())
    with TemporaryDirectory() as tmp:
        env = dict(os.environ, LEAN_PATH=tmp)
        def invoke(*args, source=None):
            result = subprocess.run([lean, *args], cwd=tmp, env=env, input=source,
                                    encoding='utf-8', stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=420)
            if result.returncode or 'sorryAx' in result.stdout or 'warning:' in result.stdout:
                raise RuntimeError(result.stdout[:2300])
            return result.stdout.strip()

        version = invoke('--version')
        require('version 4.34.1' in version, version)
        seen = set()
        def build(name):
            if name in seen:
                return
            src = ROOT / 'formal' / (name.replace('.', '/') + '.lean')
            target = Path(tmp) / src.relative_to(ROOT / 'formal')
            target.parent.mkdir(parents=True, exist_ok=True)
            code = src.read_text(encoding='utf-8')
            for dep in re.findall(r'^import (Nabt\.[A-Za-z0-9_.]+)\s*$', code, re.M):
                build(dep)
            target.write_text(code, encoding='utf-8')
            invoke('-o', str(target.with_suffix('.olean')), str(target))
            seen.add(name)
        build('Nabt.Sequence')
        build('Nabt.LexicalDenotation')
        build('Nabt.Law')
        code = 'import Nabt.Law\n'+PROOF.read_text(encoding='utf-8')
        names = ['Takmil.'+n for n in re.findall(r'^theorem (\w+)', code, re.M)]
        for module, ns in [('Written', 'Nabt.Written'), ('Phonology', 'Takmil.Phonology')]:
            fragment = (HERE / (module+'.lean')).read_text(encoding='utf-8')
            names.extend(ns+'.'+n for n in re.findall(r'^theorem (\w+)', fragment, re.M))
            code += '\n'+re.sub(r'^import Nabt\.(Sequence|Law)\s*$', '', fragment, flags=re.M)

        require(names and not re.search(r'\b(sorry|admit|axiom|native_decide)\b', code),
                'invalid local proof')
        audit = ''.join(f'#print axioms {n}\n' for n in names)
        report = invoke('-DwarningAsError=true', '--stdin', source=code+'\n'+audit+obligations)
        for n in names:
            require(f"'{n}'" in report, 'absent local audit '+n)
        return dict(lean=version, integration_theorems=len(names), dependencies=len(seen),
                    kernel_cases=obligations.count('example :'),
                    evaluator_cases=obligations.count('#guard'),
                    kernel_input_sha256=hashlib.sha256((code+obligations).encode()).hexdigest())

def probes(db):
    for text in ("قَالَ", "أَحْمَدُ", "دَرَّسَ", "يَسْتَخْرِجُونَ", "حَصَدْتُ"):
        yield dict(text=text)
    yield dict(text="كَاْبْحْ", mode="wasl")
    for text, form in db['forms'].items():
        for mode, path in form['modes'].items():
            sample = dict(text=text, mode=mode, left=path['left'])
            yield dict(sample, query=db['senses'][form['senses'][0]]['parts'])
        for key in form['senses']:
            sense = db['senses'][key]
            yield dict(text=text, query=sense['parts'][:1])
            if sense['mental']:
                target = [sense['mental'][0]]
                yield dict(text=text, query=target)
                yield dict(text=text, query=target, withdraw=['rule.'+key])
            if key in db['transfers']:
                source = db['transfers'][key]['source']
                for query in (db['senses'][source]['parts'], sense['parts']):
                    yield dict(text=text, query=query)
                    yield dict(text=text, query=query, withdraw=['move.'+key])
    for frame in db['usage']:
        yield {k: frame[k] for k in ('text', 'scene', 'authority')}
    yield dict(text='الْيَوْمُ', mode='wasl', left='وَ', withdraw=['left/104'])
    yield dict(text='عَيْنٌ', query=['عضو'], withdraw=['def.eye'])
    yield dict(text='عَيْنٌ', withdraw=['law/A116'])
    yield dict(text='عَيْنٌ', authority='j3', scene='attributed', withdraw=['pt.primary'])
    yield dict(text='عَيْنٌ', query=['عضو'], authority='j3', scene='attributed', withdraw=['eye'])
    yield dict(text='رَأَيْتُ أَسَدًا يَخْطُبُ', authority='sermon',
               scene='attributed', withdraw=['web.sermon'])


def cells(xs):
    require(type(xs) is list and all(type(c) is int and 0 <= c < 116 for c in xs), 'atom')
    return repr(xs)


def vector(v):
    if v is None:
        return 'none'
    require(type(v) is list and len(v) == 3 and all(type(x) is bool for x in v), 'vector')
    return 'some ('+', '.join(json.dumps(x) for x in v)+')'


def obligations(db, run):
    """Only scalar integers, fixed tags, and booleans enter generated Lean."""
    ids = {}
    def intern(x):
        require(type(x) is str, 'identifier type')
        return ids.setdefault(x, len(ids)+1)

    def atoms(xs):
        # Whole and Part use equality only. Intern labels to avoid source interpolation.
        return json.dumps([str(intern(x)) for x in xs])

    def refs(xs):
        return repr(sorted({intern(db['aliases'].get(x, x)) for x in xs}))

    seen, stats, tested = set(), Counter(), set()
    code = ['open Takmil', 'set_option maxRecDepth 18000', 'set_option maxHeartbeats 4000000']
    def eq(k, expr, result):
        if (expr, result) in tested:
            return
        tested.add((expr, result))
        stats[k] += 1
        if k == 'shapes':
            # The law has a general proof. Evaluate the finite table in Lean's
            # interpreter to avoid normalizing its full state machine per token.
            code.append(f'#guard {expr} == {result}')
        else:
            code.append(f'example : {expr} = {result} := by decide +kernel')

    for payload, owner in run:
        text = payload['text']
        require(owner['text'] == text, 'changed text')
        require(not owner['world_truth_established'] and not owner['all_arabic_complete']
                and owner['chosen'] is None and not owner['neural_selection_permitted'], 'overclaim')
        if text not in seen:
            seen.add(text)
            raw = repr(list(map(ord, text)))
            digits = owner['written']['digits']
            eq('written', f'(Nabt.Written.encode ({raw}.map Char.ofNat)).map Fin.val',
               cells(digits))
        removed = {db['aliases'].get(k, k) for k in payload.get('withdraw', [])}
        for k in tuple(removed):
            removed.update(db['withdrawals'].get(k, []))
        d = refs(removed)
        diag = owner['sound_diagnostic']
        if diag and 'cells' in diag:
            require(not owner['readings'] and owner['carrier'] is None, 'diagnostic licensed')
            connected = json.dumps(payload.get('mode') in ('wasl', 'fasl'))
            xs = cells(diag['cells'])
            shapes = diag.get('shapes')
            if shapes is not None:
                require(all(s in ('CV','CVV','CVC','CVVC','CVCC','CVVCC') for s in shapes),
                        'invalid citation shapes')
            eq('shapes', f'((Takmil.Phonology.segment {connected} {xs}).map (·.map (·.shape)))',
               'none' if shapes is None else 'some '+json.dumps(shapes))
            if 'first_blocker' in diag:
                runlaw = f'(Nabt.Law.machine {connected}).run 0'
                eq('diagnostic', f'{runlaw} {xs}', str(int(diag['final_state'])))
                if (b := diag['first_blocker']) is not None:
                    i = b['position']
                    require(0 <= i < len(diag['cells']) and diag['cells'][i] == b['cell'] and
                            i == diag['blocking_step'] and b['state_before'] != 96 and
                            b['state_after'] == 96, 'incorrect first blocker')
                    eq('diagnostic', f"{runlaw} {cells(diag['cells'][:i])}", str(int(b['state_before'])))
                    eq('diagnostic', f"{runlaw} {cells(diag['cells'][:i+1])}", '96')
        if text in db['forms']:
            row = db['forms'][text]
            mode = payload.get('mode', 'ibtida')
            path = row['modes'][mode]
            require(path['left'] == payload.get('left', ''), 'left context')
            result = owner['carrier']
            require(result['cells'] == path['cells'] and result['status'] in ('DEFER','LICENSED'),
                    'carrier mismatch')
            xs = cells(result['cells'])
            address = result['address']
            require(type(address) is str and address == str(int(address)) == path['address'],
                    'noncanonical address')
            eq('addresses', f'Nabt.Sequence.encode {xs}', address)
            connected = json.dumps(mode in ('wasl', 'fasl'))
            shapes = result['shapes']
            require(type(shapes) is list and all(x in ('CV','CVV','CVC','CVVC','CVCC','CVVCC')
                                                for x in shapes), 'malformed syllable')
            eq('shapes', f'((Takmil.Phonology.segment {connected} {xs}).map (·.map (·.shape)))',
               'some '+json.dumps(shapes))
            carrier_needs = path['requires'] + ['law/A116']
            eq('carriers', f"active {d} {refs(carrier_needs)}",
               json.dumps(result['status'] == 'LICENSED'))
            readings = {r['sense']: r for r in owner['readings']}
            require(len(readings) == len(owner['readings']) and set(readings) == set(row['senses']),
                    'reading set changed')
            for key, obs in readings.items():
                sense = db['senses'][key]
                need = carrier_needs + sense['requires']
                if key in db['transfers']:
                    need += db['transfers'][key]['requires']
                if sense['form'] != row['id']:
                    need.append('bind.'+row['id']+'.'+key)
                expr = (f"Takmil.evaluate {d} {refs(need)} {intern('rule.'+key)} "
                        f"{atoms(sense['parts'])} {atoms(sense['mental'])} "
                        f"{atoms(payload.get('query', []))}")
                eq('readings', expr, vector(obs['vector']))
            vectors = ','.join(vector(r['vector']) for r in readings.values())
            eq('common', f'Takmil.common [{vectors}]', vector(owner['common_vector']))
        frames = [f for f in db['usage'] if all(payload.get(k) == f[k]
                  for k in ('text','authority','scene'))]
        result = {(r['source'], r['goal']): r for r in owner['applications']}
        require(len(result) == len(owner['applications']) == len(frames), 'applications')
        for f in frames:
            a, b = f['source'], f['goal']
            outcome = result[(a,b)]['status']
            require(outcome in ('LICENSED','DEFER','CONFLICT'), 'status')
            profiles = ['law/A116'] + [dep for k in (a,b) if k in db['senses']
                        for dep in db['senses'][k]['requires']]
            rows = []
            for e in f['receipts']:
                r = e['role']
                require(re.fullmatch('[a-zA-Z]+', r) and type(e['positive']) is bool, 'role')
                rows.append(f"⟨.{r}, {intern(e['ref'])}, {json.dumps(e['positive'])}, "
                            f"{refs(e['deps'])}⟩")
            shared = json.dumps(f['route'] == 'shared')
            words = '['+','.join(cells(w) for w in f['words'])+']'
            fields = [shared, json.dumps(a != b), words, str(int(f['focus'])), str(int(f['cue'])),
                      cells(f['base']), cells(f['target']), refs(profiles),
                      '['+','.join(rows)+']']
            u = 'case'+str(stats['licenses'])
            code.append(f"def {u} : Takmil.Use := ⟨"+', '.join(fields)+'⟩')
            eq('licenses', f'license {u} {d}', json.dumps(outcome == 'LICENSED'))
            eq('oppositions', f'opposed {u}', json.dumps(outcome == 'CONFLICT'))
    return '\n'.join(code)+'\n', dict(stats)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lean', default=os.environ.get('LEAN', 'lean'))
    parser.add_argument('--dispatch-only', action='store_true',
                        help='developer checks only, skip external I/O snapshot and replay')
    args = parser.parse_args()
    sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
    from tools.grammar_catalog import gateway, ntp, gateway_routes
    from tools.grammar_catalog.document116.takmil import evaluate

    raw = DATA.read_bytes()
    db = json.loads(raw)
    owners = []
    distinct = {}
    for payload in probes(db):
        k = json.dumps(payload, sort_keys=True)
        if k not in distinct:
            distinct[k] = payload
    for item in distinct.values():
        owners.append((item, evaluate(item)))
    sample = dict(text='عَيْنٌ', query=['عضو'], authority='j3', scene='attributed')
    request = ntp.request(OP, sample)
    if args.dispatch_only:
        operation = gateway_routes.execute('ntp', request['payload'])
    else:
        report = gateway.run(request)
        validation = gateway.accept_output(report, expected_request=request)
        require(validation['valid'] and validation['status'] == 'VERIFIED_IO_REPLAY',
                'gateway replay failed')
        operation = report['execution']['owner_result']
    require(operation['owner_operation'] == OP and not operation['neural_selection_permitted'],
            'unexpected operation or neural authority')
    require(operation['owner_result'] == evaluate(sample), 'NTP did not retain owner projection')
    owners.append((sample, operation['owner_result']))
    code, counts = obligations(db, owners)
    result = kernel(args.lean, code)
    require(raw == DATA.read_bytes(), 'catalogue changed during replay')
    print(json.dumps(dict(verification='PASS', cases=len(owners), checks=counts, **result,
                          catalog_sha256=hashlib.sha256(raw).hexdigest(),
                          io='DEVELOPER_ONLY' if args.dispatch_only else 'VERIFIED_IO_REPLAY',
                          scope='Finite projection and integration laws. No claim of complete '
                                'Arabic attestation or general Python refinement.'), sort_keys=True))


if __name__ == '__main__':
    main()
