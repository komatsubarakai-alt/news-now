import copy,sys,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from pending_peer import _candidate,_docomo_distinct_incidents,PendingPeers

class Dec28AuditTest(unittest.TestCase):
 def test_docomo_disjoint_full_restoration(self):
  base={'feed':'docomo_network','body_kind':'publisher_article_body','rss_title':'携帯電話サービスがご利用しづらい状況','date':'2026-11-16T09:00:00+09:00','publisher':'NTTドコモ'}
  a=dict(base,id='a',source_url='https://www.docomo.ne.jp/info/network/kanto/pages/261111_13_m.html',body='11月11日午後7時17分に完全復旧し、現在サービスが正常にご利用いただけることを確認しました。 １．発生日時 2026年11月11日（水曜）午前10時34分から2026年11月11日（水曜）午後7時17分まで ２．影響エリア 全国')
  b=dict(base,id='b',source_url='https://www.docomo.ne.jp/info/network/kanto/pages/261116_02_m.html',body='１．発生日時 2026年11月16日（月曜）午前10時02分から継続中 ２．影響エリア 全国')
  self.assertTrue(_docomo_distinct_incidents(a,b));self.assertFalse(_candidate(a,b))
  self.assertEqual(p.compare_full(b,a,lambda _:self.fail('no paid comparison'))['same_event'],'no')
  self.assertFalse(_docomo_distinct_incidents(a,dict(b,body=b['body'].replace('11月16日','11月11日'))))
  self.assertFalse(_docomo_distinct_incidents(dict(a,body=a['body'].replace('完全復旧','復旧予定')),b))
  self.assertFalse(_docomo_distinct_incidents(dict(a,source_url='https://unverified.example/info/network/kanto/pages/261111_13_m.html'),b))
  self.assertFalse(_docomo_distinct_incidents(dict(a,body=a['body'].replace('11月11日（水曜）午後7時17分まで','11月17日（水曜）午後7時17分まで')),b))
 def test_exact_website_withdrawal_and_idempotence(self):
  seq,key,eid=p._DEC28_WEBSITE_AUDIT[0];raw={'fact_basis':'material_decision','category':'企業・組織','relation':'first_report','case_id':''}
  q={'id':'r','feed':'prtimes','rss_title':'コーポレートサイトを全面リニューアル','body':'企業理念とデザインを刷新','source_url':'url','date':'date'}
  db={'x':{'body_key':key,'state':'accepted','event_id':eid,'raw_answer':raw,'answer':{'route':'new_candidate'}}}
  event={'event_id':eid,'articles':[{'verified_body_key':key}]}
  events=[copy.deepcopy(event)];public=[copy.deepcopy(event)];outbox={eid:{'event':copy.deepcopy(event),'status':'confirmed'}}
  with patch.object(p,'_exact_audit',side_effect=lambda _,n,*args,**kw:(q,{'r':raw}) if n==seq else None),patch.object(p,'body',side_effect=lambda _,k:q if k==key else None),patch.object(p,'payload_id',return_value=key),patch.object(p,'load',return_value=copy.deepcopy(event)),patch.object(p,'correct_verified_tracking_event',return_value=0):
   stats=p.repair_dec28_audit(Path('private'),db,events,public,outbox,datetime.now(timezone.utc),'rev')
   self.assertEqual(stats['website_rows'],1);self.assertEqual(stats['website_withdrawals'],1);self.assertEqual(public,[])
   self.assertEqual(events[0]['publication_status'],'held');self.assertEqual(outbox[eid]['status'],'withdrawn_editorial')
   self.assertEqual(db['x']['raw_answer'],raw);self.assertEqual(db['x']['previous_event_id'],eid)
   self.assertEqual(sum(p.repair_dec28_audit(Path('private'),db,events,public,outbox,datetime.now(timezone.utc),'rev').values()),0)
 def test_protected_expanded_case_not_withdrawn(self):
  seq,key,eid=p._DEC28_WEBSITE_AUDIT[0];raw={'fact_basis':'material_decision','category':'企業・組織','relation':'first_report','case_id':''}
  q={'id':'r','feed':'prtimes','rss_title':'コーポレートサイトを全面リニューアル','body':'紹介','source_url':'url','date':'date'}
  db={'x':{'body_key':key,'state':'accepted','event_id':eid,'raw_answer':raw,'answer':{'route':'new_candidate'}}};before=copy.deepcopy(db)
  e={'event_id':eid,'articles':[{'verified_body_key':key},{'verified_body_key':'new'}]}
  with patch.object(p,'_exact_audit',side_effect=lambda _,n,*args,**kw:(q,{'r':raw}) if n==seq else None),patch.object(p,'body',side_effect=lambda _,k:q if k==key else None),patch.object(p,'payload_id',return_value=key),patch.object(p,'load',return_value=e),patch.object(p,'correct_verified_tracking_event',return_value=0):
   self.assertEqual(sum(p.repair_dec28_audit(Path('private'),db,[e],[e],{eid:{'event':e,'status':'confirmed'}},datetime.now(timezone.utc),'rev').values()),0)
   self.assertEqual(db,before)
