import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import title_screen_pilot as tsp
class Audit101(unittest.TestCase):
 def test_no_archive_no_mutation(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'accepted','event_id':'x','raw_answer':{'a':1}}};old=p.copy.deepcopy(db)
   self.assertEqual(p.repair_jan1_second_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)),{'classification_rows':0,'tracking_answers':0,'public_repairs':0,'withdrawals':0})
   self.assertEqual(db,old)
 def test_incorrect_anchor_never_excludes(self):
  x={'title':'新作ゲームを2027年配信予定'}
  self.assertFalse(tsp.candidate(x,{'decision':'candidate','reason':'promotion','anchor':'配信'}))
  self.assertFalse(tsp.candidate(x,{'decision':'body','reason':'none','anchor':'配信'}))
  self.assertTrue(tsp.candidate(x,{'decision':'candidate','reason':'entertainment','anchor':'配信'}))
 def test_mutated_body_cannot_apply_audit(self):
  with tempfile.TemporaryDirectory() as d:
   key='ffc33366163cd7b15a8ce227da0e243625a398b8715d8b488a13fc499dd6bc60'
   q={'source_url':'https://example.com','date':'2026-12-25','rss_title':'報告','body':'違う原文','feed':'sapporo_city','id':'r61'}
   raw={'fact_basis':'routine_forecast','category':'対象外'}
   db={'a':{'state':'excluded','raw_answer':raw,'body_key':key}}
   old=p.copy.deepcopy(db)
   with patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run: (q,{'r61':raw}) if seq==24 else None),patch.object(p,'body',return_value=q):
    self.assertEqual(p.repair_jan1_second_audit(Path(d),db,[],[],{},datetime.now(timezone.utc))['classification_rows'],0)
   self.assertEqual(db,old)
if __name__=='__main__':unittest.main()
