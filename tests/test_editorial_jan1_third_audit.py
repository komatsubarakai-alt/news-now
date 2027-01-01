import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import review_retry as rr
import title_screen_pilot as tsp
class Audit102(unittest.TestCase):
 def test_no_archive_no_change(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'accepted','event_id':'x','raw_answer':{'a':1}}};old=p.copy.deepcopy(db)
   self.assertEqual(p.repair_jan1_third_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)),{'classification_rows':0,'tracking_answers':0,'public_repairs':0,'withdrawals':0,'title_answers':0})
   self.assertEqual(db,old)
 def test_changed_body_cannot_apply(self):
  with tempfile.TemporaryDirectory() as d:
   q={'source_url':'https://example.com','date':'2026-12-25','rss_title':'報告','body':'異なる原文','feed':'sapporo_city','id':'r61'}
   raw={'fact_basis':'other_non_event','category':'対象外'};db={'a':{'state':'excluded','raw_answer':raw,'body_key':'ffc33366163cd7b15a8ce227da0e243625a398b8715d8b488a13fc499dd6bc60'}}
   old=p.copy.deepcopy(db)
   with patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run:(q,{'r61':raw}) if seq==3 else None),patch.object(p,'body',return_value=q):
    self.assertEqual(p.repair_jan1_third_audit(Path(d),db,[],[],{},datetime.now(timezone.utc))['classification_rows'],0)
   self.assertEqual(db,old)
 def test_exact_audited_hold_not_retried_on_policy_revision(self):
  v={'state':'review','reason':'unresolved','body_key':'same','editorial_correction':'2027-01-01-third-audit','review_retry':{'policy_revision':'old'}}
  q={'a':v};old=p.copy.deepcopy(q)
  result=rr.prepare_review_retries(q,[],{},body_loader=lambda k:None,now=datetime.now(timezone.utc),policy_revision='new')
  self.assertEqual(result['protected'],1);self.assertEqual(q,old)
 def test_body_decision_with_invalid_anchor_is_fail_open(self):
  self.assertFalse(tsp.candidate({'title':'競り納め開催'},{'decision':'body','reason':'none','anchor':'開催'}))
if __name__=='__main__':unittest.main()
