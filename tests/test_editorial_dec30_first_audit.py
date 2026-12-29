import sys,unittest,tempfile,copy
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
class Dec30Audit(unittest.TestCase):
 def test_disjoint_release_and_actual_reports(self):
  a={'feed':'jma_extra','body_kind':'official_xml','body':'十勝地方気象解説情報（大雪） 大雪警報を解除しました 雪の実況 これで十勝地方気象解説情報は終了します','source_url':'https://www.data.jma.go.jp/developer/xml/data/20261225225027_0_VPFJ51_014030.xml'}
  b={'feed':'jma_extra','body_kind':'official_xml','body':'石垣島地方気象台 八重山地方気象解説情報（高波・強風） うねりを伴う高波に警戒','source_url':'https://www.data.jma.go.jp/developer/xml/data/20261226014813_0_VPFJ50_474000.xml'}
  self.assertTrue(p._jma_disjoint_pair(a,b));self.assertFalse(p._jma_disjoint_pair(a,a))
  self.assertEqual(p.compare_full(a,b,lambda _:self.fail('paid call'))['same_event'],'no')
  q={'feed':'sapporo_city','body':'消防局の職員を名乗る人から、個人情報を聞き出そうとする不審な電話がかかってきたとの情報が多く寄せられています。'}
  self.assertTrue(p._reported_impersonation(q));self.assertFalse(p._reported_impersonation(q|{'body':'不審な電話に注意しましょう'}))
  snow={'feed':'sapporo_city','source_url':'https://www.city.sapporo.jp/s132/154792.html','body':'雪道の自己転倒による救急搬送件数(速報) 15時00分時点 平日のみ毎日15時00分時点の情報'}
  self.assertTrue(p._snow_fall_snapshot(snow));self.assertFalse(p._snow_fall_snapshot(snow|{'source_url':'https://www.city.sapporo.jp/other'}))
 def test_exact_phone_repair_preserves_source(self):
  key='d74d83ca647144be16997f4d154b6dbd6205b3611474e16945302deee8d0884c'
  q={'id':'r52','feed':'sapporo_city','source_url':'https://www.city.sapporo.jp/s128/172901.html','date':'2026-11-17','rss_title':'不審電話に関する情報','body_kind':'publisher_article_body','body':'消防局の職員を名乗る人から、個人情報を聞き出そうとする不審な電話がかかってきたとの情報が多く寄せられています。'}
  raw={'category':'対象外','fact_basis':'other_non_event','relation':'not_applicable','case_id':'','reason':'注意喚起','evidence_ids':['e001']}
  v={'body_key':key,'state':'excluded','raw_answer':copy.deepcopy(raw),'answer':{'category':'対象外'},'row':{'keep':1}}
  now=datetime.now(timezone.utc)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:(q,{'r52':raw}) if seq==8 else None),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p.c,'proof_candidates',return_value={'e001':q['body']}),patch.object(p.c,'editorial_answer',return_value={'category':'事件・事故','route':'unresolved'}):
   for extra in ({'state':'accepted'},{'event_id':'unrelated'},{'raw_answer':{} }):
    self.assertEqual(p.repair_dec30_first_audit(Path(d),{'v':copy.deepcopy(v)|extra},[],[],{},now,'v')['classification_rows'],0)
   self.assertEqual(p.repair_dec30_first_audit(Path(d),{'v':v},[],[],{},now,'v')['classification_rows'],1)
   self.assertEqual(v['answer']['category'],'事件・事故');self.assertEqual(v['state'],'review');self.assertEqual(v['raw_answer'],raw);self.assertEqual(v['row'],{'keep':1})
   self.assertEqual(p.repair_dec30_first_audit(Path(d),{'v':v},[],[],{},now,'v')['classification_rows'],0)
 def test_public_repairs_only_exact_single_source(self):
  now=datetime.now(timezone.utc)
  targets=[
   (12,13,'a7813015b2820cd523a872255830b427e92507b61fadd91cf24f0a507f8f0452','f67f75b9-d8d8-5088-bbf6-a8e2168ee502','企業・組織','material_decision','ギバース加入特典 新規契約またはお乗換え キャッシュバック 本キャンペーン クーポンコード','https://prtimes.com/example','prtimes','特典開始'),
   (19,20,'219c903421968b479a6bb694939f0df6af14d43115d24ee61452046be18babf9','8bbfb8c2-3828-588a-b823-5cfc5c8066a5','災害','observed_event','雪道の自己転倒による救急搬送件数(速報) 15時00分時点 平日のみ毎日15時00分時点の情報','https://www.city.sapporo.jp/s132/154792.html','sapporo_city','合計13人')]
  for seq,track,key,eid,cat,basis,txt,url,feed,latest in targets:
   q={'id':'r1','feed':feed,'source_url':url,'date':'2026-12-25','rss_title':'検証','body_kind':'publisher_article_body','body':txt}
   raw={'category':cat,'fact_basis':basis,'relation':'first_report','case_id':'','reason':'旧判定','evidence_ids':['e001']}
   row={'body_key':key,'state':'accepted','raw_answer':copy.deepcopy(raw),'answer':{'category':cat},'event_id':eid,'row':{'keep':1}}
   event={'event_id':eid,'category':cat,'event_name':'検証','latest':latest,'article_count':1,'articles':[{'verified_body_key':key}]}
   tr={'relation':'new_event','latest':latest};inp={'current_article':{'title':'検証'}}
   def audit(state,n,stage,run=None):
    return (q,{'r1':raw}) if n==seq else (inp,tr) if n==track else None
   with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=audit),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p,'event_article',return_value=inp['current_article']),patch.object(p,'source_full',return_value=inp['current_article']),patch.object(p,'load',return_value=copy.deepcopy(event)),patch.object(p.c,'proof_candidates',return_value={'e001':q['body']}),patch.object(p.c,'editorial_answer',return_value={'category':'対象外' if seq==12 else '事件・事故'}),patch.object(p,'publication_issues',return_value=[]),patch.object(p,'atomic_save'),patch.object(p,'validate_saved_update'):
    events=[copy.deepcopy(event)];public=[copy.deepcopy(event)];outbox={eid:{'event':copy.deepcopy(event),'status':'confirmed'}}
    stats=p.repair_dec30_first_audit(Path(d),{'v':row},events,public,outbox,now,'v')
    self.assertEqual(stats['classification_rows'],1);self.assertEqual(stats['tracking_answers'],1);self.assertEqual(row['raw_answer'],raw);self.assertEqual(row['row'],{'keep':1})
    if seq==12:
     self.assertEqual(stats['withdrawals'],1);self.assertEqual(public,[]);self.assertEqual(row['state'],'excluded')
    else:
     self.assertEqual(stats['public_repairs'],1);self.assertEqual(public[0]['category'],'事件・事故');self.assertNotIn('13人',public[0]['latest'])
    self.assertEqual(p.repair_dec30_first_audit(Path(d),{'v':row},events,public,outbox,now,'v')['classification_rows'],0)
