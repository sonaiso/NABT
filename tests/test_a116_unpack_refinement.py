"""Decoder-specific source attacks and independent finite frame checks.

These checks do not prove all CPython inputs or replace the unbounded Lean theorem.
"""
import json
from hashlib import sha256
import random
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import check_a116_unpack_refinement as E
from tools import computed_bridge_successor as S
from nabt.codec import unpack_cells, MAGIC, HEADER_SIZE
from nabt.alphabet import MAX_CELLS
from nabt.errors import NabtError
SOURCE = E.SOURCE.read_text(encoding="utf-8")

def frame(count,body):return MAGIC+count.to_bytes(4,'big')+body

def arithmetic_body(count,body):
 value=int.from_bytes(body,'big');width=8*len(body)
 result=[]
 for i in range(count):
  a=(value//2**(width-7*(i+1)))%128
  if a>=116:return ('OUTSIDE_DOMAIN',a)
  result.append(a)
 return ('ok',tuple(result))

def call(raw):
 try:return ('ok',unpack_cells(raw))
 except NabtError as e:return (e.code,e.status)

class DecoderTests(unittest.TestCase):
 def test_all_single_seven_bit_values(self):
  for a in range(128):
   got=call(frame(1,bytes([a<<1])))
   self.assertEqual(got,('ok',(a,)) if a<116 else ('OUTSIDE_DOMAIN','REJECT'))
 def test_all_two_cell_bit_patterns(self):
  for n in range(128*128):
   body=(n<<2).to_bytes(2,'big');expected=arithmetic_body(2,body)
   got=call(frame(2,body))
   self.assertEqual(got,expected if expected[0]=='ok' else ('OUTSIDE_DOMAIN','REJECT'),n)
 def test_zero_count_and_maximum_count_keep_zeros(self):
  for count in [0,1,7,8,9,4095,4096]:
   self.assertEqual(unpack_cells(frame(count,bytes((7*count+7)//8))),(0,)*count)
 def test_multiple_drain_and_count_cap(self):
  # Seven bytes contain eight cells; the seventh input byte emits two cells.
  for count in range(1,41):
   cells=[(i*29+count)%116 for i in range(count)]
   value=0
   for a in cells:value=value*128+a
   unused=(-7*count)%8;body=(value<<unused).to_bytes((7*count+7)//8,'big')
   self.assertEqual(unpack_cells(frame(count,body)),tuple(cells))
 def test_random_canonical_payloads_agree_with_independent_arithmetic(self):
  rng=random.Random(116)
  for count in range(1,101):
   body=bytearray(rng.randbytes((7*count+7)//8));unused=(-7*count)%8
   body[-1]&=255-((1<<unused)-1)
   expected=arithmetic_body(count,body)
   self.assertEqual(call(frame(count,bytes(body))),expected if expected[0]=='ok' else ('OUTSIDE_DOMAIN','REJECT'))
 def test_type_check_is_exact(self):
  class Sub(bytes):pass
  for value in [None,'',0,True,bytearray(MAGIC),memoryview(MAGIC),Sub(MAGIC)]:
   self.assertEqual(call(value),('INVALID_BYTES','REJECT'))
 def test_frame_and_length_errors(self):
  for raw in [b'',MAGIC, b'XXXXX'+bytes(4)]:self.assertEqual(call(raw),('INVALID_FRAME','REJECT'))
  for raw in [frame(1,b''),frame(0,b'\x00'),frame(2,b'\x00'),frame(1,b'\x00\x00')]:
   self.assertEqual(call(raw),('INVALID_FRAME_LENGTH','REJECT'))
 def test_padding_before_cell_domain(self):
  for count in range(1,8):
   unused=(-7*count)%8
   for bit in range(unused):
    body=bytearray([255]*((7*count+7)//8));body[-1]=(body[-1]>>(unused)<<unused)|(1<<bit)
    self.assertEqual(call(frame(count,bytes(body))),('NON_CANONICAL_PADDING','REJECT'))
 def test_budget_errors_precede_later_frame_checks(self):
  self.assertEqual(call(bytes(HEADER_SIZE+(7*MAX_CELLS+7)//8+1)),('RESOURCE_LIMIT','DEFER'))
  self.assertEqual(call(frame(MAX_CELLS+1,b'')),('RESOURCE_LIMIT','DEFER'))
 def test_current_extraction_regenerates_exact_source(self):
  generated,meta=E.generate(SOURCE)
  self.assertEqual(generated,E.GENERATED.read_text())
  self.assertEqual(meta['program'],E.verify_source_binding()['program'])
 def test_shape_and_host_mutations_rejected(self):
  changes=[('len(result) < count','len(result) <= count'),('bits >= 7 and','bits >= 6 and'),
   ('result.append(validate_cell((buffer >> bits) & 127))','result.append((buffer >> bits) & 127)'),
   ('if body and unused and body[-1]','if False and unused and body[-1]'),
   ('if type(data) is not bytes:','if not isinstance(data, bytes):'),
   ('bits += 8','bits += 9'),('MAGIC = b"NABT\\x01"','MAGIC = b"NABT\\x02"'),
   ('return tuple(result)','return tuple(reversed(result))')]
  for old,new in changes:
   self.assertIn(old,SOURCE)
   with self.assertRaises(E.BindingError,msg=old):E.extract(SOURCE.replace(old,new,1))
 def test_byte_variable_cannot_leak_into_pop_expression(self):
  changed=SOURCE.replace('(buffer >> bits) & 127','byte & 127',1)
  with self.assertRaises(E.BindingError):E.extract(changed)
 def test_accepted_numeric_mutation_changes_extracted_program(self):
  changed=SOURCE.replace('buffer = (buffer << 8) | byte','buffer = (buffer << 7) | byte',1)
  self.assertNotEqual(E.extract(SOURCE),E.extract(changed))
 def test_internal_atom_alias_is_not_a_source_variable(self):
  changed=SOURCE.replace('buffer = (buffer << 8) | byte','buffer = (buffer << 8) | a',1)
  with self.assertRaises(E.BindingError):E.extract(changed)
 def test_syntax_error_normalized(self):
  with self.assertRaises(E.BindingError):E.extract('def unpack_cells(:\n')

 def test_source_binding_never_claims_proof_or_whole_runtime_execution(self):
  result=E.verify_source_binding()
  self.assertEqual(result['status'],'SOURCE_AST_BOUND')
  self.assertEqual(result['roundtrip_theorem'],'Nabt.A116Roundtrip.extracted_pack_unpack_roundtrip')
  for key in ['source_extractor_formally_verified','whole_runtime_refinement',
              'header_builtin_refinement','external_truth_established','proof_executed_this_check']:
   self.assertIs(result[key],False)

 def test_generated_source_tampering_is_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'source.lean'
   path.write_text(E.GENERATED.read_text()+'\n-- changed\n')
   with patch.object(E,'GENERATED',path):
    with self.assertRaises(E.BindingError):E.verify_source_binding()

 def test_recovered_statements_keep_their_single_registry_identity(self):
  root=Path(__file__).resolve().parents[1]
  imported=json.loads((root/'evidence/a116_unpack_roundtrip_v1/source_imports.json').read_text())
  names=[name for row in imported['files'] for name in row['theorems']]
  manifest=json.loads((root/'formal/theorems.json').read_text())['theorems']
  self.assertEqual(len(names),56)
  self.assertEqual(len(set(names)),56)
  self.assertTrue(set(names)<=set(manifest))
  for row in imported['files']:
   name=row['installed_path']
   current=(root/name).read_bytes()
   # The import record is immutable provenance. Admit only the exact registered
   # successor bytes before comparing its retained predecessor with that record.
   retained=S.d30_predecessor_bytes(name,current,root)
   self.assertEqual(sha256(retained).hexdigest(),row['installed_sha256'])

 def test_recovered_source_rejects_unregistered_current_proof_bytes(self):
  root=Path(__file__).resolve().parents[1]
  name='formal/Nabt/A116UnpackProof.lean'
  current=(root/name).read_bytes()
  with self.assertRaisesRegex(ValueError,'Unapproved D30 source or rollback'):
   S.d30_predecessor_bytes(name,current+b' ',root)

 def test_recovered_source_rejects_predecessor_bytes_as_current(self):
  root=Path(__file__).resolve().parents[1]
  name='formal/Nabt/A116UnpackProof.lean'
  current=(root/name).read_bytes()
  predecessor=S.d30_source_bytes(root)[name]
  self.assertNotEqual(current,predecessor)
  with self.assertRaisesRegex(ValueError,'Unapproved D30 source or rollback'):
   S.d30_predecessor_bytes(name,predecessor,root)

 def test_comparison_inventory_preserves_invalid_digits_and_zero_inputs(self):
  unpack,roundtrip=E.comparison_inputs()
  self.assertEqual(len(unpack),153)
  self.assertEqual(len(roundtrip),24)
  self.assertEqual(unpack[0],{'count':0,'body':[]})
  self.assertEqual([row['body'][0]>>1 for row in unpack[1:129]],list(range(128)))
  self.assertIn([],roundtrip)
  self.assertIn([0,0,115],roundtrip)


class UnpackMutationFailureControls(unittest.TestCase):
 def run_stub(self,tmp,responses):
  root=Path(tmp);build=root/'formal/.lake/build/lib/lean/Nabt';build.mkdir(parents=True)
  for name in ['A116Packing','A116PackingPythonSemantics','A116UnpackSemantics','A116UnpackProof']:
   (build/(name+'.olean')).write_bytes(b'explicit fixture, not executable Lean bytecode')
  proof=root/'formal/Nabt/A116UnpackProof.lean';proof.parent.mkdir(parents=True)
  proof.write_bytes((E.ROOT/'formal/Nabt/A116UnpackProof.lean').read_bytes())
  with patch.object(E,'ROOT',root),patch.object(E.shutil,'which',return_value='not-executed-lean'):
   with patch.object(E.subprocess,'run',side_effect=responses):return E.check_mutation()

 def test_failed_mutant_compilation_is_not_refinement_rejection(self):
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaisesRegex(E.BindingError,'mutant source failed before proof'):
    self.run_stub(tmp,[SimpleNamespace(returncode=1,stdout='missing imported module',stderr='')])

 def test_unrelated_proof_failure_is_not_refinement_rejection(self):
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaisesRegex(E.BindingError,'not rejected by the decoder refinement theorem'):
    self.run_stub(tmp,[SimpleNamespace(returncode=0,stdout='',stderr=''),
                      SimpleNamespace(returncode=1,stdout='unknown identifier',stderr='')])

 def test_successful_mutant_proof_cannot_count_as_rejection(self):
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaisesRegex(E.BindingError,'not rejected by the decoder refinement theorem'):
    self.run_stub(tmp,[SimpleNamespace(returncode=0,stdout='',stderr=''),
                      SimpleNamespace(returncode=0,stdout='',stderr='')])

if __name__=='__main__':unittest.main(verbosity=2)
