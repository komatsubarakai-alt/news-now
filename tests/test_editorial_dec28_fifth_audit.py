import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import pending_peer as pp
from test_editorial_dec28_third_audit import ThirdAuditTest

class FifthAuditTest(unittest.TestCase):
 def test_routine_full_body_feature_and_entertainment(self):
  a={'feed':'prtimes','body_kind':'publisher_article_body','rss_title':'既存製品の機能を強化！','body':'当社が提供するツール。従来の操作、今回の機能拡充、無料トライアル。'}
  b=dict(a,rss_title='アニメ4日限定の体験',body='POP UP SHOP 映像演出の制作を担当。イベント詳細。体験料金無料。')
  for q,basis in ((a,'existing_service'),(b,'routine_notice')):
   self.assertEqual(p._routine_feature_or_entertainment(q),basis)
   self.assertEqual(p._audit_route_guard(q,{}, {'route':'new_candidate','category':'企業・組織'})['route'],'out_of_scope')
   self.assertFalse(p._routine_feature_or_entertainment(dict(q,body=q['body']+' 業務提携を締結。')))
   self.assertFalse(p._routine_feature_or_entertainment(dict(q,feed='other')))
 def test_distinct_weather_regions_reject_wrong_case(self):
  a={'feed':'jma_extra','body_kind':'official_xml','body':'十勝地方気象解説情報（大雪） 大雪警報を解除しました 雪の実況 これで十勝地方気象解説情報は終了します'}
  b=dict(a,body='宮古島地方気象台 宮古島地方波浪警報・注意報 波浪警報')
  self.assertTrue(p._jma_disjoint_pair(a,b));self.assertFalse(p._jma_disjoint_pair(a,a))
  self.assertEqual(p.compare_full(a,b,lambda a:self.fail('unexpected AI call'))['relation'],'different')
  self.assertEqual(p._audit_route_guard(a,{'case_id':'wrong'}, {'route':'continuation_candidate','case_id':'wrong'})['case_id'],'')
 def test_docomo_same_event_duplicates_and_partial_transition(self):
  m=ThirdAuditTest();a=m.report('a',11,'七',4,30);b=m.report('b',11,'九',6,15,'第八報からの更新情報はありません。')
  raw=m.verdict(a,b)|{'evidence_b':['e001','e001']}
  fix=pp.normalize_docomo_pair(raw,a,b,m.pr(a,b));self.assertEqual(fix['relation'],'unchanged');self.assertEqual(fix['evidence_b'],['e001'])
  self.assertIsNone(pp.normalize_docomo_pair(raw|{'evidence_b':['e999','e999']},a,b,m.pr(a,b)))
  b=dict(b,body=b['body'].replace('5G SAの一部復旧済み','5G SA。一部のお客さまを除きサービスは復旧しております'))
  raw=m.verdict(a,b,'unchanged')|{'evidence_b':['e001','e001']}
  self.assertEqual(pp.normalize_docomo_pair(raw,a,b,m.pr(a,b))['relation'],'changed')
