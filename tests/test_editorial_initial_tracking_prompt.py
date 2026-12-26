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

 def test_municipal_deadline_and_exact_review_requeue(self):
  import tempfile,copy,json
  from datetime import datetime,timezone
  now=datetime(2026,12,27,tzinfo=timezone.utc)
  q={'feed':'ebetsu_city','rss_title':'第12次交通安全計画（案）の意見募集','body':'意見の募集期間\n令和8年11月24日(火曜日) ~ 令和8年12月23日(水曜日) 17時15分まで(必着)'}
  self.assertEqual(p.municipal_consultation_date_guard(q,{'current_stage':'意見公募の実施中'},now),'municipal_expired_consultation_stage')
  self.assertIsNone(p.municipal_consultation_date_guard(q,{'current_stage':'意見募集期間終了・結果公表待ち'},now))
  self.assertIsNone(p.municipal_consultation_date_guard(q,{'current_stage':'意見公募の実施中'},datetime(2026,12,23,tzinfo=timezone.utc)))
  self.assertIsNone(p.municipal_consultation_date_guard(dict(q,rss_title='窓口案内'),{'current_stage':'意見公募の実施中'},now))
  with tempfile.TemporaryDirectory() as d:
   state=Path(d); q=dict(q,feed='sapporo_city',rss_title='認知症高齢者グループホームの整備',source_url='https://example.test/official',date='2026-12-14T00:00:00+09:00',publisher='市',body='整備予定事業者を決定しました。7事業者を選定。',id='r72')
   key=p.archive(state,q);raw={'category':'対象外','fact_basis':'material_decision','relation':'not_applicable'}
   folder=state/'ai_audit'/(p._THIRD_INITIAL_RUN+'-1');folder.mkdir(parents=True)
   record={'run_id':p._THIRD_INITIAL_RUN,'attempt':'1','stage':'classification','sequence':5,'request':{'input':json.dumps(q,ensure_ascii=False)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps({'r72':raw},ensure_ascii=False)}]}]}}
   p.atomic_save(folder/'0005-test.json',record)
   row={'state':'review','body_key':key,'raw_answer':copy.deepcopy(raw),'answer':{'route':'unresolved'},'reason':'unresolved'}
   db={'x':copy.deepcopy(row)}
   self.assertEqual(p.repair_third_initial_route_audit(state,db,now,'next'),1)
   self.assertEqual(db['x']['state'],'ready');self.assertEqual(db['x']['raw_answer'],raw)
   self.assertEqual(p.repair_third_initial_route_audit(state,db,now,'next'),0)
   db={'x':dict(row,event_id='existing')}
   self.assertEqual(p.repair_third_initial_route_audit(state,db,now,'next'),0)

 def test_municipal_verified_public_stage_correction(self):
  import tempfile,copy,json
  from datetime import datetime,timezone
  now=datetime(2026,12,27,tzinfo=timezone.utc)
  with tempfile.TemporaryDirectory() as d:
   state=Path(d);url='https://example.test/consultation';title='市計画の意見募集'
   q={'id':'r1','feed':'ebetsu_city','publisher':'市','source_url':url,'rss_title':title,'date':'2026-11-24T00:00:00+09:00','body':'意見募集期間 12月23日まで。結果は1月公表予定。'}
   key=p.archive(state,q);eid='test-event';old='意見公募の実施中';new='意見募集期間終了・結果公表待ち'
   priv={'event_id':eid,'event_name':title,'category':'政策・制度','article_count':1,'articles':[p.event_article(q)],'current_stage':old,'summary':'意見募集期間を公表。','latest':'意見募集期間を公表。','next_watch':'結果公表を確認する。','progress_history':[],'lifecycle':'active'}
   visible=p.public_event(priv);ev=[copy.deepcopy(visible)];pub=[copy.deepcopy(visible)];out={eid:{'status':'confirmed','event':copy.deepcopy(visible)}}
   db={'r':{'state':'accepted','body_key':key,'event_id':eid,'raw_answer':{'original':True}}}
   (state/'tracking').mkdir();p.atomic_save(state/'tracking'/(eid+'.json'),priv)
   folder=state/'ai_audit'/(p._THIRD_INITIAL_RUN+'-1');folder.mkdir(parents=True)
   p.atomic_save(folder/'0023-test.json',{'run_id':p._THIRD_INITIAL_RUN,'attempt':'1','sequence':23,'stage':'tracking','request':{'input':json.dumps({'current_article':p.source_full(p.event_article(q))},ensure_ascii=False)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps({'relation':'new_event','current_stage':old},ensure_ascii=False)}]}]}})
   spec=(23,key,eid,url,('12月23日まで','1月公表予定'),{'current_stage':(old,new)})
   self.assertEqual(p.correct_verified_tracking_event(state,db,ev,pub,out,spec,now,run=p._THIRD_INITIAL_RUN,municipal=True),1)
   self.assertEqual(pub[0]['current_stage'],new);self.assertEqual(pub[0]['articles'],visible['articles']);self.assertEqual(db['r']['raw_answer'],{'original':True})
   self.assertEqual(p.correct_verified_tracking_event(state,db,ev,pub,out,spec,now,run=p._THIRD_INITIAL_RUN,municipal=True),0)
