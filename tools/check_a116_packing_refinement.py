"""Extract the installed seven-bit packing body into a checked Lean program.

The Python parser/extractor, CPython and framing/validation builtins are trust
boundaries. This does not claim whole-runtime equivalence or decoder refinement.
"""
from __future__ import annotations
import argparse
import ast
from copy import deepcopy
from hashlib import sha256
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'src/nabt/codec.py'
GENERATED = ROOT / 'formal/Nabt/A116PackingPythonSource.lean'

class BindingError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise BindingError(message)

TEMPLATE = '''def pack_cells(cells: Iterable[int]) -> bytes:
    values = validate_cells(cells)
    buffer = 0
    bits = 0
    body = bytearray()
    for a in values:
        buffer = 0
        bits += 0
        while bits >= 0:
            bits -= 0
            body.append(0)
            buffer &= 0
    if bits:
        body.append(0)
    return MAGIC + len(values).to_bytes(4, "big") + bytes(body)
'''
def stable_ast(node):
    """Canonical host AST across CPython 3.11/3.12/3.13 empty type-parameter fields."""
    if isinstance(node, ast.AST):
        fields={}
        for name,value in ast.iter_fields(node):
            if name == 'type_params' and not value:
                continue
            fields[name]=stable_ast(value)
        return {'node':type(node).__name__,'fields':fields}
    if isinstance(node,list):return [stable_ast(value) for value in node]
    if isinstance(node,bytes):return {'bytes_hex':node.hex()}
    if node is Ellipsis:return {'ellipsis':True}
    if node is None or type(node) in (str,int,bool,float):return node
    raise BindingError('unsupported host AST constant')


def host_digest(module):
    host=ast.Module(body=[n for n in module.body if not (isinstance(n, ast.FunctionDef) and n.name == 'pack_cells')],type_ignores=[])
    return sha256(json.dumps(stable_ast(host),sort_keys=True,separators=(',',':')).encode()).hexdigest()


HOST_AST_SHA256 = '0ca1535481bc86e027b87e43ba58b2cdbf707a92c40f38b94ab47efd4ec9aac0'

OPS = {ast.Add:'add', ast.Sub:'sub', ast.LShift:'shl', ast.RShift:'shr', ast.BitAnd:'band', ast.BitOr:'bor'}

def expression(node, depth=0, allowed_sub=None, allowed_vars=('buffer', 'bits', 'a')):
    require(depth <= 16, 'expression depth exceeds accepted subset')
    if isinstance(node, ast.Constant):
        require(type(node.value) is int and 0 <= node.value <= 4096, 'bounded natural literal required')
        return ['lit', node.value]
    if isinstance(node, ast.Name):
        require(node.id in allowed_vars, 'unknown or out-of-scope expression variable')
        return [{'buffer':'buffer','bits':'bits','a':'atom'}[node.id]]
    require(isinstance(node, ast.BinOp) and type(node.op) in OPS, 'unsupported numeric expression')
    if isinstance(node.op, ast.Sub):
        require(allowed_sub is not None and ast.dump(node, include_attributes=False) ==
                ast.dump(ast.parse(allowed_sub, mode='eval').body, include_attributes=False),
                'subtraction lacks a proved nonnegative operand contract')
    return [OPS[type(node.op)], expression(node.left, depth+1, allowed_sub, allowed_vars), expression(node.right, depth+1, allowed_sub, allowed_vars)]

def extract(source):
    try:
        module = ast.parse(source)
        require(host_digest(module) == HOST_AST_SHA256,
                'surrounding module changed; review host bindings before extraction')
        functions = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'pack_cells']
        require(len(functions) == 1, 'exactly one pack_cells definition required')
        fn = deepcopy(functions[0])
        if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant) and type(fn.body[0].value.value) is str:
            fn.body.pop(0)
        loop = fn.body[4]
        drain = loop.body[2]
        threshold = drain.test.comparators[0]
        require(isinstance(threshold, ast.Constant) and type(threshold.value) is int and threshold.value == 8, 'loop threshold must be eight')
        require(isinstance(loop.body[1].value, ast.Constant) and type(loop.body[1].value.value) is int and loop.body[1].value.value == 7, 'bit increment must be seven')
        require(isinstance(drain.body[0].value, ast.Constant) and type(drain.body[0].value.value) is int and drain.body[0].value.value == 8, 'bit decrement must be eight')
        code = {
            'append': expression(loop.body[0].value),
            'increment': ['add', ['bits'], expression(loop.body[1].value)],
            'threshold': threshold.value,
            'decrement': ['sub', ['bits'], expression(drain.body[0].value)],
            'emission': expression(drain.body[1].value.args[0]),
            'retain': ['band', ['buffer'], expression(drain.body[2].value, allowed_sub='(1 << bits) - 1')],
            'padding': expression(fn.body[5].body[0].value.args[0], allowed_sub='8 - bits', allowed_vars=('buffer', 'bits')),
        }
        zero = lambda: ast.Constant(value=0)
        loop.body[0].value = zero()
        loop.body[1].value = zero()
        drain.test.comparators[0] = zero()
        drain.body[0].value = zero()
        drain.body[1].value.args[0] = zero()
        drain.body[2].value = zero()
        fn.body[5].body[0].value.args[0] = zero()
        expected = ast.parse(TEMPLATE).body[0]
        require(ast.dump(fn, include_attributes=False) == ast.dump(expected, include_attributes=False),
                'packing control/validation/framing structure changed')
        return code
    except (SyntaxError, AttributeError, IndexError, KeyError, TypeError) as error:
        raise BindingError('source is outside the accepted packing grammar') from error

def lean_expr(code):
    if code[0] == 'lit':
        return f'(.lit {code[1]})'
    if len(code) == 1:
        return '.' + code[0]
    return f'(.{code[0]} {lean_expr(code[1])} {lean_expr(code[2])})'

def generate(source):
    code = extract(source)
    metadata = {'source_sha256':sha256(source.encode()).hexdigest(),
                'ast_sha256':sha256(json.dumps(code,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                'program':code}
    text = 'import Nabt.A116PackingPythonSemantics\n\n/- Generated from accepted codec.py AST; do not hand-edit. -/\nnamespace Nabt.A116PackingPythonSource\nopen Nabt.A116PackingPythonSemantics\n'
    text += f'def pythonSourceSha256 : String := "{metadata["source_sha256"]}"\ndef pythonASTSha256 : String := "{metadata["ast_sha256"]}"\n'
    text += 'def extractedCode : Code := {\n'
    for key, value in code.items():
        text += f'  {key} := {value if key == "threshold" else lean_expr(value)}\n'
    return text + '}\nend Nabt.A116PackingPythonSource\n', metadata

def verify_source_binding():
    generated, metadata = generate(SOURCE.read_text(encoding='utf-8'))
    require(GENERATED.read_text(encoding='utf-8') == generated, 'current packing source differs from Lean source binding')
    return {'schema':'nabt.a116-packing-source-binding.v1', 'status':'SOURCE_AST_BOUND', **metadata,
            'scope':'validated finite A116 lists, packing loop and padding; source extraction and CPython trusted',
            'theorem':'Nabt.A116PackingPython.python_payload_refines',
            'whole_runtime_refinement':False, 'decoder_refinement':False,
            'header_builtin_refinement':False, 'external_truth_established':False}

def check_mutation():
    """An accepted changed program must fail its real Lean refinement proof."""
    lean = shutil.which('lean')
    require(lean is not None, 'Lean must be available for the mutation gate')
    build = ROOT / 'formal/.lake/build/lib/lean/Nabt'
    dependencies = ['A116Packing', 'A116PackingPythonSemantics']
    for name in dependencies + ['A116PackingPython']:
        require((build / (name+'.olean')).is_file(), 'Build Nabt before the mutation gate: '+name)
    source = SOURCE.read_text(encoding='utf-8')
    mutant = source.replace('buffer = (buffer << 7) | a', 'buffer = (buffer << 6) | a', 1)
    require(mutant != source and extract(mutant) != extract(source), 'mutation target missing')
    generated, metadata = generate(mutant)
    with tempfile.TemporaryDirectory(prefix='nabt-packing-refinement-') as tmp:
        base = Path(tmp); directory = base / 'Nabt'; directory.mkdir()
        for name in dependencies:
            shutil.copyfile(build / (name+'.olean'), directory / (name+'.olean'))
        (directory / 'A116PackingPythonSource.lean').write_text(generated, encoding='utf-8')
        shutil.copyfile(ROOT / 'formal/Nabt/A116PackingPython.lean', directory / 'A116PackingPython.lean')
        env = {**os.environ, 'LEAN_PATH': str(base)}
        compiled = subprocess.run([lean, '-j1', '-o', 'Nabt/A116PackingPythonSource.olean',
                                   'Nabt/A116PackingPythonSource.lean'], cwd=base, env=env,
                                  capture_output=True, text=True, timeout=120)
        require(compiled.returncode == 0, 'mutant source failed before proof: '+compiled.stdout+compiled.stderr)
        checked = subprocess.run([lean, '-j1', 'Nabt/A116PackingPython.lean'], cwd=base, env=env,
                                 capture_output=True, text=True, timeout=120)
        diagnostic = checked.stdout+checked.stderr
        require(checked.returncode != 0 and 'error: Tactic `rfl` failed' in diagnostic
                and 'executeOnce extractedCode b w a' in diagnostic and 'pythonStep b w a' in diagnostic,
                'mutation was not rejected by the refinement theorem: '+diagnostic)
    return {'status':'REJECTED_BY_LEAN_REFINEMENT', 'mutation':'append shift 7 to 6',
            'accepted_mutant_ast_compiled':True, 'mutated_ast_sha256':metadata['ast_sha256'],
            'proof_exit_code':checked.returncode, 'diagnostics':diagnostic}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--write-source',action='store_true')
    parser.add_argument('--check-mutation',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.write_source:
        GENERATED.write_text(generate(SOURCE.read_text(encoding='utf-8'))[0],encoding='utf-8')
    result=verify_source_binding()
    if args.check_mutation:
        result['mutation']=check_mutation()
    rendered=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x',encoding='utf-8') as output: output.write(rendered)
    print(rendered,end='')

if __name__ == '__main__':
    main()
