import sys,unittest,tempfile,copy
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
class Audit95(unittest.TestCase):
 def test_markets_distinct(self):
  a={'feed':'prtimes','rss_title':'蓄電所 2MW・1基の2026年11月の売上','body':'当社の計算 複合商品の待機を二重に数えていた 料金を引く前'}
  b={'feed':'prtimes','rss_title':'電気の値段が0.01円の時間','body':'0.01円だった回数を数え 調査の期間を改めました'}
  self.assertTrue(p._audited_distinct_market_metrics(a,b));self.assertFalse(p._audited_distinct_market_metrics(a,a));self.assertFalse(p._audited_distinct_market_metrics(a,b|{'body':'別の調査'}))
  self.assertEqual(p.compare_full(a,b,lambda _:self.fail('paid request'))['same_event'],'no')
 def test_exact_repair_preserves_raw_and_is_idempotent(self):
  key='e34d3e62454f3168748a5ac0083686e0ec85292603036b7f14d1b5b3b55f00b4'
  q={'id':'r10','feed':'prtimes','source_url':'https://prtimes.com/example','date':'2026-12-23','rss_title':'試算','body':'複合商品の待機を二重に数えていた。当社の計算。この先の売上を示すものではありません。'}
  raw={'category':'企業・組織','fact_basis':'actual_change','relation':'prior_changed','case_id':'','reason':'旧','evidence_ids':['e001']}
  v={'state':'review','reason':'prior_case_missing','body_key':key,'raw_answer':copy.deepcopy(raw),'answer':{'category':'企業・組織'},'row':{'keep':1}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:(q,{'r10':raw}) if seq==19 else None),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p.c,'proof_candidates',return_value={'e001':q['body']}),patch.object(p.c,'editorial_answer',return_value={'category':'対象外','route':'out_of_scope'}):
   now=datetime.now(timezone.utc);state=Path(d)
   for extra in ({'state':'accepted'},{'event_id':'other'},{'raw_answer':{}},{'reason':'other'}):
    self.assertEqual(p.repair_dec30_second_audit(state,{'r':copy.deepcopy(v)|extra},now)['classification_rows'],0)
   self.assertEqual(p.repair_dec30_second_audit(state,{'r':v},now)['classification_rows'],1);self.assertEqual(v['state'],'excluded');self.assertEqual(v['raw_answer'],raw);self.assertEqual(v['row'],{'keep':1})
   self.assertEqual(p.repair_dec30_second_audit(state,{'r':v},now)['classification_rows'],0)
 def test_exact_pair_marker(self):
  a={'id':'a','feed':'prtimes','source_url':'https://prtimes.com/a','date':'2026-12-28','rss_title':'電気の値段が0.01円の時間','body':'0.01円だった回数を数え 調査の期間を改めました'}
  b={'id':'b','feed':'prtimes','source_url':'https://prtimes.com/b','date':'2026-12-23','rss_title':'2MW・1基の2026年11月の売上','body':'当社の計算 複合商品の待機を二重に数えていた 料金を引く前'}
  raw={'same_event':'yes','relation':'changed','earlier_id':'b','later_id':'a','evidence_a':['e001'],'evidence_b':['e001']}
  now=datetime.now(timezone.utc)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:([a,b],raw) if seq==21 else None),patch.object(p,'body',side_effect=lambda state,key:{p.payload_id(a):a,p.payload_id(b):b}.get(key)),patch.object(p.c,'proof_candidates',side_effect=lambda q:{'e001':q['body']}),patch.object(p.c,'accept_pair',return_value=True):
   state=Path(d);self.assertEqual(p.repair_dec30_second_audit(state,{},now)['pair_answers'],1);fixed=p.load(state/'pair_audit_repairs'/'52660471325-1.json',{})['pairs'][0];self.assertEqual(fixed['original_response'],raw);self.assertEqual(fixed['corrected_verdict']['same_event'],'no');self.assertEqual(fixed['corrected_verdict']['earlier_id'],'');self.assertEqual(p.repair_dec30_second_audit(state,{},now)['pair_answers'],0)
 def test_normalized_warning_keeps_review_route(self):
  key='57327ccb8698996aa537678765cff8314e1cbfa44d2d069ab0e9acafc64c2d11'
  q={'id':'r129','feed':'jma_extra','source_url':'https://example.com/jma','date':'2026-12-26','rss_title':'警報','body':'警報継続'}
  raw={'category':'災害','fact_basis':'actual_change','relation':'unknown','case_id':'','reason':'府県単位でも波浪警報は発表','evidence_ids':['e001']}
  canonical={'category':'災害','route':'unresolved','reason':'新潟県の波浪警報は府県単位で継続。府県単位で暴風警報を解除。'}
  row={'state':'review','body_key':key,'raw_answer':raw,'answer':canonical};now=datetime.now(timezone.utc)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:(q,{'r129':raw}) if seq==10 else None),patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key):
   state=Path(d);self.assertEqual(p.repair_dec30_second_audit(state,{'r':row},now)['normalized_rows'],1);self.assertEqual(row['state'],'review');self.assertEqual(row['answer'],canonical);self.assertEqual(p.repair_dec30_second_audit(state,{'r':row},now)['normalized_rows'],0)
 def test_duplicate_pair_evidence_is_audited(self):
  a={'id':'a','feed':'docomo_network','source_url':'https://example.com/a','date':'2026-11-11','rss_title':'第六報','body':'第五報からの更新情報はありません。'}
  b=dict(a,id='b',source_url='https://example.com/b',rss_title='第五報',body='原因調査中。')
  raw={'same_event':'yes','relation':'unchanged','earlier_id':'b','later_id':'a','evidence_a':['e001'],'evidence_b':['e001','e001']};corrected=raw|{'evidence_b':['e001']}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda state,seq,stage,run=None:([a,b],raw) if seq==16 else None),patch.object(p,'body',side_effect=lambda state,key:{p.payload_id(a):a,p.payload_id(b):b}.get(key)),patch.object(p.c,'proof_candidates',return_value={'e001':'根拠'}),patch.object(p,'normalize_docomo_pair',return_value=corrected),patch.object(p.c,'accept_pair',return_value=True):
   state=Path(d);self.assertEqual(p.repair_dec30_second_audit(state,{},datetime.now(timezone.utc))['pair_answers'],1);self.assertEqual(p.load(state/'pair_audit_repairs'/'52660471325-1.json',{})['pairs'][0]['corrected_verdict'],corrected)
