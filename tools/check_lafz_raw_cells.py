"""Finite current-source comparison, not general Python/UTF-8 refinement.

Consumes a retained local compilation/audit/export directory. Source/log hashes
check consistency, not external provenance; actual Lean execution is a separate
recorded event. Never changes runtime formal_status or gateway admission.
"""
from pathlib import Path
from hashlib import sha256
import argparse,json,re,subprocess,datetime

from nabt import lafz_raw_cells as owner

ROOT=Path(__file__).resolve().parents[1]
MODEL_SHA256='2b90d6e518ca284e67c652cb9e3c19fc2e269b7c1d4068a845e352fdef3df501'
EXPORTER_SHA256='2d0283d4560cf3417c6d87e4fa45bc495321b0ded21a392c9cd89887db70b916'
THEOREMS=('carrier_names_single_scalar','carrierOf_carrierScalar','carrierOf_sound',
 'decode_encode','convert_encode','encode_append','encode_injective','encode_length',
 'project_alphabets_agree','project_canonical_identity','no_mark_no_projection',
 'empty_no_projection','shadda_without_mark','shadda_sukun_deferred','cells_same_carrier',
 'shadda_explicit_state','seat_collision','decomposition_collision','mark_order_collision',
 'alif_hamza_distinct','unsupported_readings_defer','effect_conversion','effect_encoding',
 'effect_append','trace_raw_append','trace_coverage_restores','pending_piece_blocks')
MODULES=('Cell','Sequence','Bridges','Transition','LafzRawCells')


def require(condition,message):
    if not condition:raise ValueError(message)


def digest(path):return sha256(Path(path).read_bytes()).hexdigest()


def compare_rows(rows):
    require(len(rows)==1241,'FINITE_CASE_INVENTORY_CHANGED')
    projected=deferred=0;inputs=[]
    for i,line in enumerate(rows):
        parts=line.split('\t');require(len(parts)==3,'INVALID_EXPORT_ROW')
        scalars=tuple(map(int,parts[0].split(','))) if parts[0] else ()
        inputs.append(scalars);actual=owner.project_cluster(''.join(chr(n) for n in scalars))
        if parts[1:]==['-','-']:
            require(actual['status']=='DEFER' and actual['cells'] is None,'DEFER_MISMATCH:'+str(i));deferred+=1
        else:
            wanted={owner.NABT_ID:list(map(int,parts[1].split(','))),owner.MASHRU_ID:list(map(int,parts[2].split(',')))}
            require(actual['status']=='PROJECTED_LOCAL' and actual['cells']==wanted,'CELL_MISMATCH:'+str(i));projected+=1
    require(len(set(inputs))==1237,'FINITE_DISTINCT_INVENTORY_CHANGED')
    return {'finite_cases':len(rows),'distinct_inputs':len(set(inputs)), 'projected':projected,'deferred':deferred}


def compare(evidence,root=ROOT):
    evidence=Path(evidence).resolve();root=Path(root).resolve()
    require(Path(owner.__file__).resolve()==root/'src/nabt/lafz_raw_cells.py','RUNTIME_SOURCE_ROOT_MISMATCH')
    model=root/'formal/Nabt/LafzRawCells.lean'
    require(digest(model)==MODEL_SHA256,'REVIEWED_MODEL_CHANGED')
    source={}
    for name in MODULES:
        current=root/f'formal/Nabt/{name}.lean';retained=evidence/f'Nabt/{name}.lean'
        require(current.read_bytes()==retained.read_bytes(),'RETAINED_SOURCE_DIFFERS:'+name)
        require((evidence/f'Nabt/{name}.olean').is_file(),'COMPILED_OBJECT_MISSING:'+name)
        source[str(current.relative_to(root))]=digest(current)
    require(digest(evidence/'LafzRawCellsExport.lean')==EXPORTER_SHA256,'EXPORT_PROGRAM_CHANGED')
    declared=re.findall(r'^theorem (\w+)',model.read_text(),re.M)
    require(declared==list(THEOREMS),'THEOREM_INVENTORY_CHANGED')
    requested=re.findall(r'^#print axioms (\S+)\s*$',(evidence/'LafzRawCellsAudit.lean').read_text(),re.M)
    expected={'Nabt.LafzRawCells.'+name for name in THEOREMS}
    require(set(requested)==expected and len(requested)==len(expected),'AXIOM_REQUEST_INCOMPLETE')
    seen=set()
    for line in (evidence/'axioms_001.stdout').read_text().splitlines():
        match=re.fullmatch(r"'([^']+)' (?:depends on axioms: \[([^]]*)\]|does not depend on any axioms)",line)
        require(match is not None and match[1] in expected and match[1] not in seen,'INVALID_AXIOM_OUTPUT')
        seen.add(match[1]);axioms=set(x.strip() for x in (match[2] or '').split(',') if x.strip())
        require(axioms<={'propext','Quot.sound','Classical.choice'},'FORBIDDEN_AXIOM')
    require(seen==expected,'AXIOM_OUTPUT_INCOMPLETE')
    replay=json.loads((evidence/'replay_001.json').read_text())
    require(type(replay) is list and [x.get('step') for x in replay]==['axioms','export'],'REPLAY_COMMAND_INVENTORY')
    for row,name,tail in zip(replay,['axioms','export'],[['-j1','LafzRawCellsAudit.lean'],['-j1','--run','LafzRawCellsExport.lean']]):
        require(type(row.get('exit_code')) is int and row['exit_code']==0,'REPLAY_NOT_SUCCESSFUL')
        require(type(row.get('argv')) is list and row['argv'][1:]==tail,'REPLAY_COMMAND_MISMATCH')
        require(not (evidence/f'{name}_001.stderr').read_bytes(),'REPLAY_STDERR_NOT_EMPTY')
    for suffix in ('stdout','stderr'):
        require(not (evidence/f'LafzRawCells_compile_002.{suffix}').read_bytes(),'COMPILE_NOT_CLEAN')
    rows=(evidence/'export_001.stdout').read_text().splitlines()
    require(len(rows)==1241,'FINITE_CASE_INVENTORY_CHANGED')
    metrics=compare_rows(rows)
    projected,deferred=metrics['projected'],metrics['deferred']
    inputs=[tuple(map(int,line.split('\t')[0].split(','))) if line.split('\t')[0] else () for line in rows]
    source['src/nabt/lafz_raw_cells.py']=digest(root/'src/nabt/lafz_raw_cells.py')
    source['tools/check_lafz_raw_cells.py']=digest(root/'tools/check_lafz_raw_cells.py')
    logs=('LafzRawCellsAudit.lean','LafzRawCellsExport.lean','LafzRawCells_compile_002.stdout',
          'LafzRawCells_compile_002.stderr','axioms_001.stdout','axioms_001.stderr',
          'export_001.stdout','export_001.stderr','replay_001.json')
    return {'schema':'nabt.lafz-raw-current-comparison.v1','status':'PASS_FINITE_CURRENT_SOURCE',
        'source_hashes':source,'evidence_hashes':{p:digest(evidence/p) for p in logs},
        'theorems_audited':len(seen),'finite_cases':len(rows),'distinct_inputs':len(set(inputs)),
        'projected':projected,'deferred':deferred,'general_cell_effect_laws':'Nabt.LafzRawCells effect_conversion/effect_encoding/effect_append',
        'effect_scope':'Any Machine over canonical Cell interpretation; not equivalence of different linguistic laws',
        'trace_scope':'Raw segment concatenation under explicit coverage; any pending piece blocks complete projected cells',
        'general_python_refinement':False,'utf8_decoder_proved':False,'unicode_grapheme_algorithm_proved':False,
        'external_source_authenticated':False,'semantic_authority':'NONE','ntp_admission_granted':False}


def run_current(lake,output):
    """Fresh current Lean compilation/export. Axioms are audited by the main gate."""
    output=Path(output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    formal=ROOT/'formal'
    paths=[formal/'Nabt'/f'{m}.lean' for m in MODULES]
    paths += [formal/'ExportLafzRawCells.lean', ROOT/'src/nabt/lafz_raw_cells.py', Path(__file__)]
    before={str(p.relative_to(ROOT)):digest(p) for p in paths}
    require(digest(formal/'Nabt/LafzRawCells.lean')==MODEL_SHA256,'REVIEWED_MODEL_CHANGED')
    require(digest(formal/'ExportLafzRawCells.lean')==EXPORTER_SHA256,'EXPORT_PROGRAM_CHANGED')
    commands=[]
    started=datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        for name,argv in [('build',[str(lake),'build','Nabt']),
                          ('export',[str(lake),'env','lean','-j1','--run','ExportLafzRawCells.lean'])]:
            with (output/(name+'.stdout')).open('x') as stdout,(output/(name+'.stderr')).open('x') as stderr:
                process=subprocess.run(argv,cwd=formal,stdout=stdout,stderr=stderr)
            commands.append({'name':name,'argv':argv,'exit_code':process.returncode,
                'stdout_sha256':digest(output/(name+'.stdout')),'stderr_sha256':digest(output/(name+'.stderr'))})
            require(process.returncode==0,'LEAN_COMMAND_FAILED:'+name)
        metrics=compare_rows((output/'export.stdout').read_text().splitlines())
        after={str(p.relative_to(ROOT)):digest(p) for p in paths}
        require(before==after,'SOURCE_CHANGED_DURING_RUN')
        result={'status':'PASSED_FINITE_CURRENT_SOURCE',**metrics,'source_before':before,'source_after':after,
            'commands':commands,'started_at':started,'finished_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'general_python_refinement':False,'utf8_decoder_proved':False,'axioms_audited_by_this_command':False,
            'ntp_admission_granted':False,'semantic_authority':'NONE'}
    except Exception as error:
        result={'status':'FAILED','commands':commands,'source_before':before,'started_at':started,
                'finished_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'error':type(error).__name__+':'+str(error)}
        (output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        raise
    (output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    selector=parser.add_mutually_exclusive_group(required=True)
    selector.add_argument('--evidence',type=Path)
    selector.add_argument('--lake')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.lake:
        if args.output is None:parser.error('--lake requires a new --output directory')
        result=run_current(args.lake,args.output)
    else:
        if args.output is not None:parser.error('--output is only for fresh --lake execution')
        result=compare(args.evidence)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
