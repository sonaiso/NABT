"""Occurrence-bound UTF-8 transport and an explicit-mark A116 profile.
No inferred vowels, global normalization, arbitrary subwords or semantic license.
Cells alone do not restore the source. No v1 packet codec is used here.
"""
from hashlib import sha256
import json
from .alphabet import (ALPHABET_ID, CARRIERS, HARAKAT, MAX_CELLS,
                       MAX_SOURCE_BYTES, cell_id, validate_cells)
from .bridges import (MASHRU_ALPHABET_ID, NABT_NUMBER_CODEC,
                      get_alphabet, convert_cells, encode_bytes)
from .codec import encode_cells

# Reviewed prototype provenance, not a proof or external authority.
PROTOTYPE_SHA256='fbf03aa4207163b23bf089d8358e117cb570b8e67c5a1e192b1565c3039009b9'
IMPLEMENTATION_ID='nabt.lafz-raw-cells.v2' 
PROFILE_ID='lafz.raw-explicit-mark.v2'
SCHEMA='lafz.raw-cells.receipt.v2'
NABT_ID=ALPHABET_ID
MASHRU_ID=MASHRU_ALPHABET_ID
ALPHABETS={NABT_ID:''.join(CARRIERS),MASHRU_ID:''.join(get_alphabet(MASHRU_ID).carriers)}
MARKS=''.join(HARAKAT)
SHADDA='ّ'
SEATS='أإؤئ'
DECOMPOSED={('ا','ٔ'):'أ',('ا','ٕ'):'إ',('و','ٔ'):'ؤ',('ي','ٔ'):'ئ'}
# A finite tailored profile, not all Unicode extended grapheme clusters.
PROFILE_MARKS=frozenset('ًٌٍَُِّْٰٕٓٔ')
MAX_BYTES=MAX_SOURCE_BYTES
MAX_OCCURRENCES=128
MAX_CLUSTERS=MAX_CELLS
MAX_OUTPUT_CELLS=MAX_CELLS
class ProjectionError(ValueError):
    def __init__(self,code,status='REJECT'):
        self.code,self.status=code,status
        super().__init__(code)
def require(condition,code,status='REJECT'):
    if not condition:raise ProjectionError(code,status)
def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def digest(raw):return sha256(raw).hexdigest()
def profile():
    return {'id':PROFILE_ID,'alphabets':dict(ALPHABETS),'states':['fatha','damma','kasra','sukun'],
        'harakat':MARKS,'normalization':'NO_GLOBAL_NORMALIZATION',
        'grapheme_scope':'FINITE_PROFILE_BASE_PLUS_LISTED_MARKS; NOT_GENERAL_UAX29',
        'profile_marks':''.join(sorted(PROFILE_MARKS)),'hamza_seats':SEATS,
        'decompositions':[[a,b,c] for (a,b),c in DECOMPOSED.items()],
        'shadda':'requires one explicit short vowel; emits same carrier+sukun then carrier+vowel',
        'no_missing_mark_default':True,'occurrence_boundaries':'CALLER_SUPPLIED_EXACT_UTF8_BYTE_SPANS',
        'ta_marbuta_maqsura_madda_wasl_tanwin':'DEFER_REQUIRES_READING_RULE',
        'semantic_authority':'NONE','phonetic_or_morphological_license':False,
        'max_bytes':MAX_BYTES,'max_occurrences':MAX_OCCURRENCES,'max_clusters':MAX_CLUSTERS,'max_output_cells_per_occurrence':MAX_OUTPUT_CELLS}
def profile_digest():return digest(canonical(profile()))
def _nat(value,maximum):
    require(type(value) is int and 0<=value<=maximum,'INVALID_BOUND')
    return value
def _label(value):
    require(type(value) is str and 0<len(value)<=256 and value.strip()==value and all(ord(c)>=32 for c in value),'INVALID_IDENTITY')
    try:value.encode('utf-8','strict')
    except UnicodeError as exc:raise ProjectionError('INVALID_IDENTITY') from exc
    return value
def codepoints(raw):
    require(type(raw) is bytes,'RAW_BYTES_REQUIRED')
    require(len(raw)<=MAX_BYTES,'SOURCE_RESOURCE_LIMIT','RESOURCE_LIMIT')
    try:text=raw.decode('utf-8','strict')
    except UnicodeError as exc:raise ProjectionError('INVALID_UTF8') from exc
    out=[];position=0
    for index,char in enumerate(text):
        width=len(char.encode('utf-8'))
        out.append({'index':index,'scalar':ord(char),'char':char,'byte_start':position,'byte_end':position+width})
        position+=width
    return text,out
def _clusters(points):
    result=[]
    for point in points:
        if result and point['char'] in PROFILE_MARKS:result[-1].append(point)
        else:result.append([point])
    return result

def project_cluster(text):
    """Finite token-level kernel; byte decoder and span validation are separate."""
    require(type(text) is str and len(text)<=MAX_BYTES,'INVALID_CLUSTER')
    rules=[];needs=[]
    if not text:return {'status':'DEFER','needs':['EMPTY_CLUSTER'],'rules':[],'cells':None,'normalized_text':None}
    base=text[0];marks=list(text[1:]);display_base=base
    if base in PROFILE_MARKS:needs.append('MARK_WITHOUT_BASE')
    if any(mark not in PROFILE_MARKS for mark in marks):needs.append('INVALID_PROFILE_CLUSTER')
    hamza=[m for m in marks if m in 'ٕٔ']
    if hamza:
        if len(hamza)==1 and (base,hamza[0]) in DECOMPOSED:
            display_base=DECOMPOSED[(base,hamza[0])];base='ء';marks.remove(hamza[0]);rules.append('EXPLICIT_HAMZA_DECOMPOSITION')
        else:needs.append('UNSUPPORTED_OR_CONFLICTING_HAMZA_DECOMPOSITION')
    elif base in SEATS:base='ء';rules.append('HAMZA_SEAT_IDENTITY_FOLD')
    special={'ة':'TA_MARBUTA_READING_RULE','ى':'MAQSURA_READING_RULE','آ':'MADDA_READING_RULE','ٱ':'WASL_READING_RULE','ـ':'TATWIL_READING_RULE'}
    if base in special:needs.append(special[base])
    elif base not in ALPHABETS[NABT_ID]:needs.append('UNSUPPORTED_CARRIER')
    if any(m in 'ًٌٍ' for m in marks):needs.append('TANWIN_READING_RULE')
    if any(m not in MARKS+SHADDA for m in marks):needs.append('UNSUPPORTED_DIACRITIC_RULE')
    vowels=[m for m in marks if m in MARKS];shadda=marks.count(SHADDA)
    if not vowels:needs.append('MISSING_EXPLICIT_STATE')
    elif len(vowels)>1:needs.append('CONFLICTING_EXPLICIT_STATES')
    if shadda>1:needs.append('REPEATED_SHADDA')
    if shadda and vowels==['ْ']:needs.append('SHADDA_SUKUN_POLICY_REQUIRED')
    if needs:return {'status':'DEFER','needs':list(dict.fromkeys(needs)),'rules':rules,'cells':None,'normalized_text':None}
    state=MARKS.index(vowels[0]);states=([3] if shadda else [])+[state]
    rules.append('SHADDA_WITH_EXPLICIT_SHORT_VOWEL' if shadda else 'EXPLICIT_MARK')
    nabt_cells=validate_cells(cell_id(base,s) for s in states)
    cells={NABT_ID:list(nabt_cells),MASHRU_ID:list(convert_cells(nabt_cells,NABT_ID,MASHRU_ID))}
    return {'status':'PROJECTED_LOCAL','needs':[],'rules':rules,'canonical_carrier':base,'display_base':display_base,
        'state':state,'shadda':bool(shadda),'cells':cells,'normalized_text':base+(SHADDA if shadda else '')+vowels[0]}

def _transport(cells):
    values=validate_cells(cells[NABT_ID])
    codec='nabt.utf8-pairs.nabt.v1'
    return {'alphabet_id':NABT_ID,'number_codec':NABT_NUMBER_CODEC,
        'number_hex':hex(encode_cells(values)),'byte_codec':codec,
        'utf8_pairs_hex':encode_bytes(values,codec).hex(),'authority':'ENCODING_ONLY'}

def project(raw, *, source_id, source_version, occurrences, profile_id=PROFILE_ID):
    """Explicit occurrences are {id, byte_start, byte_end}. Unselected bytes stay
    residuals. Partial cells are never exposed as a complete occurrence reading.
    """
    require(profile_id==PROFILE_ID and type(profile_id) is str,'UNKNOWN_PROFILE')
    _label(source_id);_label(source_version)
    text,points=codepoints(raw)
    require(type(occurrences) in (list,tuple),'OCCURRENCE_LIST_REQUIRED')
    require(len(occurrences)<=MAX_OCCURRENCES,'OCCURRENCE_RESOURCE_LIMIT','RESOURCE_LIMIT')
    boundaries={p['byte_start']:p['index'] for p in points};boundaries[len(raw)]=len(points)
    clusters=_clusters(points)
    require(len(clusters)<=MAX_CLUSTERS,'CLUSTER_RESOURCE_LIMIT','RESOURCE_LIMIT')
    cluster_bounds={p[0]['byte_start'] for p in clusters}|{len(raw)}
    specs=[];previous=0;identities=set()
    for item in occurrences:
        require(type(item) is dict and set(item)=={'id','byte_start','byte_end'},'INVALID_OCCURRENCE_FIELDS')
        name=_label(item['id']);a=_nat(item['byte_start'],len(raw));b=_nat(item['byte_end'],len(raw))
        require(a<b and a>=previous,'EMPTY_OVERLAPPING_OR_UNSORTED_OCCURRENCE')
        require(a in boundaries and b in boundaries,'OCCURRENCE_SPLITS_UTF8_SCALAR')
        require(a in cluster_bounds and b in cluster_bounds,'OCCURRENCE_SPLITS_PROFILE_GRAPHEME')
        require(name not in identities,'DUPLICATE_OCCURRENCE_ID');identities.add(name)
        specs.append(dict(item));previous=b
    source_sha=digest(raw)
    request={'source_id':source_id,'source_version':source_version,'profile_id':profile_id,'occurrences':specs}
    graphemes=[]
    for index,group in enumerate(clusters):
        a,b=group[0]['byte_start'],group[-1]['byte_end']
        graphemes.append({'id':index,'byte_start':a,'byte_end':b,'cp_start':group[0]['index'],
            'cp_end':group[-1]['index']+1,'text':raw[a:b].decode('utf-8'),'raw_hex':raw[a:b].hex()})
    reports=[];trace=[];residuals=[];cursor=0
    for item in specs:
        a,b=item['byte_start'],item['byte_end']
        if cursor<a:residuals.append({'kind':'UNSELECTED_SOURCE','byte_start':cursor,'byte_end':a,'raw_hex':raw[cursor:a].hex()})
        selected=[g for g in graphemes if a<=g['byte_start'] and g['byte_end']<=b]
        atoms=[];needs=[];cells={key:[] for key in ALPHABETS}
        occurrence_key=digest(canonical({'source_sha256':source_sha,'source_id':source_id,'source_version':source_version,'profile_sha256':profile_digest(),**item}))
        for grapheme in selected:
            local=project_cluster(grapheme['text'])
            atom={'grapheme_id':grapheme['id'],'byte_span':[grapheme['byte_start'],grapheme['byte_end']],
                'cp_span':[grapheme['cp_start'],grapheme['cp_end']],**local}
            atoms.append(atom)
            trace.append({'occurrence_key':occurrence_key,'occurrence_id':item['id'],'grapheme_id':grapheme['id'],
                'input_raw_hex':grapheme['raw_hex'],'input_text':grapheme['text'],
                'byte_span':atom['byte_span'],'cp_span':atom['cp_span'],'operation':local['rules'],
                'status':local['status'],'output_cells':local['cells'],'normalized_text':local['normalized_text'],'needs':local['needs']})
            if local['status']=='DEFER':
                needs.extend({'grapheme_id':grapheme['id'],'requirement':need} for need in local['needs'])
                residuals.append({'kind':'UNPROJECTED_GRAPHEME','occurrence_id':item['id'],**grapheme,'needs':local['needs']})
            else:
                for key in cells:
                    cells[key].extend(local['cells'][key])
                    require(len(cells[key])<=MAX_OUTPUT_CELLS,'CELL_RESOURCE_LIMIT','RESOURCE_LIMIT')
        reports.append({**item,'key':occurrence_key,'cp_start':boundaries[a],'cp_end':boundaries[b],
            'source_text':raw[a:b].decode('utf-8'),'status':'DEFER' if needs else 'PROJECTED_LOCAL',
            'cells':None if needs else cells,'nabt_transport':None if needs else _transport(cells),
            'partial_cells_are_not_a_complete_reading':True,
            'atoms':atoms,'needs':needs,'normalized_text':None if needs else ''.join(atom['normalized_text'] for atom in atoms)})
        cursor=b
    if cursor<len(raw):residuals.append({'kind':'UNSELECTED_SOURCE','byte_start':cursor,'byte_end':len(raw),'raw_hex':raw[cursor:].hex()})
    return {'schema':SCHEMA,'implementation':IMPLEMENTATION_ID,
        'prototype_sha256':PROTOTYPE_SHA256,'request':request,'profile':profile(),'profile_sha256':profile_digest(),
        'source':{'raw_hex':raw.hex(),'sha256':source_sha,'byte_length':len(raw),'text':text},
        'codepoints':points,'profile_graphemes':graphemes,'occurrences':reports,'Trace':trace,'Residuals':residuals,
        'status':'PROJECTED_LOCAL' if reports and all(x['status']=='PROJECTED_LOCAL' for x in reports) else 'DEFER',
        'scope':'DECLARED_OCCURRENCES_ONLY','source_fully_selected':bool(specs) and not any(r['kind']=='UNSELECTED_SOURCE' for r in residuals),
        'authority':'ENCODING_ONLY','formal_status':'UNVERIFIED','external_truth_established':False,
        'general_unicode_grapheme_conformance':False,'general_python_lean_refinement':False,
        'morphological_license':False,'semantic_authority':'NONE','ntp_native_receipt':False}

def restore(receipt):
    """Restore retained bytes after full replay, not from cells alone."""
    require(type(receipt) is dict and type(receipt.get('source')) is dict,'INVALID_RECEIPT')
    source=receipt['source'];hexed=source.get('raw_hex')
    require(type(hexed) is str and len(hexed)<=MAX_BYTES*2 and len(hexed)%2==0,'INVALID_RAW_HEX')
    try:raw=bytes.fromhex(hexed)
    except ValueError as exc:raise ProjectionError('INVALID_RAW_HEX') from exc
    require(raw.hex()==hexed,'NONCANONICAL_RAW_HEX')
    request=receipt.get('request')
    require(type(request) is dict and set(request)=={'source_id','source_version','profile_id','occurrences'},'INVALID_REQUEST')
    expected=project(raw,**request)
    try:valid=canonical(receipt)==canonical(expected)
    except (TypeError,ValueError,UnicodeError):valid=False
    require(valid,'RECEIPT_REPLAY_MISMATCH')
    return raw

def verify_receipt(receipt, raw, *, source_id, source_version, occurrences, profile_id=PROFILE_ID):
    """Independent raw request required; a source hash is not source authenticity."""
    try:return canonical(receipt)==canonical(project(raw,source_id=source_id,source_version=source_version,occurrences=occurrences,profile_id=profile_id))
    except (ProjectionError,TypeError,ValueError,UnicodeError):return False
