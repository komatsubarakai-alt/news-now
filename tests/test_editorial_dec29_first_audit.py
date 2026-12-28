import sys,unittest,copy
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
class Dec29FirstAudit(unittest.TestCase):
 def test_scope_and_immutable_review(self):
  key='919716773b2fddc85a6bb8a4efc206e445d78a061faa44f5450a8b010b868c85'
  q={'source_url':'https://example.test/jma.xml','date':'2026-12-26','rss_title':'警報','body':'XML','feed':'jma_extra','id':'r43'}
  raw={'category':'災害','fact_basis':'actual_change','relation':'prior_changed','case_id':'','reason':'新潟県の波浪警報について、府県・一次細分・市町村の一部で注意報から警報への引上げがあり、他は継続または変化なし。本文でも「新潟県では、高波に警戒してください」とあり、警戒状態の実際の変化が示されている。'}
  v={'body_key':key,'state':'review','reason':'jma_known_later_transition','raw_answer':copy.deepcopy(raw),'answer':{'reason':raw['reason'],'route':'continuation_candidate'},'prior_audit':{'keep':True}}
  facts=[{'kind':'波浪警報','area':a,'status':s} for a,s in [('新潟県','継続'),('中越','発表'),('上越','発表')]]
  now=datetime.now(timezone.utc)
  with patch.object(p,'_exact_audit',return_value=(q,{'r43':raw})),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p,'warning_facts',return_value=(facts,None)),patch.object(p,'_r06_explicit_uplift',return_value=True):
   for extra in ({'state':'accepted'},{'event_id':'prior'},{'reason':'other'}):
    dup=copy.deepcopy(v)|extra;self.assertEqual(p.repair_dec29_first_audit(Path('.'),{'x':dup},now),0)
   self.assertEqual(p.repair_dec29_first_audit(Path('.'),{'x':v},now),1)
   self.assertIn('府県予報区単位では継続',v['answer']['reason'])
   self.assertEqual(v['raw_answer'],raw);self.assertEqual(v['state'],'review');self.assertEqual(v['reason'],'jma_known_later_transition');self.assertEqual(v['prior_audit'],{'keep':True})
   self.assertEqual(p.repair_dec29_first_audit(Path('.'),{'x':v},now),0)
  self.assertIn('府県予報区が継続なら',p.c.SINGLE_PROMPT)
if __name__=='__main__':unittest.main()
