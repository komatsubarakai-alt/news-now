import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c

class InitialPrompt(unittest.TestCase):
 def test_non_egov_new_route_schema(self):
  q={'source_url':'https://example.test/official','rss_title':'市の暖房費支援増額','body':'支給額を増額する。受付は翌年2月末まで。','feed':'chitose_city','publisher':'市','date':'2026-12-25T00:00:00+09:00'}
  calls=[]
  p.edit_report(q,{'route':'new_candidate','category':'政策・制度'},[],lambda args:calls.append(args) or {})
  req=calls[0]; fields=req['text']['format']['schema']['properties']
  self.assertEqual(fields['relation']['enum'],['new_event','uncertain'])
  self.assertEqual(fields['event_id']['enum'],[''])
  self.assertIn('low',fields['confidence']['enum'])
  self.assertEqual(fields['schedules']['maxItems'],0)
  self.assertEqual(set(fields['schedules']['items']['properties']),{'label','quote','source_url','status'})
  self.assertIn('推測で上げない',req['instructions'])
  self.assertIn('タイトル内の完全一致引用',req['instructions'])
 def test_classification_and_pair_boundaries(self):
  self.assertIn('一般消費者向けアプリ',c.SINGLE_PROMPT)
  self.assertIn('実際の気象警報の変更をroutine_forecastや対象外とせず',c.SINGLE_PROMPT)
  self.assertIn('同じ発表日時の同一事業',c.PAIR_PROMPT)
 def test_audit_no_payload_no_change(self):
  import tempfile
  with tempfile.TemporaryDirectory() as d:
   db={'row':{'state':'review','answer':{'route':'new_candidate'}}}
   self.assertEqual(p.repair_initial_route_audit(Path(d),db),0)
   self.assertEqual(db['row']['state'],'review')
 def test_exact_title_quotes_and_publication_date(self):
  title='「消防指令業務のＡＩ検討会」の開催（令和８年12月２日）'
  fields=p.initial_title_tracking_schema('https://example.test/official',title)['schema']['properties']
  ident=fields['event_identity']['properties']
  self.assertEqual(ident['quote']['enum'],['',title])
  self.assertIn('消防指令業務のＡＩ検討会',ident['value']['enum'])
  self.assertEqual(fields['schedules']['maxItems'],0)
  t='新拠点を2027年1月10日開設予定'
  self.assertNotIn('maxItems',p.initial_title_tracking_schema('https://example.test/official',t)['schema']['properties']['schedules'])
