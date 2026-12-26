import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c
NOW=datetime(2026,12,26,tzinfo=timezone.utc)

class TenthAudit(unittest.TestCase):
 def test_exclusion_category_compatibility_and_exact_raw_history(self):
  key='9acd556b6b2e1414db5473cfbecdc35120009c83d2bd7acc767b59ef2c0fdee6'
  q={'id':'x','body':'警報級の大雨となるおそれがあります。','source_url':'https://example.test/','date':'2026-12-19T06:00:00+09:00','feed':'jma_extra','rss_title':'予報','evidence_candidates':{}}
  raw={'fact_basis':'routine_forecast','category':'災害','relation':'not_applicable','case_id':'','evidence_ids':[],'reason':'条件付き予報'}
  normal={'category':'対象外','route':'out_of_scope'}
  db={k:{'body_key':key,'state':'excluded','raw_answer':copy.deepcopy(raw),'answer':copy.deepcopy(normal)} for k in ('a','b')}
  self.assertIn('category は必ず「対象外」',c.SINGLE_PROMPT)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=q),patch.object(p,'payload_id',return_value=key),patch.object(p,'_exact_audit',return_value=(q,{'x':raw})),patch.object(c,'editorial_answer',return_value=normal):
   st=Path(d)
   bad=copy.deepcopy(db);bad['a']['raw_answer']['category']='対象外';self.assertEqual(p.audit_tenth_exclusion_category(st,bad,NOW),0)
   bad=copy.deepcopy(db);bad['a']['state']='accepted';self.assertEqual(p.audit_tenth_exclusion_category(st,bad,NOW),0)
   self.assertEqual(p.audit_tenth_exclusion_category(st,db,NOW),1)
   for r in db.values():
    self.assertEqual(r['state'],'excluded');self.assertEqual(r['answer'],normal);self.assertEqual(r['raw_answer'],raw)
    self.assertEqual(r['tenth_exclusion_audit']['verified_category'],'対象外')
   self.assertEqual(p.audit_tenth_exclusion_category(st,db,NOW),0)
