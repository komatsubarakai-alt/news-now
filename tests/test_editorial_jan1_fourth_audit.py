import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import review_retry as rr

class Audit103(unittest.TestCase):
 def test_no_archive_is_noop(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'accepted','event_id':'case','raw_answer':{'a':1}}};old=p.copy.deepcopy(db)
   stats=p.repair_jan1_fourth_audit(Path(d),db,[],[],{},datetime.now(timezone.utc))
   self.assertFalse(any(stats.values()));self.assertEqual(db,old)
 def test_different_body_cannot_repair(self):
  with tempfile.TemporaryDirectory() as d:
   q={'source_url':'https://example.com','date':'2026-12-26','rss_title':'気象解説','body':'降雪の範囲が広がり','feed':'jma_extra','id':'r1'}
   raw={'fact_basis':'routine_forecast','category':'対象外'}
   db={'a':{'state':'excluded','body_key':'07cb12b72c48a50aa2249de1f182ab399f775decbcb4ea412ebe4ab84dc7c332','raw_answer':raw}};old=p.copy.deepcopy(db)
   with patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run:(q,{'r1':raw}) if seq==9 else None),patch.object(p,'body',return_value=q):
    self.assertFalse(any(p.repair_jan1_fourth_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()))
   self.assertEqual(db,old)
 def test_live_observed_weather_not_forecast_only(self):
  raw={'category':'対象外','fact_basis':'routine_forecast','relation':'not_applicable'};normal={'category':'対象外','route':'out_of_scope'}
  for body in ('降雪の範囲が広がり。雪の実況。積雪や路面の凍結による交通障害に警戒。','２４時間降雪量。風や雪のピークは過ぎました。気象解説情報を終了します。'):
   q={'feed':'jma_extra','body_kind':'official_xml','body':body}
   a=p._audit_route_guard(q,raw,normal);self.assertEqual((a['category'],a['route'],a['progress']),('災害','unresolved','unknown'))
  q={'feed':'jma_extra','body_kind':'official_xml','body':'雪の予想。積雪や路面の凍結による交通障害に警戒。'}
  self.assertEqual(p._audit_route_guard(q,raw,normal),normal)
 def test_exact_hold_not_retried(self):
  q={'a':{'state':'review','reason':'unresolved','body_key':'same','editorial_correction':'2027-01-01-fourth-audit','review_retry':{'policy_revision':'old'}}};old=p.copy.deepcopy(q)
  result=rr.prepare_review_retries(q,[],{},body_loader=lambda k:None,now=datetime.now(timezone.utc),policy_revision='new')
  self.assertEqual(result['protected'],1);self.assertEqual(q,old)
if __name__=='__main__':unittest.main()
