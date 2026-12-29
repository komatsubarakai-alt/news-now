import sys,unittest,copy,tempfile
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from pending_peer import _scs_distinct_designations
class SecondAudit(unittest.TestCase):
 def test_distinct_designations(self):
  def q(issuer,url):
   return {'issuer':issuer,'feed':'prtimes','body_kind':'publisher_article_body','rss_title':'SCS評価制度の評価機関として指定','body':issuer+'は情報処理推進機構のSCS評価制度において評価機関として指定を受けました。','source_url':url,'source_refs':[url]}
  a,b=q('株式会社GRCS','https://prtimes.jp/a'),q('INTLOOP株式会社','https://prtimes.jp/b')
  self.assertTrue(_scs_distinct_designations(a,b))
  self.assertFalse(_scs_distinct_designations(a,a))
  self.assertFalse(_scs_distinct_designations(a,b|{'body':b['body']+' GRCSと共同'}))
  self.assertFalse(_scs_distinct_designations(a,b|{'source_refs':a['source_refs']}))
  self.assertFalse(_scs_distinct_designations(a,b|{'body':b['body'].replace('指定を受け','指定を希望し')}))
  self.assertEqual(p.compare_full(a,b,lambda x:self.fail('paid call'))['same_event'],'no')
 def test_exact_warning_and_docomo_repair(self):
  # Fixtures for the exact before-state invariants are stable even outside the local audit workspace.
  key='57327ccb8698996aa537678765cff8314e1cbfa44d2d069ab0e9acafc64c2d11'
  reason='新潟県で波浪警報が発表され、本文でも「高波に警戒」と明記されている。verified_warning_changeでも波浪警報の発表と暴風警報の解除が確認でき、警戒状態の実際の変化に当たる。'
  raw={'reason':reason};q={'id':'r129','feed':'jma_extra','source_url':'https://example.test/notice','date':'2026-12-26','rss_title':'警報','body':'XML'}
  v={'body_key':key,'state':'review','raw_answer':copy.deepcopy(raw),'answer':{'reason':reason},'row':{'keep':1},'history':[1]}
  facts=[{'area':a,'kind':k,'status':s} for a,k,s in [('新潟県','波浪警報','継続'),('新潟県','暴風警報','解除'),('中越','波浪警報','発表'),('上越','波浪警報','発表')]]
  now=datetime.now(timezone.utc)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:(q,{'r129':raw}) if seq==9 else None),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p,'warning_facts',return_value=(facts,None)):
   for extra in ({'state':'accepted'},{'event_id':'old'},{'previous_event_id':'old'},{'raw_answer':{}}):
    self.assertEqual(p.repair_dec29_second_audit(Path(d),{'a':copy.deepcopy(v)|extra},now)['classification_rows'],0)
   self.assertEqual(p.repair_dec29_second_audit(Path(d),{'a':v},now)['classification_rows'],1)
   self.assertIn('府県単位で継続',v['answer']['reason'])
   self.assertEqual(v['raw_answer'],raw);self.assertEqual(v['row'],{'keep':1});self.assertEqual(v['history'],[1])
   self.assertEqual(p.repair_dec29_second_audit(Path(d),{'a':v},now)['classification_rows'],0)
 def test_pair_repair_requeues_without_reclassifying(self):
  def q(issuer,url,id):
   return {'id':id,'issuer':issuer,'feed':'prtimes','body_kind':'publisher_article_body','rss_title':'SCS評価制度の評価機関として指定','body':issuer+'は情報処理推進機構のSCS評価制度において評価機関として指定を受けました。','source_url':url,'source_refs':[url],'date':'2026-12-25'}
  a,b=q('株式会社GRCS','https://prtimes.jp/a','peer_a'),q('INTLOOP株式会社','https://prtimes.jp/b','peer_b')
  raw={'same_event':'yes','relation':'changed','earlier_id':'','later_id':'','evidence_a':['e001'],'evidence_b':['e001']}
  key=p.payload_id(b);v={'body_key':key,'state':'review','reason':'retry_format','format_error':'pair_format_or_evidence_invalid','raw_answer':{'keep':True},'answer':{'route':'new_candidate'},'row':{'keep':1}}
  now=datetime.now(timezone.utc);bodies={p.payload_id(a):a,key:b}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:([a,b],raw) if seq==12 else None),patch.object(p,'body',side_effect=lambda state,k:bodies.get(k)):
   r=p.repair_dec29_second_audit(Path(d),{'a':v},now)
   self.assertEqual((r['pair_answers'],r['requeued_rows']),(1,1))
   self.assertEqual(v['state'],'classified');self.assertEqual(v['raw_answer'],{'keep':True});self.assertEqual(v['row'],{'keep':1})
   self.assertEqual(p.repair_dec29_second_audit(Path(d),{'a':v},now)['pair_answers'],0)
 def test_mixed_warning_normalization(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'XML'}
  raw={'reason':'新潟県で波浪警報が発表されました。'}
  ans={'category':'災害','route':'unresolved','reason':raw['reason']}
  rows=[{'area_type':'気象警報・注意報（府県予報区等）','area':'新潟県','kind':'波浪警報','status':'継続'},{'area_type':'気象警報・注意報（一次細分区域等）','area':'中越','kind':'波浪警報','status':'発表'}]
  with patch.object(p,'warning_facts',return_value=(rows,None)):
   out=p._audit_route_guard(q,raw,ans)
   self.assertIn('府県単位で継続',out['reason'])
   self.assertIn('中越',out['reason'])
   self.assertEqual(out['route'],'unresolved')
