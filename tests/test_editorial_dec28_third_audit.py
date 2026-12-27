import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import pending_peer as pp

class ThirdAuditTest(unittest.TestCase):
 def report(self,id,day,num,hour,minute,update='',guidance='再起動してください'):
  return {'id':id,'feed':'docomo_network','body_kind':'publisher_article_body','source_url':f'https://www.docomo.ne.jp/info/network/kanto/pages/2611{day}_01_m.html','body':f'【第{num}報】携帯電話サービス（5G SA（Standalone）の音声通話・データ通信・SMS）がご利用しづらい状況について（11月{day}日午後{hour}時{minute}分時点） 2026年11月{day}日 ＜更新＞ {update} １．発生日時 2026年11月{day}日（水曜）午前10時34分から継続中 ２．影響エリア 全国 ３．対象サービスと影響 5G SAの一部復旧済み ４．原因 調査中 ５．お客さまへのご案内 {guidance} ６．お問い合わせ お知らせ'}
 def verdict(self,a,b,relation='changed',same='yes'):
  return {'same_event':same,'relation':relation,'earlier_id':a['id'],'later_id':b['id'],'evidence_a':['e001'],'evidence_b':['e001']}
 def pr(self,a,b):return {q['id']:{'e001':q['body']} for q in (a,b)}
 def test_nonadjacent_no_changes(self):
  a=self.report('a',11,'八',5,15);b=self.report('b',11,'十一',8,15,'第十報からの更新情報はありません。')
  v=self.verdict(a,b)
  self.assertEqual(pp.normalize_docomo_pair(v,a,b,self.pr(a,b))['relation'],'unchanged')
  b=self.report('b',11,'十一',8,15,'第十報からの更新情報はありません。',guidance='別の手順を実施してください')
  self.assertEqual(pp.normalize_docomo_pair(v,a,b,self.pr(a,b))['relation'],'changed')
 def test_distinct_days_and_invalid_negative(self):
  a=self.report('a',11,'八',5,15);b=self.report('b',16,'三',5,15)
  self.assertTrue(pp._docomo_distinct_incidents(a,b))
  for raw in (self.verdict(a,b),self.verdict(a,b,same='no')):
   out=pp.normalize_docomo_pair(raw,a,b,self.pr(a,b));self.assertEqual((out['same_event'],out['relation'],out['earlier_id'],out['later_id']),('no','different','',''))
  self.assertFalse(pp._docomo_distinct_incidents(a,dict(b,body=b['body']+' 発生日時を修正')))
  self.assertFalse(pp._docomo_distinct_incidents(a,dict(b,body=b['body'].replace('2026年11月16日（水曜）','2026年11月11日（水曜）'))))
 def test_distinct_verified_dates_deduplicate_evidence_not_unknown_ids(self):
  a=self.report('a',11,'六',3,30);b=self.report('b',16,'三',11,30)
  for same in ('yes','no'):
   v=self.verdict(a,b,same=same)|{'evidence_a':['e001','e001'],'evidence_b':['e001','e001']}
   fixed=pp.normalize_docomo_pair(v,a,b,self.pr(a,b));self.assertEqual((fixed['same_event'],fixed['relation'],fixed['evidence_a'],fixed['evidence_b']),('no','different',['e001'],['e001']))
   self.assertEqual(v['evidence_a'],['e001','e001'])
   self.assertIsNone(pp.normalize_docomo_pair(v|{'evidence_b':['e999','e999']},a,b,self.pr(a,b)))
 def test_no_new_update_in_classification(self):
  q=self.report('b',11,'十',7,15,'第九報からの更新情報はありません。')
  ans={'route':'unresolved','category':'インフラ・地域'}
  raw={'fact_basis':'actual_change','relation':'prior_changed'}
  self.assertEqual(p._audit_route_guard(q,raw,ans)['progress'],'unchanged')
 def test_mixed_actual_observation(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'雪の実況 ２４時間降雪量 警報級の大雪となる可能性は低くなりました。気象解説情報を終了します。'}
  ans={'route':'out_of_scope','category':'対象外'}
  self.assertEqual(p._audit_route_guard(q,{},ans)['route'],'unresolved')
  self.assertEqual(p._audit_route_guard(dict(q,body='雪の予想 ２４時間降雪量'),{},ans),ans)
