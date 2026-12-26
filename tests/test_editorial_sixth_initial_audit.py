import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c

class SixthInitialAudit(unittest.TestCase):
 def test_empty_evidence_schema_and_prompt(self):
  q={'id':'r','case_candidates':[]}
  field=c.single_schema(q,{})['schema']['properties']['r']['properties']['evidence_ids']
  self.assertEqual(field['maxItems'],0)
  self.assertIn('不審電話',c.SINGLE_PROMPT)
  self.assertIn('β版の実公開',c.SINGLE_PROMPT)
 def test_wrong_warning_case_not_offered(self):
  q={'rss_title':'気象警報','date':'2026-12-26T00:00:00+09:00'}
  a={'source_url':'https://one.invalid','office':'新潟地方気象台'}
  b={'source_url':'https://two.invalid','office':'沖縄気象台'}
  def facts(x):
   return ([{'office':x.get('office','新潟地方気象台'),'area_code':'123','phenomenon':'波浪','kind':'波浪警報','status':'発表'}],'ai')
  events=[{'event_id':'same','articles':[{'url':a['source_url'],'verified_body_key':'a'}]},{'event_id':'other','articles':[{'url':b['source_url'],'verified_body_key':'b'}]}]
  with patch.object(p,'CaseSearch',return_value=lambda *_:[{'id':'same'},{'id':'other'}]),patch.object(p,'earthquake_identity',return_value=None),patch.object(p,'warning_facts',side_effect=facts),patch.object(p,'warning_change_hint',return_value=[1]),patch.object(p,'body',side_effect=lambda _,k:{'a':a,'b':b}.get(k)):
   self.assertEqual(p.quake_case_candidates(q,events,None),[{'id':'same'}])
 def test_exact_audit_retry_preserves_raw(self):
  key='e6cf889ec42025ff413a2a2fe27cc2cd34d10238fb2fb8de883ece1639d87123'
  q={'id':'r123','feed':'ebetsu_city','source_url':'official','date':'2026-12-26','rss_title':'不審電話','body':'事例'}
  raw={'fact_basis':'other_non_event','category':'対象外','relation':'not_applicable','case_id':''}
  db={'x':{'state':'excluded','body_key':key,'raw_answer':copy.deepcopy(raw),'answer':{'route':'out_of_scope'}}}
  now=datetime.now(timezone.utc)
  with patch.object(p,'body',side_effect=lambda _,k:q if k==key else None),patch.object(p,'payload_id',return_value=key),patch.object(p,'_exact_audit',side_effect=lambda _,n,*args,**kwargs:(q,{'r123':raw}) if n==16 else None):
   self.assertEqual(p.repair_sixth_initial_route_audit(None,db,now,'new'),1)
   self.assertEqual(db['x']['state'],'ready');self.assertEqual(db['x']['raw_answer'],raw)
   self.assertEqual(p.repair_sixth_initial_route_audit(None,db,now,'new'),0)
