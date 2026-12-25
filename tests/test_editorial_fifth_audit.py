import copy,json,tempfile,unittest,sys
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import jma_system as j
from jma_edition import compact_xml

NOW=datetime(2026,12,26,0,tzinfo=timezone.utc)

def detail(eid='20261218214215',origin='2026-12-18T21:42:00+09:00',report='2026-12-18T21:45:00+09:00',idx=0,mag='2.3',mx='1'):
 raw=f'<Report><Control><Title>震源・震度に関する情報</Title><Status>通常</Status><PublishingOffice>気象庁</PublishingOffice></Control><Head><Title>震源・震度情報</Title><ReportDateTime>{report}</ReportDateTime><InfoType>発表</InfoType><InfoKind>地震情報</InfoKind><EventID>{eid}</EventID></Head><Body><Earthquake><OriginTime>{origin}</OriginTime><Hypocenter><Area><Name>熊本県天草・芦北地方</Name><Code>743</Code></Area></Hypocenter><Magnitude type="Mj">{mag}</Magnitude></Earthquake><Intensity><Observation><MaxInt>{mx}</MaxInt></Observation></Intensity></Body></Report>'
 return dict(id=f'detail_{idx}',feed='jma_eqvol',publisher='気象庁',rss_title='震源・震度に関する情報',body_kind='official_xml',source_url=f'https://www.data.jma.go.jp/developer/xml/data/20261218124503_{idx}_VXSE53_270000.xml',date=report,body=compact_xml(raw),case_candidates=[])

def early(eid='20261218215508',target='2026-12-18T21:55:00+09:00',report='2026-12-18T21:56:00+09:00',mx='5+',idx=0,kind='発表'):
 raw=f'<Report><Control><Title>震度速報</Title><Status>通常</Status><PublishingOffice>気象庁</PublishingOffice></Control><Head><Title>震度速報</Title><EventID>{eid}</EventID><ReportDateTime>{report}</ReportDateTime><TargetDateTime>{target}</TargetDateTime><InfoType>{kind}</InfoType><InfoKind>震度速報</InfoKind><Headline><Text>地震による強い揺れを感じました。</Text></Headline></Head><Body><Intensity><Observation><MaxInt>{mx}</MaxInt></Observation></Intensity></Body></Report>'
 return dict(id=f'early_{idx}',feed='jma_eqvol',publisher='気象庁',rss_title='震度速報',body_kind='official_xml',source_url=f'https://www.data.jma.go.jp/developer/xml/data/20261218125638_{idx}_VXSE51_010000.xml',date=report,body=compact_xml(raw),case_candidates=[])

def row(q,key,**kw):
 return {'state':'ready','body_key':key,'row':{'feed':q['feed'],'date':q['date'],'url':q['source_url'],'title':q['rss_title']},'first_seen_at':'untouched','attempts':0}|kw

class FifthAudit(unittest.TestCase):
 def test_two_quakes_in_same_region_do_not_merge_and_skip_paid_comparison(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);db={};events=[];public=[];outbox={}
   old=detail();new=detail(eid='20261218215000',origin='2026-12-18T21:49:00+09:00',report='2026-12-18T21:52:00+09:00',idx=1,mag='2.8',mx='2')
   for a in (old,new):db[a['id']]=row(a,p.archive(st,a))
   j.triage(st,db,p.body,now=NOW.isoformat());m=p.machine_quake_publications(st,db,events,public,outbox,NOW)
   self.assertEqual(m['published_rows'],2);self.assertEqual(len(public),2);self.assertEqual({x['jma_quake_id'] for x in public},{'20261218214215','20261218215000'});self.assertTrue(all(x['article_count']==1 for x in public))
   fn=Mock(side_effect=AssertionError('no paid comparison for distinct official event IDs'))
   self.assertEqual(p.compare_full(new,old,fn)['same_event'],'no');fn.assert_not_called()
   self.assertEqual([x['official_quake_event_id'] for x in p.quake_case_candidates(new,events,st)],['20261218215000'])
   # If the previous broad-region case has no archived proof, still hold.
   unk=copy.deepcopy(events[0]);unk.pop('jma_quake_id');unk.pop('jma_quake_body_key');unk['articles'][0].pop('verified_body_key')
   self.assertEqual(p.machine_quake_candidate(new,[unk],st,NOW)[1],'jma_quake_possible_prior')
 def test_earlier_bulletin_same_identity_and_intensity_archives_privately(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);events=[];public=[];outbox={};later=detail(eid='20261218215508',origin='2026-12-18T21:54:00+09:00',report='2026-12-18T21:59:00+09:00',mag='7.2',mx='5+')
   key=p.archive(st,later);db={'later':row(later,key)}
   j.triage(st,db,p.body,now=NOW.isoformat());p.machine_quake_publications(st,db,events,public,outbox,NOW)
   self.assertEqual(len(events),1);before=copy.deepcopy(public)
   for k,q in {'same':early(),'different':early(eid='20261218215509',idx=1),'changed':early(mx='6-',idx=2),'newer':early(report='2026-12-18T22:01:00+09:00',idx=3),'correction':early(kind='訂正',idx=4)}.items():db[k]=row(q,p.archive(st,q))
   self.assertEqual(p.archive_confirmed_quake_bulletins(st,db,events,NOW),1)
   self.assertEqual(db['same']['state'],'jma_system_tracked');self.assertEqual(db['same']['jma_bulletin_case']['detailed_body_key'],key);self.assertEqual(db['same']['first_seen_at'],'untouched')
   self.assertEqual(public,before);self.assertEqual(p.archive_confirmed_quake_bulletins(st,db,events,NOW),0)
   self.assertTrue(all(db[k]['state']=='ready' for k in ('different','changed','newer','correction')))
   self.assertEqual(p.quake_case_candidates(early(),events,st)[0]['official_quake_event_id'],'20261218215508')
 def test_output_prompt_no_long_quotes_or_unsupported_future(self):
  q=dict(feed='egov_result',publisher='e-Gov',rss_title='法令案',source_url='https://example.test/a',date='2026-12-25T00:00:00+09:00',body='本文',body_kind='publisher_article_body')
  hook=Mock(return_value={});p.edit_report(q,{'category':'政策・制度','route':'continuation_candidate'},[],hook)
  inst=hook.call_args.args[0]['instructions'];self.assertIn('原文全体を引用しない',inst);self.assertIn('将来の予定が存在しないとは断定しない',inst);self.assertIn('relation=same_event',inst)

 def test_exact_audited_raw_answers_preserved_and_requeued_once(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);old=detail();new=detail(eid='20261218215000',origin='2026-12-18T21:49:00+09:00',report='2026-12-18T21:52:00+09:00',idx=1,mag='2.8',mx='2');flash=early()
   nk=p.archive(st,new);fk=p.archive(st,flash)
   ar={'relation':'prior_changed','case_id':'ce24b79d-7466-52e3-b89c-2ca46ec6adb1','category':'災害'};br={'relation':'first_report','case_id':'','category':'災害'}
   db={'n':row(new,nk,state='review',reason='tracking_case_mismatch',raw_answer=ar,answer={'route':'continuation_candidate'}),'f':row(flash,fk,state='classified',raw_answer=br,answer={'route':'new_candidate'})}
   folder=st/'ai_audit'/'51852837340-1';folder.mkdir(parents=True)
   def log(seq,stage,i,a):
    record={'run_id':'51852837340','attempt':'1','sequence':seq,'stage':stage,'request':{'input':json.dumps(i)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps(a)}]}]}}
    (folder/f'{seq:04d}-fixture.json').write_text(json.dumps(record))
   log(8,'classification',new,{new['id']:ar});log(10,'comparison',[old,new],{'same_event':'yes'});log(11,'tracking',{'current_article':p.source_full(p.event_article(new))},{'event_id':'ce24b79d-7466-52e3-b89c-2ca46ec6adb1'});log(24,'classification',flash,{flash['id']:br})
   preserved=copy.deepcopy(db)
   self.assertEqual(p.fifth_audit_corrections(st,db,[],[],{},NOW),(0,2))
   for k in ('n','f'):
    self.assertEqual(db[k]['state'],'ready');self.assertEqual(db[k]['fifth_audit_history']['raw_answer'],preserved[k]['raw_answer']);self.assertEqual(db[k]['body_key'],preserved[k]['body_key']);self.assertNotIn('raw_answer',db[k])
   self.assertEqual(p.fifth_audit_corrections(st,db,[],[],{},NOW),(0,0));preserved['n']['editorial_correction']='protected';self.assertEqual(p.fifth_audit_corrections(st,preserved,[],[],{},NOW),(0,1))
 def test_egov_existing_schema_bounded_anchors_and_corrected_watch(self):
  url='https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id=410080081&Mode=1'
  q=dict(feed='egov_result',publisher='e-Gov',rss_title='法令案',source_url=url,date='2026-12-25T00:00:00+09:00',body='案件番号 410080081 命令等の公布日 2026年12月23日',body_kind='publisher_article_body')
  proof={'event_id':'ex','category':'政策・制度','event_name':'法令案','articles':[p.event_article(q)]};hook=Mock(return_value={})
  p.edit_report(q,{'category':'政策・制度','route':'continuation_candidate'},[proof],hook)
  f=hook.call_args.args[0]['text']['format']['schema']['properties'];self.assertEqual(f['relation']['enum'],['same_event','uncertain']);self.assertEqual(f['identity_matches']['maxItems'],1);self.assertEqual(f['identity_matches']['items']['properties']['anchors']['maxItems'],2)
  self.assertEqual(p.egov_promulgation_guard(q,{'next_watch':'追加の公布予定はありません。'},NOW),'egov_promulgated_watch_conflict');self.assertIsNone(p.egov_promulgation_guard(q,{'next_watch':'本文に今後の予定の記載なし。'},NOW))

 def test_operator_revision_is_existing_historical_attachment_not_new_case(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);eid='a99705a7-78fb-56e1-b617-aa896536d1f6';oldkey='954303e5e3aa31a2e860483b22e2aa4aa73dd888d381f695864bf09b839e017d'
   title='「情報通信技術の進展等に対応するための刑事訴訟法等の一部を改正する法律の施行に伴う関係政令の整備及び経過措置に関する政令案」に関する意見募集の結果について';office='法務省刑事局刑事法制管理官法制企画第三係'
   def q(case,details):return dict(id='r'+case,feed='egov_result',publisher='e-Gov',rss_title=title,source_url=f'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id={case}&Mode=1',date='2026-12-23T00:00:00+09:00',body_kind='publisher_article_body',body=title+' カテゴリー 刑事 案件番号 '+case+' 行政手続法に基づく手続か 行政手続法に基づく手続 '+details+' 問合せ先 '+office)
   prior=q('300090077','案の公示日 2026年10月29日 結果の公示日 2026年12月23日 提出意見数 3 新たに修正案を立案し意見募集を開始したことに伴い、命令等を定めないこととした。');new=q('300090078','案の公示日 2026年11月12日 結果の公示日 2026年12月23日 提出意見数 9 「（命令等をさだめないもの）」は誤記である。')
   original=p.payload_id
   with patch.object(p,'payload_id',side_effect=lambda x:oldkey if x['source_url']==prior['source_url'] else original(x)):
    self.assertEqual(p.archive(st,prior),oldkey);nk=p.archive(st,new);a=p.event_article(prior)
    raw={'relation':'first_report','category':'政策・制度'};db={'n':row(new,nk,state='review',reason='retry_format',raw_answer=raw,answer={'route':'new_candidate'})};folder=st/'ai_audit'/'51852837340-1';folder.mkdir(parents=True)
    (folder/'0002-fixture.json').write_text(json.dumps({'run_id':'51852837340','attempt':'1','sequence':2,'stage':'classification','request':{'input':json.dumps(new)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps({new['id']:raw})}]}]}}))
    private={'event_id':eid,'event_name':title,'category':'政策・制度','article_count':1,'articles':[a],'current_stage':'意見募集結果公表・命令等を定めないことの公表','summary':'先行結果','latest':'先行結果','next_watch':'確認','progress_count':0,'progress_history':[],'lifecycle':'active','created_at':NOW.isoformat()}
    (st/'tracking').mkdir();p.atomic_save(st/'tracking'/(eid+'.json'),private);old=p.public_event(private);events=[copy.deepcopy(old)];public=[copy.deepcopy(old)];out={eid:{'status':'confirmed','event':copy.deepcopy(old)}}
    self.assertEqual(p.operator_verified_revised_egov(st,db,events,public,out,NOW),1);self.assertEqual(len(public),1);self.assertEqual(public[0]['event_id'],eid);self.assertEqual(public[0]['article_count'],2);self.assertIn('修正案9件',public[0]['summary']);self.assertEqual(public[0]['progress_count'],0);self.assertNotIn('editorial_audit_history',public[0]);self.assertEqual(db['n']['raw_answer'],raw);self.assertEqual(p.operator_verified_revised_egov(st,db,events,public,out,NOW),0)

if __name__=='__main__':unittest.main()
