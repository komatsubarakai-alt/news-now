import copy,hashlib,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from jma_edition import compact_xml

class ReviewedVolcanoMonitoring(unittest.TestCase):
 def test_exact_continuation_keeps_original_and_related_cases(self):
  now=p.date_time('2026-12-26T13:00:00+09:00')
  url='https://www.data.jma.go.jp/developer/xml/data/20261225070003_0_VFVO51_016000.xml'
  raw='<Report><Control><Status>通常</Status></Control><Head><InfoType>発表</InfoType><InfoKind>火山の状況に関する解説情報</InfoKind><EventID>108</EventID><ReportDateTime>2026-12-25T16:00:00+09:00</ReportDateTime></Head><Body><VolcanoInfo><Item><Kind><Name>レベル２</Name><Code>12</Code><Condition>継続</Condition></Kind><LastKind><Name>レベル２</Name><Code>12</Code></LastKind><Areas><Area><Name>十勝岳</Name><Code>108</Code></Area></Areas></Item></VolcanoInfo><VolcanoInfoContent><VolcanoHeadline>継続</VolcanoHeadline><VolcanoActivity>活動は継続しています。</VolcanoActivity><VolcanoPrevention>警戒してください。</VolcanoPrevention><NextAdvisory>次回発表予定。</NextAdvisory></VolcanoInfoContent></Body></Report>'
  q={'feed':'jma_eqvol','rss_title':'火山の状況に関する解説情報','body_kind':'official_xml','publisher':'気象庁','source_url':url,'source_refs':[url],'date':'2026-12-25T16:00:00+09:00','body':compact_xml(raw)}
  key=p.payload_id(q);pin={key:('十勝岳','108','12',hashlib.sha256(q['body'].encode()).hexdigest(),('十勝岳',))}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_VOLCANO_CONTINUING',pin):
   state=Path(d);p.archive(state,q);db={'a':{'body_key':key,'state':'ready','jma_ai_lane':True}}
   self.assertEqual(p.archive_reviewed_volcano_monitoring(state,copy.deepcopy(db),[{'event_name':'十勝岳の活動','articles':[]}],now),0)
   edited=copy.deepcopy(db);edited['a']['raw_answer']={'keep':True};self.assertEqual(p.archive_reviewed_volcano_monitoring(state,edited,[],now),0)
   self.assertEqual(p.archive_reviewed_volcano_monitoring(state,db,[],now),1)
   self.assertEqual(db['a']['jma_volcano_context']['status'],'継続');self.assertEqual(p.body(state,key),q)
   self.assertEqual(p.archive_reviewed_volcano_monitoring(state,db,[],now),0)

class ReviewedEruptionProof(unittest.TestCase):
 def test_missing_or_edited_official_sources_stay_pending(self):
  now=p.date_time('2026-12-26T13:00:00+09:00')
  ledger={k:{'body_key':k,'state':'ready'} for k in p._SUWANOSE_ERUPTION_KEYS}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);events=[];public=[];outbox={}
   missing=copy.deepcopy(ledger);missing.pop(p._SUWANOSE_ERUPTION_KEYS[1])
   self.assertEqual(p.machine_reviewed_suwanose_eruption(st,missing,events,public,outbox,now),0)
   edited=copy.deepcopy(ledger);edited[p._SUWANOSE_ERUPTION_KEYS[1]]['raw_answer']={'keep':True}
   self.assertEqual(p.machine_reviewed_suwanose_eruption(st,edited,events,public,outbox,now),0)
   self.assertEqual(p.machine_reviewed_suwanose_eruption(st,ledger,events,public,outbox,now),0)
   self.assertEqual(public,[]);self.assertEqual(outbox,{})

class ReviewedSurgeProof(unittest.TestCase):
 def test_missing_or_edited_level_four_proof_stays_pending(self):
  now=p.date_time('2026-12-26T13:00:00+09:00')
  keys=(p._NEMURO_SURGE_ISSUE,p._NEMURO_SURGE_END)
  ledger={'i':{'body_key':keys[0],'state':'ready'},'e':{'body_key':keys[1],'state':'jma_system_tracked'}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);events=[];public=[];outbox={}
   self.assertEqual(p.machine_reviewed_nemuro_surge(st,{'i':ledger['i']},events,public,outbox,now),0)
   edited=copy.deepcopy(ledger);edited['i']['raw_answer']={'keep':True}
   self.assertEqual(p.machine_reviewed_nemuro_surge(st,edited,events,public,outbox,now),0)
   self.assertEqual(p.machine_reviewed_nemuro_surge(st,ledger,events,public,outbox,now),0)
   self.assertEqual(public,[]);self.assertEqual(outbox,{})

class ReviewedSakurajimaProgress(unittest.TestCase):
 def test_unverified_or_edited_period_is_not_published(self):
  now=p.date_time('2026-12-26T13:00:00+09:00')
  keys=p._SAKURAJIMA_ACTIVITY_KEYS
  ledger={k:{'body_key':k,'state':'ready'} for k in keys}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);events=[];public=[];outbox={}
   self.assertEqual(p.machine_reviewed_sakurajima_activity(st,{keys[1]:ledger[keys[1]]},events,public,outbox,now),0)
   edited=copy.deepcopy(ledger);edited[keys[1]]['raw_answer']={'keep':True}
   self.assertEqual(p.machine_reviewed_sakurajima_activity(st,edited,events,public,outbox,now),0)
   self.assertEqual(p.machine_reviewed_sakurajima_activity(st,ledger,events,public,outbox,now),0)
   self.assertEqual(public,[])

class ReviewedAsoActivity(unittest.TestCase):
 def test_observed_sediment_ejection_not_eruption(self):
  now=p.date_time('2026-12-26T13:00:00+09:00')
  url='https://www.data.jma.go.jp/developer/xml/data/20261225070416_0_VFVO51_400000.xml'
  raw='<Report><Control><Status>通常</Status></Control><Head><InfoType>発表</InfoType><EventID>503</EventID><ReportDateTime>2026-12-25T16:00:00+09:00</ReportDateTime></Head><Body><VolcanoInfo><Item><Kind><Name>レベル２</Name><Code>12</Code><Condition>継続</Condition></Kind><LastKind><Name>レベル２</Name><Code>12</Code></LastKind><Areas><Area><Name>阿蘇山</Name><Code>503</Code></Area></Areas></Item></VolcanoInfo><VolcanoInfoContent><VolcanoHeadline>レベル２ 継続 １２月１８日から２５日１５時まで</VolcanoHeadline><VolcanoActivity>１８日及び２３日に実施した現地調査。両日とも湯だまり内で、高さ数ｍ程度の小規模な土砂噴出を確認しました。１１００トン（１５日１１００トン）。火山活動に変化が認められている。</VolcanoActivity></VolcanoInfoContent></Body></Report>'
  q={'feed':'jma_eqvol','rss_title':'火山の状況に関する解説情報','body_kind':'official_xml','publisher':'気象庁','source_url':url,'source_refs':[url],'date':'2026-12-25T16:00:00+09:00','body':compact_xml(raw)}
  k=p.payload_id(q)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_ASO_ACTIVITY_KEY',k):
   st=Path(d);p.archive(st,q);db={'a':{'body_key':k,'state':'ready','jma_ai_lane':True}};events=[];pub=[];out={}
   edited=copy.deepcopy(db);edited['a']['raw_answer']={'keep':True}
   self.assertEqual(p.machine_reviewed_aso_activity(st,edited,events,pub,out,now),0)
   self.assertEqual(p.machine_reviewed_aso_activity(st,db,[{'event_name':'阿蘇山の活動','articles':[]}],pub,out,now),0)
   self.assertEqual(p.machine_reviewed_aso_activity(st,db,events,pub,out,now),1)
   self.assertEqual(db['a']['state'],'accepted');self.assertEqual(len(pub),1);self.assertIn('土砂の噴出',pub[0]['summary']);self.assertNotIn('噴火が発生',pub[0]['summary'])
   self.assertEqual(p.machine_reviewed_aso_activity(st,db,events,pub,out,now),0)

class ReviewedNemuroPrior(unittest.TestCase):
 def test_no_attachment_without_exact_verified_originals_and_clean_queue(self):
  now=p.date_time('2026-12-26T13:00:00+09:00');keys=p._NEMURO_SURGE_PRIOR;db={'a':{'body_key':keys[0],'state':'ready'},'b':{'body_key':keys[0],'state':'ready'},'c':{'body_key':keys[1],'state':'ready'}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);ev=[];pub=[];out={};self.assertEqual(p.machine_attach_nemuro_prior(st,db,ev,pub,out,now),0)
   missing=copy.deepcopy(db);missing.pop('b');self.assertEqual(p.machine_attach_nemuro_prior(st,missing,ev,pub,out,now),0)
   edited=copy.deepcopy(db);edited['c']['raw_answer']={'keep':True};self.assertEqual(p.machine_attach_nemuro_prior(st,edited,ev,pub,out,now),0)
   self.assertEqual(pub,[]);self.assertEqual(out,{})

class ReviewedTottoriSnow(unittest.TestCase):
 def test_no_actual_snow_publication_from_one_or_edited_source(self):
  now=p.date_time('2026-12-26T14:00:00+09:00');keys=p._TOTTORI_SNOW_KEYS;db={k:{'body_key':k,'state':'ready'} for k in keys}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);ev=[];pub=[];out={};self.assertEqual(p.machine_reviewed_tottori_snow(st,db,ev,pub,out,now),0)
   self.assertEqual(p.machine_reviewed_tottori_snow(st,{keys[0]:db[keys[0]]},ev,pub,out,now),0)
   modified=copy.deepcopy(db);modified[keys[0]]['raw_answer']={'keep':True};self.assertEqual(p.machine_reviewed_tottori_snow(st,modified,ev,pub,out,now),0);self.assertEqual(pub,[])
