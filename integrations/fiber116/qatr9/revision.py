"""Second pass. Preserve v1's observed errors and never claim the reused rows are held out."""
from adjudicate import profile,span,lex,encode,digest,derive,moods
import json,re
FEMININE={'تجاوزت':'تجاوز','فاقت':'فاق','بلغت':'بلغ','وصلت':'وصل','زادت':'زاد','نقصت':'نقص','قلت':'قل','تخطت':'تخطى','انخفضت':'انخفض','ارتفعت':'ارتفع'}
def revised(t):
    x=profile(t)
    words=lex(t)
    ws=[u[0] for u in words]
    s=' '.join(ws)
    def stop(cause):
        return dict(x,operator=None,reason=cause,revision=2)
    # Disjunctive or conjunctive licensing paths cannot be collapsed to an inequality.
    if re.search(r'(?<!\w)(?:أو|وإلا|وأن|وإذا|وإن|وكذلك|وكان|ومع|وحصل|وقد|فقد|فربما|وبشرط|ويكون|وهو|وهي|ويوجد|وكانت|شرطين|ما لم|مع|طالما|يحتمل|ليس|غير أن)(?!\w)',s.replace('من غير أن','').replace('أو أكثر','').replace('أو أقل','').replace('أو يساوي','')):
        return stop('additional_path_or_unresolved')
    if not x.get('limit'):return stop('no_threshold')
    n=next(i for i,w in enumerate(ws) if w.isdecimal())
    if any(w.startswith('و') and len(w)>2 for w in ws[n+2:]):return stop('possible_conjunct')
    if x['reason'] in ('epistemic_or_reported','competing_scope','multiple_negations','mood_conflict'):return stop(x['reason'])
    def shifted(a,b,v,reason):
        # This re-parsing uses v only to infer the conditional lexical relation.
        # Its synthetic offsets must never be substituted for original positions.
        if not v['operator']:return stop(v['reason'])
        return dict(x,operator=v['operator'],revision=2,reason=reason,
           repair_witness=span(t,words[a][1],words[b][2]),
           repaired_lexical=v['lexical'],governor='an' if reason=='min_ghayr_an' else 'unknown',
           moods=moods('an' if reason=='min_ghayr_an' else 'unknown'),
           grammar_refs=['an'] if reason=='min_ghayr_an' else [],
           polarity='negative' if reason=='min_ghayr_an' else 'positive',
           stages=['A116','LEXICON']+(['QATR'] if reason=='min_ghayr_an' else [])+['SCOPE'])
    for i,(w,a,b) in enumerate(words):
        if w in FEMININE and x['reason']=='no_lexical_anchor' and i<n:
            if any(word in {'لم','لن','ألا','لا','غير'} for word in ws):return stop('unresolved_negation')
            return shifted(i,i,profile(t[:a]+FEMININE[w]+t[b:]),'feminine_past')
        if ws[i:i+3]==['من','غير','أن'] and i+3<n and 'أنّ' not in t:
            if not x.get('predicate') or x['predicate']['utf8'][0]!=len(t[:words[i+3][1]].encode()):
                return stop('nonlocal_ghayr')
            # A declared scope hypothesis: under this single-condition reading,
            # "without exceeding" negates the event in the verbal noun.
            return shifted(i,i+3,profile(t[:a]+'بشرط ألا '+t[words[i+3][1]:]),'min_ghayr_an')
    return dict(x,revision=2)
