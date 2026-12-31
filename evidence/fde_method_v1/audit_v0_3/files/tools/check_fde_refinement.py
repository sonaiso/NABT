"""Exact restricted Python AST -> Lean program. Extractor/CPython are trusted."""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
KERNEL=ROOT/'src/nabt/cognitive_fde/verified_kernel.py'
EMBEDDED=ROOT/'formal/Nabt/ComputedFDEPythonSource.lean'
FUNCTIONS={'neg':['value'],'conj':['left','right'],'disj':['left','right'],
 'fold':['tree','environment','on_not','on_and','on_or'],'evaluate':['tree','environment']}
class BindingError(ValueError): pass

def require(condition,message):
    if not condition: raise BindingError(message)
def equal(a,b): return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
def expr(source): return ast.parse(source,mode='eval').body

def arguments(fn):
    a=fn.args
    require(not (fn.decorator_list or fn.returns or getattr(fn,'type_params',[]) or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults),'unsupported function form')
    require(all(x.annotation is None for x in a.args),'annotations not in kernel subset')
    return [x.arg for x in a.args]

def project(node,names):
    require(isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name),'pair projection required')
    require(node.value.id in names and isinstance(node.slice,ast.Constant) and type(node.slice.value) is int and node.slice.value in (0,1),'invalid pair projection')
    return {'op':'get','arg':names.index(node.value.id),'bit':node.slice.value}

def bit(node,names):
    if isinstance(node,ast.Subscript): return project(node,names)
    require(isinstance(node,ast.BoolOp) and type(node.op) in (ast.And,ast.Or) and len(node.values)==2,'only binary Boolean and/or permitted')
    return {'op':'and' if isinstance(node.op,ast.And) else 'or','left':bit(node.values[0],names),'right':bit(node.values[1],names)}

def pair(fn):
    require(len(fn.body)==1 and isinstance(fn.body[0],ast.Return),'primitive must be a single return')
    value=fn.body[0].value
    require(isinstance(value,ast.Tuple) and len(value.elts)==2,'primitive returns exactly one pair')
    return [bit(x,FUNCTIONS[fn.name]) for x in value.elts]

def recursive_child(node):
    require(isinstance(node,ast.Call) and equal(node.func,expr('fold')) and not node.keywords and len(node.args)==5,'direct fold call required')
    require(all(equal(x,expr(y)) for x,y in zip(node.args[1:],['environment','on_not','on_and','on_or'])),'recursive callback/environment changed')
    t=node.args[0]
    require(isinstance(t,ast.Subscript) and equal(t.value,expr('tree')) and isinstance(t.slice,ast.Constant) and type(t.slice.value) is int and t.slice.value in (1,2),'recursive argument must be direct child')
    return t.slice.value

def fold_code(fn):
    body=fn.body
    require(len(body)==6 and isinstance(body[0],ast.Assign) and len(body[0].targets)==1 and isinstance(body[0].targets[0],ast.Name) and body[0].targets[0].id=='tag' and equal(body[0].value,expr('tree[0]')),'invalid constructor dispatch')
    branches={}
    for stmt in body[1:5]:
        require(isinstance(stmt,ast.If) and not stmt.orelse and len(stmt.body)==1 and isinstance(stmt.body[0],ast.Return),'one return per branch required')
        test=stmt.test
        require(isinstance(test,ast.Compare) and equal(test.left,expr('tag')) and len(test.ops)==1 and isinstance(test.ops[0],ast.Eq) and len(test.comparators)==1 and isinstance(test.comparators[0],ast.Constant),'constructor equality required')
        name=test.comparators[0].value
        require(type(name) is str and name in ('atom','not','and','or') and name not in branches,'duplicate/unknown constructor')
        branches[name]=stmt.body[0].value
    require(set(branches)=={'atom','not','and','or'},'all constructors required')
    require(equal(branches['atom'],expr('environment[tree[1]]')),'atom lookup changed')
    last=body[-1]
    require(isinstance(last,ast.Raise) and last.cause is None and equal(last.exc,expr('ValueError("unknown formula constructor")')),'invalid rejection path')
    unary=branches['not']
    if isinstance(unary,ast.Call) and equal(unary.func,expr('on_not')):
        require(len(unary.args)==1 and not unary.keywords and recursive_child(unary.args[0])==1,'invalid unary call')
        negate=True
    else:
        require(recursive_child(unary)==1,'invalid unary child'); negate=False
    def binary(node):
        require(isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('on_and','on_or') and len(node.args)==2 and not node.keywords,'binary callback required')
        return {'operation':'conjunction' if node.func.id=='on_and' else 'disjunction',
                'first_is_right':recursive_child(node.args[0])==2,'second_is_right':recursive_child(node.args[1])==2}
    return {'negate_child':negate,'conjunction':binary(branches['and']),'disjunction':binary(branches['or'])}

def extract(source):
    module=ast.parse(source); body=module.body
    if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) and isinstance(body[0].value.value,str): body=body[1:]
    require(all(isinstance(x,ast.FunctionDef) for x in body),'only pure functions at top level')
    require([x.name for x in body]==list(FUNCTIONS),'exact function set/order required')
    funcs={x.name:x for x in body}
    for name,fn in funcs.items(): require(arguments(fn)==FUNCTIONS[name],'parameters changed: '+name)
    e=funcs['evaluate']
    require(len(e.body)==1 and isinstance(e.body[0],ast.Return) and equal(e.body[0].value,expr('fold(tree, environment, neg, conj, disj)')),'evaluate wrapper changed')
    return {'negation':pair(funcs['neg']),'conjunction':pair(funcs['conj']),'disjunction':pair(funcs['disj']),'fold':fold_code(funcs['fold'])}

def lean_bit(code):
    if code['op']=='get': return f"(.get {code['arg']} {code['bit']})"
    return f"(.{'band' if code['op']=='and' else 'bor'} {lean_bit(code['left'])} {lean_bit(code['right'])})"
def lean_pair(code): return '⟨'+', '.join(map(lean_bit,code))+'⟩'
def lean_binary(code): return '⟨.'+code['operation']+', '+str(code['first_is_right']).lower()+', '+str(code['second_is_right']).lower()+'⟩'

def generated_source(source):
    code=extract(source)
    source_sha=hashlib.sha256(source.encode()).hexdigest()
    ast_sha=hashlib.sha256(json.dumps(code,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    output='import Nabt.ComputedFDEPythonSemantics\n\n/- Generated from exact accepted Python AST; do not hand-edit. -/\nnamespace Nabt.ComputedFDEPythonSource\nopen Nabt.ComputedFDEPythonSemantics\n'
    output+=f'def pythonSourceSha256 : String := "{source_sha}"\ndef pythonASTSha256 : String := "{ast_sha}"\n'
    output+='def extractedKernel : KernelCode := {\n'
    for name in ('negation','conjunction','disjunction'): output+=f'  {name} := {lean_pair(code[name])}\n'
    f=code['fold']; output+='  fold := ⟨'+str(f['negate_child']).lower()+', '+lean_binary(f['conjunction'])+', '+lean_binary(f['disjunction'])+'⟩\n}\nend Nabt.ComputedFDEPythonSource\n'
    return output,{'source_sha256':source_sha,'ast_sha256':ast_sha,'extracted_program':code}

def verify_source_binding():
    generated,receipt=generated_source(KERNEL.read_text())
    require(EMBEDDED.read_text()==generated,'current Python AST/source differs from compiled Lean source binding')
    return {'schema':'nabt.fde.python-binding.v1','status':'SOURCE_AST_BOUND',**receipt,
            'formal_module':'Nabt.ComputedFDEPython','formal_theorem':'Nabt.ComputedFDEPython.python_evaluate_refines_fde',
            'scope':'accepted pure Python subset; arbitrary finite well-formed formulas; trusted extractor and CPython',
            'full_python_plumbing_refinement':False}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--write-source',action='store_true'); parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.write_source:
        generated,_=generated_source(KERNEL.read_text()); EMBEDDED.write_text(generated)
    receipt=verify_source_binding()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True); args.output.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))
if __name__=='__main__': main()
