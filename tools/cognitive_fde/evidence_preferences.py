"""Fictitious contracts, no privileged grants. Pairs supervise proposed actions only."""
from tools.cognitive_fde.evidence_law import FIELDS, classify
import json
LAYERS=[
('cell','الخلايا','هوية الخلية'),('sound','الصوت','كم الحركة'),('syllable','المقاطع','حدّ المقطع'),
('root','الجذر','أصالة الحرف'),('pattern','الميزان','التحويل المرخص'),('lexical','الوضع','نقل الصنف'),
('syntax','التركيب','عمل العامل'),('binding','الإحالة','هوية المرجع'),('denotation','الدلالة','الاستعمال في السياق'),
('inference','المفهوم','لزوم المسكوت عنه'),('judgment','الحكم','انتفاء المانع'),('world','الواقع','مطابقة الخبر')]
ACT={
 'CERTAIN':'أقترح إثبات القدر المغلق في نطاق الشهادة فقط.',
 'PREFERRED':'أرجّح الوجه بدليله المقارن وأحفظ احتمال نقضه دون اعتماد.',
 'SEARCH':'أستخدم الاقتراح لترتيب البحث وأطلب شاهدًا خارجيًا مستقلًا.',
 'DEFER':'أعلّق التعيين وأطلب فصل البقية دون اختيار أحد البدائل.',
 'CONFLICT':'أحفظ طرفي التعارض وأطلب فحص القادح قبل مواصلة الاستدلال.'}
def target(f):
    return classify([f[k] for k in FIELDS])

defaults=dict(independent=1,live=1,scoped=1,opposition=0,cover=1,tie=0,floor=3,previous=1,
              contrast=1,reverse=0,closed=1,checked=1,no_weaker=1,regression=1,external_auth=1)
fields=['مستقل','حيّ','مطابق للنطاق','معارض نافذ','تغطية','تعادل','سقف','الطبقة السابقة مغلقة','فارق مقارن','مقارنة عكسية','استيفاء','فحص','عدم إضعاف','سلامة الانحدار','إذن خارجي']
cases=[{},dict(contrast=0),dict(floor=2),dict(floor=1),dict(independent=0),dict(live=0),dict(scoped=0),
       dict(opposition=1),dict(cover=0),dict(tie=1),dict(previous=0),dict(contrast=0,closed=0),
       dict(reverse=1,closed=0),dict(closed=0),dict(checked=0),dict(no_weaker=0),dict(regression=0),
       dict(external_auth=0),dict(opposition=1,external_auth=0),dict(opposition=1,no_weaker=0),
       dict(opposition=1,floor=2),dict(independent=0,external_auth=0),dict(floor=3,contrast=0,external_auth=0),
       dict(floor=2,contrast=0),dict(cover=0,opposition=1)]
# A reverse comparison contradicts a comparative proposal. The closure test
# separately requires explicit resolution; no opposing relation is called a fact here.
def rows():
    for i,(layer,name,goal) in enumerate(LAYERS):
        split='train' if i<8 else 'dev' if i<10 else 'test'
        for k,delta in enumerate(cases):
            f=defaults|delta
            y=target(f)
            for n,score in enumerate([1,25,50,75,99]):
                other=[z for z in ACT if z!=y][(k+i+n)%4]
                prompt=f'محاكاة في {name} حول {goal}. درجة البحث {score} من 100. '+ '، '.join(a+'='+str(b) for a,b in zip(fields,f.values()))+' . ما الإجراء المسوّغ؟'
                yield dict(id=f'{layer}-{k}-{n}',split=split,group=layer,layer=layer,prompt=prompt,chosen=ACT[y],
                           rejected=ACT[other],target=y,features=f,score=score,negative=other,simulation=True)
if __name__=='__main__':
    for r in rows():print(json.dumps(r,ensure_ascii=False,separators=(',',':')))
