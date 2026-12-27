import sys,unittest,copy
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from pending_peer import normalize_docomo_pair

class Dec28SecondAuditTest(unittest.TestCase):
 def report(self,id,num,stamp,extra='',start='11月11日'):
  return {'id':id,'feed':'docomo_network','body_kind':'publisher_article_body','source_url':f'https://www.docomo.ne.jp/info/network/kanto/pages/261111_{num}_m.html','body':f'【第{num}報】携帯電話サービス（5G SA（Standalone）の音声通話・データ通信・SMS）がご利用しづらい状況について（11月11日午後{stamp}時30分時点） １．発生日時 2026年{start}（水曜）午前10時34分から継続中 ２．影響エリア 全国 ３．対象サービスと影響 '+extra}
 def test_comparison_missing_ids_and_intervening_update(self):
  a=self.report('a','3',0).copy();a['body']=a['body'].replace('第3報','第三報');b=self.report('b','6',3,'不正アクセスの形跡やサイバー攻撃を示す事象は確認されておりません');b['body']=b['body'].replace('第6報','第六報')
  proof={x['id']:{'e001':x['body']} for x in (a,b)}
  raw={'same_event':'yes','relation':'unchanged','earlier_id':'','later_id':'','evidence_a':['e001'],'evidence_b':['e001']}
  with patch.object(p.c,'evidence_ok',return_value=True):
   fixed=normalize_docomo_pair(raw,a,b,proof);self.assertEqual(('a','b','changed'),(fixed['earlier_id'],fixed['later_id'],fixed['relation']))
   self.assertIsNone(normalize_docomo_pair(dict(raw,earlier_id='b'),a,b,proof));self.assertIsNone(normalize_docomo_pair(raw,a,dict(b,body=b['body'].replace('2026年11月11日','2026年11月16日')),proof))
 def test_actual_wave_not_excluded(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'沿岸の海域ではうねりを伴った大しけとなっている所があります。'}
  a={'route':'out_of_scope','category':'対象外'};r={'fact_basis':'routine_forecast','relation':'not_applicable'}
  self.assertEqual(p._audit_route_guard(q,r,a)['route'],'unresolved')
  self.assertEqual(p._audit_route_guard(dict(q,body='大しけとなる見込みです'),r,a),a)
 def test_explicit_r06_uplift_only(self):
  import xml.etree.ElementTree as ET
  from jma_edition import compact_xml
  from test_editorial_jma_system import make_q
  q=make_q(kind='VPWW59',name='波浪警報',status='発表',code='07',title='気象警報・注意報（Ｒ０６）（波浪）')
  root=p.jma_roots(q)[0];k=p.jma_child(p.jma_child(p.jma_child(p.jma_child(root,'Body'),'Warning'),'Item'),'Kind')
  last=ET.SubElement(k,'LastKind');ET.SubElement(last,'Name').text='波浪注意報';ET.SubElement(last,'Code').text='16'
  q['body']=compact_xml(ET.tostring(root,encoding='unicode'));self.assertTrue(p._r06_explicit_uplift(q));self.assertEqual(p._audit_route_guard(q,{'relation':'unknown'},{'route':'unresolved'})['progress'],'changed')
  self.assertFalse(p._r06_explicit_uplift(dict(q,body=q['body'].replace('波浪注意報','強風注意報'))))
 def test_accessory_launch_hold_not_recall(self):
  q={'feed':'prtimes','rss_title':'ローダウンキット新発売','body':'品番 A 価格(税込) 500円 発売中'};a={'route':'new_candidate','category':'企業・組織'}
  self.assertEqual(p._audit_route_guard(q,{},a)['route'],'unresolved');self.assertEqual(p._audit_route_guard(dict(q,body=q['body']+' リコール'),{},a),a)
 def test_exact_product_withdrawal(self):
  key='1ee127400e1624c55381ddaad86e7cdacb30d1be17a9b57118277b65fe24cec9';eid='0ab03904-d05c-5e5f-a567-1d27179ecb53';raw={'fact_basis':'material_decision','category':'企業・組織','relation':'first_report','case_id':''};q={'id':'r','feed':'prtimes','rss_title':'ローダウンキット新発売','body':'品番','source_url':'url','date':'date'}
  db={'x':{'body_key':key,'state':'accepted','event_id':eid,'raw_answer':raw,'answer':{'route':'new_candidate'}}};e={'event_id':eid,'articles':[{'verified_body_key':key}]};events=[copy.deepcopy(e)];public=[copy.deepcopy(e)];outbox={eid:{'event':copy.deepcopy(e),'status':'confirmed'}}
  with patch.object(p,'_exact_audit',side_effect=lambda _,n,*args,**kw:(q,{'r':raw}) if n==17 else None),patch.object(p,'body',side_effect=lambda _,k:q if k==key else None),patch.object(p,'payload_id',return_value=key),patch.object(p,'load',return_value=copy.deepcopy(e)):
   stats=p.repair_dec28_second_audit(Path('private'),db,events,public,outbox,datetime.now(timezone.utc),'rev');self.assertEqual(stats['product_withdrawals'],1);self.assertEqual(public,[]);self.assertEqual(db['x']['raw_answer'],raw);self.assertEqual(db['x']['previous_event_id'],eid);self.assertEqual(p.repair_dec28_second_audit(Path('private'),db,events,public,outbox,datetime.now(timezone.utc),'rev')['product_withdrawals'],0)
