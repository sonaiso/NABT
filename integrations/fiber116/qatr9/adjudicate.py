"""NABT internal experiment. A grammatical witness never establishes a numerical fact."""
from pathlib import Path
import hashlib, json, re, sys, unicodedata, itertools
D = Path(__file__).resolve().parent
ROOT = next(p for p in D.parents if (p / "src/nabt/data/source_evidence/qatr.txt").is_file())
sys.path[:0] = [str(ROOT/"src"),str(ROOT/"tools/grammar_catalog")]
from fiber116_open import encode,decode
from scope6 import decide,invert

LAW="nabt.qatr-scope.diagnostic.v1"
PIN="2d9241beca1b138187ace8f6782d5eed68f3864f402ec1d5fc90fdeb306ceb9d"
SRC=ROOT/"src/nabt/data/source_evidence/qatr.txt"
REFS={"nun":(89,90),"free":(96,96),"lan":(96,97),"an":(100,101),"lam":(112,114),"conditional":(115,121),"light":(191,193)}
def digest(b):return hashlib.sha256(b).hexdigest()
def sources(raw=None):
    b=SRC.read_bytes() if raw is None else raw
    if digest(b)!=PIN:raise ValueError("Qatr source mismatch")
    lines=b.splitlines(keepends=True)
    out={}
    for key,(a,z) in REFS.items():
        i,j=len(b''.join(lines[:a-1])),len(b''.join(lines[:z]))
        out[key]={"lines":[a,z],"utf8":[i,j],"sha256":digest(b[i:j])}
    return out
EVIDENCE=sources()
ALL=('raf','nasb','jazm')
# These are candidate readings, never a proof that a governor is attached.
G={'unknown':ALL,'free':('raf',),'lam':('jazm',),'lan':('nasb',),'an':('nasb',),
   'knowledge':('raf',),'conjecture':('nasb','raf'),'conditional':('jazm',)}
def moods(g,five=False,nun='unknown'):
    if g not in G or type(five)!=bool or nun not in ['unknown','retained','removed']:raise ValueError("bad analysis")
    return [m for m in G[g] if not five or nun=='unknown' or (m=='raf')==(nun=='retained')]
def clean(w):
    return ''.join(c for c in unicodedata.normalize('NFC',w) if not unicodedata.category(c).startswith('M') and c!='ـ')
def span(text,i,j):
    return {'text':text[i:j],'utf8':[len(text[:i].encode()),len(text[:j].encode())]}
def lex(text):
    return [(clean(m.group()),m.start(),m.end()) for m in re.finditer(r'[\u0621-\u065f\u0670\u0671]+|\d+',text)]
# Explicit external lexical hypotheses, independent of the pinned Arabic grammar.
GROUPS={
 'GT':'تجاوز يتجاوز تتجاوز يتعدى تتعدى يتعد تتعد تخطى يتخطى تتخطى يفوق تفوق يفق يعلو تعلو يعل تعل فاق زاد يزيد تزيد يزد تزد يربو تربو ارتفع يرتفع ترتفع تخطّى يتخط تتخط',
 'GE':'بلغ يبلغ تبلغ وصل يصل تصل استوفى يستوفي تستوفي',
 'LT':'قل يقل تقل نقص ينقص تنقص ينخفض تنخفض انخفض',
 'EQ':'يساوي تساوي يعادل تعادل'}
VERBS={clean(v):op for op,s in GROUPS.items() for v in s.split()}
LABELS={'LT':['أقل من','دون','أدنى من','أصغر من','أقصر من','أخف من','أقل فقط'],
'GT':['أعلى من','أكبر من','فوق','أكثر من','أطول من','أثقل من','ما فوق'],
'GE':['على الأقل','الحد الأدنى','حد أدنى','فأكثر','فصاعدا','أو أكثر','على أدنى تقدير','فما فوق','أكبر من أو يساوي'],
'LE':['على الأكثر','الحد الأعلى','الحد الأقصى','حد أقصى','فأقل','أو أقل','بحد أقصى','فما دون','أقل من أو يساوي']}
NEG={'لم','لن','لا','ألا','ليس','ليست','غير','عدم','دونما','ماعدا'}
SCOPE_RISK=r'(?:نعل[م]|نعرف|نعلم|ندري|يتضح|ثبت|نتأكد|أعرف|أدري|يعرف|نعلم|معلوم|نجهل|يعلم|يفيد|نضمن|يتأكد|أظن|نظن|حسبت|يظن|نحسب|يزعم|يقال|يتبين|يمكن الجزم|ننفي|يصح|يخفى|يستبعد|علمت|ثابت|نتحقق|نتيقن|أدر|يدر|بلغني|يشك|يجهل)'
# Infer a shared, context-local Boolean transition. The four rows are
# labelled semantic examples, not labels extracted from Ibn Hisham.
OBS=[(0,0,0),(0,1,1),(1,0,1),(1,1,0)]
def laws(observations):
    return [tab for tab in itertools.product((0,1),repeat=4) if all(tab[2*n+x]==z for n,x,z in observations)]
def shape(op):
    return tuple(int(decide(op,0,i)=='SUFFICIENT') for i in (-1,0,1))
def derive(op,local_negative,observations=OBS):
    answers={tuple(f[2*int(local_negative)+x] for x in shape(op)) for f in laws(observations)}
    if len(answers)!=1:return None
    code=answers.pop()
    return next((a for a in ('LT','LE','GT','GE','EQ','NE') if shape(a)==code),None)

def profile(t,withdraw=(),*,use_mood=True):
    if not isinstance(t,str) or not 1<=len(t)<=1000:raise ValueError('rule budget')
    tape=encode(t)
    if decode(tape)!=t:raise ValueError('non-canonical surface')
    out=dict(law=LAW,authority='NONE',licensed=False,grammar_refs=[],operator=None,governor='unknown',
             tape_hash=digest(json.dumps(tape,separators=(',',':')).encode()),moods=list(ALL),stages=['A116'])
    def stop(reason):
        out['reason']=reason
        return out
    ts=lex(t);ws=[a for a,_,_ in ts];s=' '.join(ws)
    nums=[i for i,w in enumerate(ws) if w.isdecimal()]
    if len(nums)!=1 or re.search(r'[-+−]\d|\d[.,٫٬/]\d|[؟؛«»]',t):return stop('not_single_integer_rule')
    n=nums[0];out.update(k=int(ws[n]),limit=span(t,*ts[n][1:]))
    def evidence(i,j):return span(t,ts[i][1],ts[j][2])
    # Select lexical anchors, using maximal matching. Multiple readings survive
    # until an independently stated compatibility check.
    hits=[]
    for i,w in enumerate(ws):
        if w in VERBS:hits.append((i,i,VERBS[w],'verb'))
        for op,ls in LABELS.items():
            for pat in ls:
                a=pat.split()
                if ws[i:i+len(a)]==a:hits.append((i,i+len(a)-1,op,'nominal'))
    hits=[h for h in hits if not any(u<=h[0] and v>=h[1] and (u<h[0] or v>h[1]) for u,v,_,_ in hits)]
    out['anchors']=[dict(evidence=evidence(i,j),lexical=op) for i,j,op,_ in hits]
    if not hits:return stop('no_lexical_anchor')
    if len({h[2] for h in hits})!=1 or len(hits)>1 and not (len(hits)==2 and hits[0][2] in {'GT','GE'} and hits[1][3]=='nominal'):
        return stop('competing_anchors')
    i,j,op,kind=hits[0]
    out.update(lexical=op,predicate=evidence(i,j),construction=kind)
    out['stages'].append('LEXICON')
    if 'lexicon' in withdraw:return stop('missing_lexicon')
    neg=[h for h,w in enumerate(ws) if w in NEG or w in {'ولا','ولم','ولن','فلا','فلم','فلن'}]
    if len(neg)==1:
        out['negative']=evidence(neg[0],neg[0])
        out['global_flip']=invert(op)
    else:out['global_flip']=op
    if re.search(r'(?<!\w)(?:إلا|لولا|لو|ربما|ليس|ليست|ما لم|لعل|لعلها|قد|هل|إنما|كأن|أليس|لماذا|ألم)(?!\w)',s) or 'إنّ' in t or 'أنّ' in t or 'أَنَّ' in t or 'أَلَا' in t:
        return stop('competing_scope')
    if re.search(r'(?<!\w)'+SCOPE_RISK+r'(?!\w)',s) or any(w in {'علم','حسب','ظن','أحسب','علمنا','ظننا','حسبنا'} for w in ws):
        return stop('epistemic_or_reported')
    if len(neg)>1:return stop('multiple_negations')
    if i>n and kind=='verb':return stop('unbound_predicate')
    g='unknown';q=None
    if neg:
        h=neg[0];local=ws[h]
        if ws[i] in {'بلغ','وصل','زاد','نقص','قل','فاق','ارتفع','انخفض','استوفى','تخطى'}:return stop('not_inflecting_present')
        if local not in {'لا','ألا','لم','لن'} or h>=i:return stop('unbound_negative')
        middle=ws[h+1:i]
        if middle and not(kind=='nominal' and middle[0] in {'يكون','تكون','يكن','تكن','كان','كانت'} and len(middle)<=7):return stop('nonlocal_negative')
        if not middle and kind!='verb':return stop('unknown_attachment')
        if local in {'لم','لن'}:g='lam' if local=='لم' else 'lan';q=h
        elif local=='ألا' or (h and ws[h-1]=='أن'):
            q=h if local=='ألا' else h-1
            if q==0 or not re.search(r'شرط|يشترط|تشترط|شريطة|يلزم|يتطلب|يقتضي|يلزمه|مطلوب|بشرط|شروط|واجب|ضروري|يجب|على أن|بكون|يراعى|يتعين|يلزم',s):return stop('unproved_source_particle')
            g='an'
        else:
            if h==0 or ws[h-1] in {'كي','حتى','إذ','إن','أن','لم','لن'}:return stop('ambiguous_la')
            g='free';q=h
        out['assumption']='local negative on a scalar predicate'
    elif kind=='verb':
        if i and ws[i-1]=='أن':g='an';q=i-1
        elif i and ws[i-1] in {'إن','متى','مهما'} and ws[i][0] in 'يت' and ws[i] not in {'تجاوز','تخطى'}:g='conditional';q=i-1
        elif ws[i][0] in 'يت' and ws[i] not in {'تجاوز','تخطى'} and i and ws[i-1] in {'إذا','حين','عندما'}:g='free'
    if q is not None:out['governor_span']=evidence(q,neg[0] if neg else q)
    out.update(governor=g,moods=moods(g),grammar_refs=[g] if g!='unknown' else [],polarity='negative' if neg else 'positive')
    if g!='unknown':
        if 'source' in withdraw or 'governor' in withdraw:return stop('withdrawn_governor')
        out['stages'].append('QATR')
        # Only an explicit final mood mark on an ordinary present is restrictive here.
        word=ts[neg[0]+1 if neg else i]
        last=t[word[2]-1]
        if last in 'َُْ' and word[0] in {'يبلغ','تبلغ','يتجاوز','تتجاوز','ينقص','تنقص','يصل','تصل'}:
            m={'َ':'nasb','ُ':'raf','ْ':'jazm'}[last]
            out['moods']=[m] if m in out['moods'] else []
            if not out['moods'] and use_mood:return stop('mood_conflict')
    if g!='unknown' and 'mood' in withdraw:return stop('withdrawn_mood')
    if 'scope' in withdraw:return stop('withdrawn_scope')
    out['stages'].append('SCOPE')
    out['operator']=derive(op,bool(neg))
    return stop('conditional_projection')
def judgment(card,value,*,binding=False):
    if card['reason']=='mood_conflict':return 'CONFLICT'
    if binding is not True or type(value)!=int or card['operator'] is None:return 'DEFER'
    return decide(card['operator'],card['k'],value)
