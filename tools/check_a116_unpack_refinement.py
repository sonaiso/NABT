"""Bind the installed decoder loop to Lean; framing and CPython remain open.

Only the accepted numeric AST is extracted. Source binding is not proof success.
The expression language is reused from the installed packing refinement owner.
"""
from pathlib import Path
import argparse
import ast
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from tools import check_a116_packing_refinement as owner

SOURCE = ROOT / 'src/nabt/codec.py'
GENERATED = ROOT / 'formal/Nabt/A116UnpackSource.lean'
BindingError = owner.BindingError
require = owner.require
HOST_SHA256='efbe4f85b4629410d2452a4ca06e043faae24ce2e4aea277c8919c34081ead60'
TEMPLATE_SHA256='631803e140c6aa4dd63abf3fd1cb43fc1f355b66d62eb609d457769875b694fa'

def canonical(node):return json.dumps(owner.stable_ast(node),sort_keys=True,separators=(',',':'))
def digest(node):return hashlib.sha256(canonical(node).encode()).hexdigest()
def host(module):
 return ast.Module(body=[n for n in module.body if not(isinstance(n,ast.FunctionDef) and n.name=='unpack_cells')],type_ignores=[])
class ByteAlias(ast.NodeTransformer):
 def visit_Name(self,node):
  return ast.copy_location(ast.Name(id='a',ctx=node.ctx),node) if node.id=='byte' else node

def expression(node,*,sub=None,byte=False):
 allowed_source_names={'buffer','bits','byte'} if byte else {'buffer','bits'}
 require(all(n.id in allowed_source_names for n in ast.walk(node) if isinstance(n,ast.Name)),
         'unknown source variable before byte-to-atom translation')
 value=ByteAlias().visit(copy.deepcopy(node)) if byte else node
 return owner.expression(value,allowed_sub=sub,allowed_vars=('buffer','bits','a') if byte else ('buffer','bits'))

def extract(source):
 try:
  module=ast.parse(source)
  require(digest(host(module))==HOST_SHA256,'surrounding codec module changed')
  fns=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='unpack_cells']
  require(len(fns)==1,'one decoder definition required')
  fn=copy.deepcopy(fns[0]);loop=fn.body[12];while_=loop.body[2]
  threshold=while_.test.values[0].comparators[0]
  for v,expected in [(threshold,7),(loop.body[1].value,8),(while_.body[0].value,7)]:
   require(isinstance(v,ast.Constant) and type(v.value) is int and v.value==expected,'fixed decoder width/threshold changed')
  code={'append':expression(loop.body[0].value,byte=True),
        'increment':['add',['bits'],expression(loop.body[1].value)],'threshold':threshold.value,
        'decrement':['sub',['bits'],expression(while_.body[0].value)],
        'emission':expression(while_.body[1].value.args[0].args[0]),
        'retain':['band',['buffer'],expression(while_.body[2].value,sub='(1 << bits) - 1')]}
  for node,field in [(loop.body[0],'value'),(loop.body[1],'value'),(while_.body[0],'value'),(while_.body[2],'value')]:
   setattr(node,field,ast.Constant(value=0))
  while_.test.values[0].comparators[0]=ast.Constant(value=0)
  while_.body[1].value.args[0].args[0]=ast.Constant(value=0)
  require(digest(fn)==TEMPLATE_SHA256,'decoder framing, count guard, validation or control changed')
  return code
 except (SyntaxError,AttributeError,IndexError,KeyError,TypeError) as e:
  raise BindingError('source outside accepted decoder grammar') from e

def generate(source):
 code=extract(source)
 meta={'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
  'ast_sha256':hashlib.sha256(json.dumps(code,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
  'program':code,'host_sha256':HOST_SHA256,'control_template_sha256':TEMPLATE_SHA256}
 out='import Nabt.A116UnpackSemantics\n\nnamespace Nabt.A116UnpackSource\nopen A116PackingPythonSemantics A116UnpackSemantics\n'
 out+=f'def sourceSha256 : String := "{meta["source_sha256"]}"\ndef astSha256 : String := "{meta["ast_sha256"]}"\n'
 out+='def extractedCode : A116UnpackSemantics.Code := {\n'
 for k,v in code.items():out+='  '+k+' := '+(str(v) if k=='threshold' else owner.lean_expr(v))+'\n'
 return out+'}\nend Nabt.A116UnpackSource\n',meta


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


MODULES = ['A116Packing', 'A116PackingPythonSemantics', 'A116PackingPythonSource',
           'A116PackingPython', 'A116UnpackSemantics', 'A116UnpackSource',
           'A116UnpackProof', 'A116UnpackCorrectness', 'A116UnpackValue',
           'A116UnpackDeterminism', 'A116UncheckedDecode', 'A116DigitUnique',
           'A116PackedPayload', 'A116Roundtrip']


def bound_inputs(require_compiled=False):
    paths = ['src/nabt/codec.py', 'src/nabt/alphabet.py', 'src/nabt/errors.py',
             'tools/check_a116_packing_refinement.py', 'tools/check_a116_unpack_refinement.py']
    paths += ['formal/Nabt/' + name + '.lean' for name in MODULES]
    if require_compiled:
        paths += ['formal/.lake/build/lib/lean/Nabt/' + name + '.olean' for name in MODULES]
    for path in paths:
        require((ROOT / path).is_file(), 'missing source/build prerequisite: ' + path)
    return {path: sha(ROOT / path) for path in paths}


def verify_source_binding():
    generated, metadata = generate(SOURCE.read_text(encoding='utf-8'))
    require(GENERATED.read_text(encoding='utf-8') == generated,
            'current decoder source differs from Lean source binding')
    packing = owner.verify_source_binding()
    return {
        'schema': 'nabt.a116-unpack-source-binding.v1',
        'status': 'SOURCE_AST_BOUND', **metadata,
        'packing_source_sha256': packing['source_sha256'],
        'extractor_sha256': sha(__file__),
        'packing_extractor_sha256': sha(owner.__file__),
        'theorem': 'Nabt.A116UnpackProof.extracted_actual_loop',
        'roundtrip_theorem': 'Nabt.A116Roundtrip.extracted_pack_unpack_roundtrip',
        'scope': 'Numeric decoder loop and payload roundtrip for finite Fin116 lists; framing, input objects and CPython remain separate.',
        'source_extractor_formally_verified': False,
        'whole_runtime_refinement': False,
        'header_builtin_refinement': False,
        'external_truth_established': False,
        'proof_executed_this_check': False,
    }


def _lean():
    lean = shutil.which('lean')
    require(lean is not None, 'Run this gate through lake env with the pinned Lean toolchain')
    return lean


def check_mutation():
    """An accepted changed decoder must compile, then fail the same proof body."""
    lean = _lean()
    build = ROOT / 'formal/.lake/build/lib/lean/Nabt'
    deps = ['A116Packing', 'A116PackingPythonSemantics', 'A116UnpackSemantics']
    for name in deps + ['A116UnpackProof']:
        require((build / (name + '.olean')).is_file(), 'Build decoder before mutation: ' + name)
    source = SOURCE.read_text(encoding='utf-8')
    mutant = source.replace('buffer = (buffer << 8) | byte',
                            'buffer = (buffer << 7) | byte', 1)
    require(mutant != source and extract(mutant) != extract(source), 'mutation target missing')
    generated, metadata = generate(mutant)
    proof = ROOT / 'formal/Nabt/A116UnpackProof.lean'
    with tempfile.TemporaryDirectory(prefix='nabt-unpack-refinement-') as tmp:
        base = Path(tmp)
        directory = base / 'Nabt'
        directory.mkdir()
        for name in deps:
            shutil.copyfile(build / (name + '.olean'), directory / (name + '.olean'))
        (directory / 'A116UnpackSource.lean').write_text(generated, encoding='utf-8')
        shutil.copyfile(proof, directory / proof.name)
        require(sha(directory / proof.name) == sha(proof), 'mutation altered the proof')
        env = {**os.environ, 'LEAN_PATH': str(base)}
        compiled = subprocess.run(
            [lean, '-j1', '-o', 'Nabt/A116UnpackSource.olean', 'Nabt/A116UnpackSource.lean'],
            cwd=base, env=env, capture_output=True, text=True, timeout=120)
        require(compiled.returncode == 0,
                'mutant source failed before proof: ' + compiled.stdout + compiled.stderr)
        checked = subprocess.run([lean, '-j1', 'Nabt/A116UnpackProof.lean'],
                                 cwd=base, env=env, capture_output=True, text=True, timeout=120)
        diagnostic = checked.stdout + checked.stderr
        require(checked.returncode != 0 and "error: 'change' tactic failed" in diagnostic
                and '(extractedMachine extractedCode).append s byte' in diagnostic
                and 'arithmeticMachine.append s byte' in diagnostic,
                'mutation was not rejected by the decoder refinement theorem: ' + diagnostic)
    return {'status': 'REJECTED_BY_LEAN_REFINEMENT', 'mutation': 'append shift 8 to 7',
            'accepted_mutant_ast_compiled': True, 'mutated_ast_sha256': metadata['ast_sha256'],
            'proof_source_sha256': sha(proof), 'proof_exit_code': checked.returncode,
            'diagnostics': diagnostic}


def _body(cells):
    # Independent whole-integer construction, not buffered encoder transitions.
    value = 0
    for cell in cells:
        value = value * 128 + cell
    return list((value << ((-7 * len(cells)) % 8)).to_bytes((7 * len(cells) + 7) // 8, 'big'))


def comparison_inputs():
    unpack = [{'count': 0, 'body': []}]
    unpack += [{'count': 1, 'body': _body([a])} for a in range(128)]
    unpack += [{'count': 2, 'body': _body([a, b])} for a, b in
               [(0, 0), (0, 115), (115, 0), (115, 115), (116, 0),
                (0, 116), (127, 127), (1, 2), (64, 64)]]
    unpack += [{'count': n, 'body': _body([(i * 29 + n) % 116 for i in range(n)])}
               for n in range(3, 18)]
    roundtrip = [[], [0], [115], [0, 0], [0, 1], [1, 0], [115, 115], [0, 0, 115]]
    roundtrip += [[(i * 29 + n) % 116 for i in range(n)] for n in range(1, 17)]
    return unpack, roundtrip


def comparison_source(unpack, roundtrip):
    fin_list = lambda xs: '[' + ','.join('⟨' + str(x) + ',by decide⟩' for x in xs) + ']'
    lines = ['import Nabt.A116Roundtrip',
             'open Nabt.A116Roundtrip Nabt.A116UnpackSemantics Nabt.A116UnpackSource',
             'def unpackCases : List (Nat × Nat × List (Fin 256)) := [']
    lines += ['  (' + str(i) + ',' + str(c['count']) + ',' + fin_list(c['body']) + '),'
              for i, c in enumerate(unpack)]
    lines += [']', 'def roundtripCases : List (Nat × List (Fin 116)) := [']
    lines += ['  (' + str(i) + ',' + fin_list(c) + '),' for i, c in enumerate(roundtrip)]
    lines += [']', '''def resultFields (result : Result) : String :=
  match result with
  | .ok s => "\\\"kind\\\":\\\"ok\\\",\\\"cells\\\":" ++ toString s.cells ++
      ",\\\"buffer\\\":" ++ toString s.buffer ++ ",\\\"width\\\":" ++ toString s.width
  | .outsideDomain a => "\\\"kind\\\":\\\"OUTSIDE_DOMAIN\\\",\\\"value\\\":" ++ toString a
  | .exhausted => "\\\"kind\\\":\\\"EXHAUSTED\\\""
#eval do
  for (i, count, body) in unpackCases do
    let result := run (extractedMachine extractedCode) count empty body
    IO.println ("{\\\"family\\\":\\\"unpack\\\",\\\"id\\\":" ++ toString i ++ "," ++ resultFields result ++ "}")
  for (i, xs) in roundtripCases do
    let result := run (extractedMachine extractedCode) (List.length xs) empty (packedBytes xs)
    IO.println ("{\\\"family\\\":\\\"roundtrip\\\",\\\"id\\\":" ++ toString i ++
      ",\\\"input\\\":" ++ toString (xs.map Fin.val) ++ ",\\\"body\\\":" ++ toString (packed xs) ++
      "," ++ resultFields result ++ "}")''']
    return '\n'.join(lines) + '\n'


def check_comparison():
    from nabt.codec import pack_cells, unpack_cells, MAGIC, HEADER_SIZE
    from nabt.errors import NabtError
    lean = _lean()
    unpack, roundtrip = comparison_inputs()
    source = comparison_source(unpack, roundtrip)
    build = ROOT / 'formal/.lake/build/lib/lean'
    require((build / 'Nabt/A116Roundtrip.olean').is_file(), 'Build roundtrip before comparison')
    with tempfile.TemporaryDirectory(prefix='nabt-payload-comparison-') as tmp:
        path = Path(tmp) / 'Compare.lean'
        path.write_text(source, encoding='utf-8')
        process = subprocess.run([lean, '-j1', str(path)], cwd=ROOT / 'formal',
                                 env={**os.environ, 'LEAN_PATH': str(build)},
                                 capture_output=True, text=True, timeout=120)
    require(process.returncode == 0, 'Lean comparison failed: ' + process.stdout + process.stderr)
    try:
        rows = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    except json.JSONDecodeError as error:
        raise BindingError('non-JSON Lean comparison output') from error
    require(len(rows) == len(unpack) + len(roundtrip), 'incomplete Lean comparison')
    for i, case in enumerate(unpack):
        body, count = bytes(case['body']), case['count']
        raw = MAGIC + count.to_bytes(4, 'big') + body
        try:
            cells = list(unpack_cells(raw))
            width = 8 * len(body) - 7 * count
            expected = {'kind': 'ok', 'cells': cells,
                        'buffer': int.from_bytes(body, 'big') % (2 ** width), 'width': width}
        except NabtError as error:
            require(error.code == 'OUTSIDE_DOMAIN', 'unexpected frame rejection')
            digits = [(int.from_bytes(body, 'big') // 2 ** (8 * len(body) - 7 * (j + 1))) % 128
                      for j in range(count)]
            expected = {'kind': error.code, 'value': next(x for x in digits if x >= 116)}
        require(rows[i] == {'family': 'unpack', 'id': i, **expected},
                'decoder comparison differs at ' + str(i))
    for i, cells in enumerate(roundtrip):
        encoded = pack_cells(cells)
        decoded = list(unpack_cells(encoded))
        expected = {'family': 'roundtrip', 'id': i, 'input': cells,
                    'body': list(encoded[HEADER_SIZE:]), 'kind': 'ok', 'cells': decoded,
                    'buffer': 0, 'width': (-7 * len(cells)) % 8}
        require(rows[len(unpack) + i] == expected and decoded == cells,
                'roundtrip comparison differs at ' + str(i))
    return {'status': 'FINITE_ACTUAL_LEAN_PYTHON_COMPARISON_PASSED',
            'unpack_cases': len(unpack), 'roundtrip_cases': len(roundtrip),
            'lean_source_sha256': hashlib.sha256(source.encode()).hexdigest(),
            'lean_stdout_sha256': hashlib.sha256(process.stdout.encode()).hexdigest(),
            'lean_exit_code': process.returncode, 'lean_results': rows,
            'codec_sha256': sha(SOURCE), 'whole_runtime_refinement': False,
            'all_inputs_exhausted_by_test': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write-source', action='store_true')
    parser.add_argument('--check-mutation', action='store_true')
    parser.add_argument('--check-comparison', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.write_source:
        GENERATED.write_text(generate(SOURCE.read_text(encoding='utf-8'))[0], encoding='utf-8')
    before = bound_inputs(args.check_mutation or args.check_comparison)
    result = verify_source_binding()
    if args.check_mutation:
        result['mutation'] = check_mutation()
    if args.check_comparison:
        result['comparison'] = check_comparison()
    after = bound_inputs(args.check_mutation or args.check_comparison)
    require(before == after, 'source or compiled inputs changed during this check')
    result['bound_inputs'] = before
    result['bound_inputs_unchanged'] = True
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as handle:
            handle.write(rendered)
    print(rendered, end='')


if __name__ == '__main__':
    main()

