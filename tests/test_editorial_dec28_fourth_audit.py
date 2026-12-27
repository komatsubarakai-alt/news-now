import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import pending_peer as pp
from test_editorial_dec28_third_audit import ThirdAuditTest

class FourthAuditTest(unittest.TestCase):
 def test_later_separate_restoration_does_not_merge(self):
  maker=ThirdAuditTest();a=maker.report('a',11,'五',2,30);b=maker.report('b',16,'七',3,58)
  b['body']=b['body'].replace('【第七報】','【お詫び/復旧】').replace('から継続中','から2026年11月16日（月曜）午後3時58分まで')+' 完全復旧し、現在サービスが正常にご利用いただけることを確認しました。'
  self.assertTrue(pp._docomo_distinct_incidents(a,b))
  verdict=maker.verdict(a,b)
  self.assertEqual(pp.normalize_docomo_pair(verdict,a,b,maker.pr(a,b))['same_event'],'no')
  self.assertFalse(pp._docomo_distinct_incidents(a,dict(b,body=b['body'].replace('完全復旧','復旧予定'))))
  self.assertFalse(pp._docomo_distinct_incidents(a,dict(b,body=b['body']+' 発生日時を修正')))
  self.assertFalse(pp._docomo_distinct_incidents(a,dict(b,body=b['body'].replace('2026年11月16日（水曜）','2026年11月11日（水曜）'))))
 def test_existing_software_features_not_new_enterprise(self):
  q={'feed':'prtimes','body_kind':'publisher_article_body','body':'従来の比較機能を改良。今回のアップデート、本機能は既存のプランで利用可能。無料トライアル。'}
  ans={'route':'new_candidate','category':'企業・組織'}
  self.assertTrue(p._routine_existing_software_update(q))
  self.assertEqual(p._audit_route_guard(q,{},ans)['route'],'unresolved')
  for fact in ('新事業を開始','資金調達を実施','業務提携を発表','新規サービスの提供開始'):
   self.assertFalse(p._routine_existing_software_update(dict(q,body=q['body']+fact)))
 def test_both_actual_snow_and_end_protect(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'雪の実況 ２４時間降雪量 警報級の大雪となる可能性は低くなりました。気象解説情報を終了します。'}
  self.assertTrue(p._mixed_snow_end(q))
  self.assertFalse(p._mixed_snow_end(dict(q,body=q['body'].replace('実況','予想'))))
  self.assertEqual(p._audit_route_guard(q,{}, {'route':'out_of_scope','category':'対象外'})['route'],'unresolved')
