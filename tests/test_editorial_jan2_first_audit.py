import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit104(unittest.TestCase):
 def test_no_archive_is_noop(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'review','raw_answer':{'a':1}}};before=copy.deepcopy(db)
   self.assertFalse(any(p.repair_jan2_first_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()));self.assertEqual(db,before)
 def test_wrong_body_or_prior_edit_cannot_change(self):
  key='88035d49d365f23ddcb48e67278ad39290109df770c4bafc8b278bd1641c606a'
  raw={'fact_basis':'material_decision','reason':'前年の基本合意','relation':'prior_changed'}
  q={'source_url':'https://example.com','date':'2026-12-25','rss_title':'新契約','body':'同年の基本合意','feed':'prtimes','id':'r1'}
  for protected in (False,True):
   db={'a':{'state':'review','reason':'prior_case_missing','body_key':key,'raw_answer':raw,'editorial_correction':'prior' if protected else ''}};before=copy.deepcopy(db)
   with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run:(q,{'r1':raw}) if seq==24 else None),patch.object(p,'body',return_value=q):
    self.assertFalse(any(p.repair_jan2_first_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()));self.assertEqual(db,before)
 def test_prompts_require_bilateral_grounding_and_separate_topics(self):
  self.assertIn('両側それぞれから',p.c.PAIR_AUDIT_SUFFIX)
  self.assertIn('同年の基本合意を前年',p.c.SINGLE_PROMPT)
  self.assertIn('独立する複数の施策',p.c.SINGLE_PROMPT)
if __name__=='__main__':unittest.main()
