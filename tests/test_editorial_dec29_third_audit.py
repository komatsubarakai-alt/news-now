import sys,unittest,tempfile,copy
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
class ThirdAudit(unittest.TestCase):
 def test_precise_guards(self):
  a={'feed':'jma_extra','body_kind':'official_xml','body':'十勝地方気象解説情報（大雪） 大雪警報を解除しました 雪の実況 これで十勝地方気象解説情報は終了します','source_url':'https://www.data.jma.go.jp/developer/xml/data/20261225225027_0_VPFJ51_014030.xml'}
  b={'feed':'jma_extra','body_kind':'official_xml','body':'八重山地方 波浪警報','source_url':'https://www.data.jma.go.jp/developer/xml/data/20261225162806_0_VPWW59_474000.xml'}
  self.assertTrue(p._jma_disjoint_pair(a,b));self.assertFalse(p._jma_disjoint_pair(a,a))
  self.assertEqual(p.compare_full(a,b,lambda _:self.fail('paid call'))['same_event'],'no')
  snow=a|{'body':'雪の実況 ２４時間降雪量 警報級の大雪となる可能性は低くなりました 気象解説情報 終了します'}
  self.assertEqual(p._audit_route_guard(snow,{'relation':'unknown'},{'category':'未確定','route':'unresolved'})['category'],'災害')
  store={'feed':'prtimes','body_kind':'publisher_article_body','rss_title':'静岡スバル磐田店 自社唯一の「木造」ショールーム誕生','body':'全面リニューアル リニューアルオープンイベント 来場プレゼント お菓子のすくい取り'}
  self.assertEqual(p._routine_feature_or_entertainment(store),'ordinary_promotion')
  self.assertFalse(p._routine_feature_or_entertainment(store|{'body':'新業務提携締結'}))
  feature=store|{'rss_title':'フラー、生成AIチャットボットの開発で長岡花火を支援 来場者の質問に時間を問わず回答','body':'公式サイトで2026年7月 公式アプリで2026年12月 お問い合わせ対応チャットボット 2017年に開発'}
  self.assertEqual(p._routine_feature_or_entertainment(feature),'existing_service')
  merger=store|{'rss_title':'経営統合に関する最終合意を締結','body':'経営統合に関する基本合意を公表 経営統合に関する最終合意を締結'}
  self.assertEqual(p._audit_route_guard(merger,{'relation':'first_report'},{'category':'企業・組織','route':'new_candidate'})['route'],'continuation_candidate')
  self.assertFalse(p._merger_final_after_basic(merger|{'body':'経営統合に関する最終合意を締結'}))
 def test_exact_repair_and_idempotency(self):
  key='d1bd204680f16d34f5a7996fdaf9ae24d592465b07b6ed08f8a40ec942ae3c80'
  q={'id':'r1','feed':'jma_extra','source_url':'https://example.test/notice','date':'2026-12-26','rss_title':'気象解説情報','body_kind':'official_xml','body':'雪の実況 ２４時間降雪量 警報級の大雪となる可能性は低くなりました 気象解説情報 終了します'}
  raw={'category':'未確定','fact_basis':'uncertain','relation':'unknown','case_id':'','reason':'未確定','evidence_ids':['e001']}
  v={'body_key':key,'state':'review','raw_answer':copy.deepcopy(raw),'answer':{'reason':'未確定'},'row':{'keep':1}}
  now=datetime.now(timezone.utc)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:(q,{'r1':raw}) if seq==4 else None),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p.c,'proof_candidates',return_value={'e001':'雪の実況'}),patch.object(p.c,'editorial_answer',return_value={'category':'災害','route':'unresolved'}):
   for extra in ({'state':'accepted'},{'event_id':'unrelated'},{'raw_answer':{} }):
    self.assertEqual(p.repair_dec29_third_audit(Path(d),{'v':copy.deepcopy(v)|extra},[],[],{},now,'v')['classification_rows'],0)
   self.assertEqual(p.repair_dec29_third_audit(Path(d),{'v':v},[],[],{},now,'v')['classification_rows'],1)
   self.assertEqual(v['answer']['category'],'災害');self.assertEqual(v['raw_answer'],raw);self.assertEqual(v['row'],{'keep':1})
   self.assertEqual(p.repair_dec29_third_audit(Path(d),{'v':v},[],[],{},now,'v')['classification_rows'],0)
