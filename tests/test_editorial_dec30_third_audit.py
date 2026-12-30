import copy,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from pending_peer import normalize_docomo_pair,_docomo_verified_initial_negative
def report(n,clock,day=11):
 title=f'【第{n}報】携帯電話サービス（5G SA（Standalone）の音声通話・データ通信・SMS）がご利用しづらい状況について（11月{day}日午後{clock}時15分時点）'
 text=title+f' 第七報からの更新情報はありません。 １．発生日時 2026年11月{day}日（水曜）午前10時34分から継続中 ２．影響エリア 全国 ３．対象サービスと影響 5G SA 音声通話 データ通信 SMS ４．原因 調査中 ５．お客さまへのご案内 再起動 ６．お問い合わせ'
 return dict(id='a',feed='docomo_network',body_kind='publisher_article_body',source_url=f'https://www.docomo.ne.jp/info/network/kanto/pages/2611{day}_07_m.html',date=f'2026-11-{day:02d}T00:00:00+09:00',rss_title=title,body=text,case_candidates=[])
class Audit96(unittest.TestCase):
 def test_negative_initial_explicit_date(self):
  a=report('八',5)
  b=dict(a,id='b',source_url='https://www.docomo.ne.jp/info/network/kanto/pages/261116_00_m.html',body='【障害発生】携帯電話サービス 影響の詳細につきましては、確認がとれ次第 １．発生日時 2026年11月16日（月曜）※発生時刻は確認中 ２．影響エリア 全国')
  self.assertTrue(_docomo_verified_initial_negative(a,b))
  pr={a['id']:{'e001':a['body']},b['id']:{'e001':b['body']}}
  bad=dict(same_event='no',relation='changed',earlier_id='a',later_id='b',evidence_a=['e001'],evidence_b=['e001'])
  self.assertEqual(normalize_docomo_pair(bad,a,b,pr),bad|dict(relation='different',earlier_id='',later_id=''))
  self.assertFalse(_docomo_verified_initial_negative(a,b|dict(body=b['body']+' 発生日時を修正')))
  self.assertFalse(_docomo_verified_initial_negative(a,b|dict(source_url='https://example.com/261116_00_m.html')))
  self.assertIsNone(normalize_docomo_pair(bad|dict(same_event='yes'),a,b,pr))
 def test_prefecture_scope_ambiguous_wording(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'XML'}
  raw={'reason':'新潟県の警報・注意報で、暴風警報は解除され、波浪警報は発表または継続に変化した。'}
  ans={'category':'災害','route':'unresolved','reason':raw['reason']}
  rows=[{'area_type':'府県予報区等','area':'新潟県','kind':'波浪警報','status':'継続'},{'area_type':'府県予報区等','area':'新潟県','kind':'暴風警報','status':'解除'},{'area_type':'一次細分区域等','area':'中越','kind':'波浪警報','status':'発表'}]
  with patch.object(p,'warning_facts',return_value=(rows,None)):
   fixed=p._audit_route_guard(q,raw,ans)
   self.assertIn('波浪警報は府県単位で継続',fixed['reason']);self.assertIn('中越',fixed['reason']);self.assertIn('暴風警報を解除',fixed['reason']);self.assertEqual(fixed['route'],'unresolved')
  with patch.object(p,'warning_facts',return_value=(rows[:2],None)),patch.object(p,'_jma_prior_explicit_transition',return_value=False):
   self.assertEqual(p._audit_route_guard(q,raw,ans),ans)
 def test_complete_recovery_schema(self):
  q=report('八',5);q['rss_title']=q['rss_title'].replace('【第八報】','【お詫び/復旧】');q['body']=q['body'].replace('【第八報】','【お詫び/復旧】').replace('第七報からの更新情報はありません。','').replace('から継続中','から2026年11月11日（水曜）午後7時17分まで')+' 午後7時17分に完全復旧し、現在サービスが正常にご利用いただけることを確認しました。'
  def ask(args):
   fields=args['text']['format']['schema']['properties']['a']['properties']
   self.assertEqual(fields['relation']['enum'],['prior_changed'])
   return {'a':dict(category='インフラ・地域',fact_basis='actual_change',relation='prior_changed',case_id='',reason='完全復旧',evidence_ids=['e001'])}
  with patch.object(p.c,'proof_candidates',return_value={'e001':q['body']}):
   raw,answer=p.classify(q,ask);self.assertEqual(raw['relation'],'prior_changed');self.assertEqual(answer['route'],'continuation_candidate')
 def test_exact_no_repair_when_record_missing(self):
  with tempfile.TemporaryDirectory() as d:
   self.assertEqual(p.repair_dec30_third_audit(Path(d),{},datetime.now(timezone.utc)),dict(classification_rows=0,normalized_rows=0,pair_answers=0,requeued_rows=0))
