"""Bounded binary/carrier and hard-mask contracts; no learned model here."""
from copy import deepcopy
from hashlib import sha256
import math
import re

from nabt.alphabet import ALPHABET_ID, CARRIERS, HARAKAT, MAX_SOURCE_BYTES, parse_word, render_word
from nabt.codec import pack_cells, unpack_cells, encode_cells, decode_number
from nabt.errors import NabtError, resource_limit
from .fde import FDEValue, T

MAX_CANDIDATES=128
MAX_CONSTRAINTS=32
COMPLETENESS_ID='framework.demo.closed-pair.v1'
_CLOSED_RAW=b'alpha|beta'
_CLOSED={'id':COMPLETENESS_ID,'source_id':'framework:authored-closed-pair:v1',
 'source_sha256':sha256(_CLOSED_RAW).hexdigest(),'raw_utf8':_CLOSED_RAW.decode(),
 'candidate_ids':['alpha','beta'],'authority':'AUTHORED_FINITE_DEMONSTRATION_ONLY',
 'general_lexical_completeness':False}


def _identity(source_id):
 if type(source_id) is not str or not source_id or len(source_id)>256:
  raise NabtError('INVALID_SOURCE_ID','A bounded explicit source ID is required')


def _span(text,start,end,offsets):
 return {'start_char':start,'end_char':end,'start_byte':offsets[start],
  'end_byte':offsets[end],'raw_text':text[start:end],
  'raw_hex':text[start:end].encode().hex()}


def phi(raw,*,source_id):
 """Preserve bytes, reuse A116's exact word reader, and expose missing bridges."""
 _identity(source_id)
 if type(raw) is not bytes: raise NabtError('INVALID_BYTES','Phi requires exact bytes')
 if len(raw)>MAX_SOURCE_BYTES: raise resource_limit('Phi byte budget exceeded',maximum_bytes=MAX_SOURCE_BYTES)
 try: text=raw.decode('utf-8',errors='strict')
 except UnicodeDecodeError as error:
  raise NabtError('INVALID_UTF8','Source bytes are not strict UTF-8',details={'start_byte':error.start,'end_byte':error.end}) from error
 if text.encode('utf-8',errors='strict')!=raw: raise NabtError('ROUNDTRIP_FAILURE','UTF-8 identity failed')
 offsets=[0]
 for char in text: offsets.append(offsets[-1]+len(char.encode()))
 scalars=[{**_span(text,i,i+1,offsets),'codepoint':f'U+{ord(char):04X}'} for i,char in enumerate(text)]
 segments=[];candidates=[];requirements=[];rejected=False
 for match in re.finditer(r'\s+|\S+',text):
  start,end=match.span();word=match.group();span=_span(text,start,end,offsets)
  if word.isspace(): segments.append({'kind':'BOUNDARY','span':span});continue
  row={'id':f'{source_id}:{offsets[start]}:{offsets[end]}','span':span,'representation_kind':'IDENTITY_ONLY'}
  try:
   cells=parse_word(word);packed=pack_cells(cells);number=encode_cells(cells)
   if render_word(cells)!=word or unpack_cells(packed)!=cells or decode_number(number)!=cells:
    raise NabtError('ROUNDTRIP_FAILURE','Existing A116 codec identity failed')
   row.update(status='A116_EXACT',alphabet_id=ALPHABET_ID,cells=list(cells),packed_hex=packed.hex(),
    number={'radix':16,'digits':format(number,'x')},roundtrip_verified=True)
  except NabtError as error:
   if error.code=='RESOURCE_LIMIT': raise
   row.update(status=error.status,error=error.as_dict(),cells=None,packed_hex=None,number=None)
   rejected=rejected or error.status=='REJECT'
   local=[]
   for i,char in enumerate(word):
    if char in CARRIERS and (i+1==len(word) or word[i+1] not in HARAKAT):
     local.append({'kind':'EXPLICIT_VOCALIZATION_REQUIRED','carrier':char,'span':_span(text,start+i,start+i+1,offsets)})
    elif char not in CARRIERS and char not in HARAKAT:
     local.append({'kind':'ORTHOGRAPHIC_OR_CARRIER_BRIDGE_REQUIRED','codepoint':f'U+{ord(char):04X}',
      'span':_span(text,start+i,start+i+1,offsets)})
   if not local: local=[{'kind':'SOURCE_REPRESENTATION_REPAIR_REQUIRED','owner_error':error.code,'span':span}]
   requirements.extend(local);row['carrier_requirements']=local
  row['semantic_residuals']=[{'kind':kind,'status':'UNRESOLVED','witness':None}
   for kind in ('LEXICAL_ROOT_BRIDGE_REQUIRED','MORPHOLOGICAL_BRIDGE_REQUIRED','INFLECTION_CONTEXT_BRIDGE_REQUIRED')]
  row['root']=None;row['morphology']=None;row['inflection']=None
  candidates.append(row);segments.append({'kind':'WORD','span':span,'candidate_id':row['id']})
 if not candidates: requirements.append({'kind':'NONEMPTY_WORD_SOURCE_REQUIRED'})
 status='REJECT' if rejected else ('DEFER' if requirements else 'CARRIER_IDENTITY_VERIFIED')
 return {'schema':'nabt.binary-carrier-contract.v1','status':status,
  'source':{'source_id':source_id,'sha256':sha256(raw).hexdigest(),'raw_hex':raw.hex(),
   'raw_text':text,'byte_length':len(raw),'utf8_roundtrip_verified':True},
  'scalars':scalars,'segments':segments,'candidates':candidates,'carrier_requirements':requirements,
  'root_inferred_from_bits':False,'semantic_completion_established':False,
  'neural_model_executed':False,'scope':'EXACT_UTF8_AND_FINITE_A116_CARRIER_IDENTITIES_ONLY'}


GUARD_NAMES=frozenset({'compat','condition','no_preventer','time','evidence'})


def absence_of_preventer(preventer):
 if not isinstance(preventer,FDEValue): raise NabtError('INVALID_FDE_VALUE','Typed FDE evidence value required')
 return preventer.neg()


def _validated(logits,candidates):
 if type(logits) not in (list,tuple) or type(candidates) not in (list,tuple) or len(logits)!=len(candidates):
  raise NabtError('INVALID_CANDIDATE_SHAPE','Logits and candidate lists must have equal length')
 if len(candidates)>MAX_CANDIDATES: raise resource_limit('Candidate budget exceeded',maximum=MAX_CANDIDATES)
 rows=[];seen=set()
 for value,candidate in zip(logits,candidates):
  if type(value) not in (int,float): raise NabtError('INVALID_LOGIT','A real finite numeric logit is required')
  try: score=float(value)
  except (ValueError,OverflowError) as error: raise NabtError('INVALID_LOGIT','Unrepresentable logit') from error
  if not math.isfinite(score): raise NabtError('INVALID_LOGIT','Nonfinite logits are rejected')
  if type(candidate) is not dict or set(candidate)!={'id','constraints'}:
   raise NabtError('INVALID_CANDIDATE','Only id and explicit constraints are accepted')
  identity=candidate['id'];constraints=candidate['constraints']
  if type(identity) is not str or not identity or len(identity)>256 or identity in seen:
   raise NabtError('INVALID_CANDIDATE_ID','Candidate IDs must be bounded and distinct')
  seen.add(identity)
  if type(constraints) is not dict or set(constraints)!=GUARD_NAMES:
   raise NabtError('INVALID_CONSTRAINTS','Exact guards compat/condition/no_preventer/time/evidence are mandatory')
  aggregate=T;values={}
  for key in sorted(GUARD_NAMES):
   evidence=constraints[key]
   if not isinstance(evidence,FDEValue): raise NabtError('INVALID_CONSTRAINTS','Each guard requires an existing FDEValue')
   aggregate=aggregate.conj(evidence);values[key]={'t':evidence.t,'f':evidence.f,'name':evidence.name}
  rows.append({'id':identity,'logit':score,'constraints':values,
   'fde':aggregate.name,'state':{'T':'ADMITTED','F':'REJECTED','N':'DEFERRED','B':'CONFLICT'}[aggregate.name],
   'probability':0.0,'all_constraints_T':all(v['name']=='T' for v in values.values())})
 return rows


def hard_mask(logits,candidates):
 """Pure finite scoring interface. FDE gates admission; scores never prove it."""
 rows=_validated(logits,candidates);admitted=[row for row in rows if row['fde']=='T']
 if admitted:
  maximum=max(row['logit'] for row in admitted)
  weights=[math.exp(row['logit']-maximum) for row in admitted];total=sum(weights)
  for row,weight in zip(admitted,weights): row['probability']=weight/total
 status='ADMITTED' if admitted else ('CONFLICT' if any(row['fde']=='B' for row in rows) else 'DEFER')
 return {'schema':'nabt.fde-hard-mask.v1','status':status,'candidates':rows,
  'admitted':[row['id'] for row in admitted],
  'rejected':[row['id'] for row in rows if row['fde']=='F'],
  'deferred':[row['id'] for row in rows if row['fde']=='N'],
  'conflicting':[row['id'] for row in rows if row['fde']=='B'],
  'ranked_admitted':[row['id'] for row in sorted(admitted,key=lambda row:-row['logit'])],
  'score_is_proof':False,'neural_model_executed':False,'weights_updated':False,
  'conditional_on_supplied_constraints':True,
  'normalization_scope':'T_CANDIDATES_ONLY; no T means all probabilities zero'}


def completeness_record(identity):
 if type(identity) is not str or identity!=COMPLETENESS_ID:
  raise NabtError('UNKNOWN_COMPLETENESS_CERTIFICATE','No installed candidate-space certificate for this ID')
 return deepcopy(_CLOSED)


def adjudicate_candidates(logits,candidates,*,source_id,source_sha256,completeness_id=None):
 _identity(source_id)
 if type(source_sha256) is not str or re.fullmatch('[0-9a-f]{64}',source_sha256) is None:
  raise NabtError('INVALID_SOURCE_DIGEST','Exact lowercase SHA-256 source identity is required')
 mask=hard_mask(logits,candidates);certificate=None
 if completeness_id is not None:
  certificate=completeness_record(completeness_id)
  if (source_id!=certificate['source_id'] or source_sha256!=certificate['source_sha256'] or
   sorted(row['id'] for row in mask['candidates'])!=sorted(certificate['candidate_ids'])):
   raise NabtError('COMPLETENESS_BINDING_MISMATCH','Fixed completeness does not cover this source/candidate space')
 admitted=mask['admitted'];unresolved=mask['deferred']+mask['conflicting']
 if not admitted: status=mask['status']
 elif len(admitted)>1: status='AMBIGUOUS'
 elif certificate is not None and not unresolved and next(row for row in mask['candidates'] if row['id']==admitted[0])['all_constraints_T']:
  status='VERIFIED_UNIQUE'
 else: status='CONDITIONAL_UNIQUE'
 return {'schema':'nabt.candidate-adjudication.v1','status':status,'mask':mask,
  'unique_among_admitted':admitted[0] if len(admitted)==1 else None,
  'unresolved_alternatives':unresolved,'source_id':source_id,'source_sha256':source_sha256,
  'candidate_space_certificate':certificate,'candidate_space_complete':certificate is not None,
  'open_requirements':([] if certificate else ['SOURCE_BOUND_CANDIDATE_SPACE_COMPLETENESS_REQUIRED'])+
   (['UNRESOLVED_ALTERNATIVES_REQUIRE_EVIDENCE'] if unresolved else []),
  'conditional_on_supplied_constraints':True,'within_installed_fixture':certificate is not None,
  'completeness_establishes_guard_truth':False,
  'semantic_scope':'Supplied FDE constraints remain premises; installed completeness covers only its authored finite demonstration.',
  'scores_establish_uniqueness':False,'general_arabic_verified':False,
  'neural_model_executed':False,'world_truth_established':False}
