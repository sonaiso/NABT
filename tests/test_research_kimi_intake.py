import unittest
from tools.research_kimi_intake import classify, validate_binding, check_source, sha_text, unique

class TestResearchReplay(unittest.TestCase):
    def setUp(self):
        self.c={"candidateId":"c","candidateForm":"فعل","rootId":"r","derivativeCode":"masdar",
                "evidenceRevision":"v","evidenceIds":["form","role"],"finalStatus":"attested"}
        self.e={}
        for name,role in [("form",False),("role",True)]:
            self.e[name]={k:self.c[k] for k in ("candidateId","candidateForm","rootId","derivativeCode","evidenceRevision")}
            self.e[name].update(evidenceId=name,attestsDerivativeRole=role,senseBoundToBloomDomain=False,
                roleRuleId="direct_entry_masdar" if role else "form_occurrence_only")
    def test_withdraw_restore(self):
        self.assertEqual(classify(self.c,self.e,{"form","role"}),"attested")
        self.assertEqual(classify(self.c,self.e,{"form"}),"form_attested_role_unconfirmed")
        self.assertEqual(classify(self.c,self.e,set()),"not_found_in_source")
        self.assertEqual(classify(self.c,self.e,{"form","role"}),"attested")
    def test_status_not_authority(self):
        self.c["finalStatus"]="attested"
        self.assertEqual(classify(self.c,self.e,set()),"not_found_in_source")
    def test_cross_owner(self):
        for key in ("candidateId","rootId","derivativeCode","candidateForm","evidenceRevision"):
            with self.subTest(key=key):
                bad=dict(self.e["role"],**{key:"other"})
                with self.assertRaises(ValueError): validate_binding(self.c,bad)
    def test_role_boolean(self):
        with self.assertRaises(ValueError): validate_binding(self.c,dict(self.e["role"],attestsDerivativeRole=1))
    def test_promotion(self):
        with self.assertRaises(ValueError): validate_binding(self.c,dict(self.e["role"],senseBoundToBloomDomain=True))
    def test_nisba(self):
        self.e["role"]["roleRuleId"]="direct_entry_nisba"
        self.assertEqual(classify(self.c,self.e,{"role"}),"attested_nisba_only")
    def test_no_candidate(self):
        self.c["candidateForm"]="—";self.c["evidenceIds"]=[]
        self.assertEqual(classify(self.c,self.e,set()),"ghiyab_la_hukm")
    def test_duplicate(self):
        with self.assertRaises(ValueError): unique([{"id":1},{"id":1}],"id")
    def test_position_hash(self):
        s={"entryId":1,"definition":"abc","definitionSha256":sha_text("abc"),"root":"r","dictionaryName":"D","dictionaryId":1}
        e=dict(self.e["role"],sourceDataset="snapshot",entryId=1,definitionSha256=s["definitionSha256"],
               rawStart=1,rawEnd=2,matchedForm="b",entryRoot="r",dictionaryName="D",dictionaryId=1,vocalizationCompatible=True)
        check_source(e,{1:s},{})
        for change in ({"rawStart":-2},{"rawEnd":200},{"rawStart":True},{"matchedForm":"a"},
                       {"definitionSha256":"other"},{"dictionaryId":2},{"vocalizationCompatible":False}):
            with self.subTest(change=change), self.assertRaises(ValueError): check_source(dict(e,**change),{1:s},{})
    def test_web_binding(self):
        obs={"targetType":"candidate","targetId":"c","excerpt":"cue","excerptSha256":sha_text("cue"),
             "sourceUrl":"https://example.invalid","roleRuleId":"direct_entry_masdar"}
        e=dict(self.e["role"],sourceDataset="independent_web_observation",excerpt="cue",
               definitionSha256=sha_text("cue"),entryUrl=obs["sourceUrl"])
        check_source(e,{},{"role":obs})
        with self.assertRaises(ValueError): check_source(e,{},{"role":dict(obs,targetId="other")})
if __name__=="__main__": unittest.main()
