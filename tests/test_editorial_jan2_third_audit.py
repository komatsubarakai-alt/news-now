import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit106(unittest.TestCase):
 def test_no_archive_is_noop(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'review','raw_answer':{'a':1}}};before=copy.deepcopy(db)
   self.assertFalse(any(p.repair_jan2_third_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()))
   self.assertEqual(db,before)

 def test_unmatched_or_protected_body_is_noop(self):
  key='bf4343e97881720324493d1dbc8f3ecff2e8904459a315f531d36464138a0dc3'
  raw={'fact_basis':'material_decision','relation':'first_report'}
  q={'source_url':'https://example.com','date':'2026-12-25','rss_title':'導入事例','body':'過去の支援実績','feed':'prtimes','id':'r1'}
  for protected in (False, True):
   db={'a':{'state':'accepted','body_key':key,'raw_answer':raw,'editorial_correction':'prior' if protected else ''}};before=copy.deepcopy(db)
   with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run:(q,{'r1':raw}) if seq==18 else None),patch.object(p,'body',return_value=q):
    self.assertFalse(any(p.repair_jan2_third_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()))
    self.assertEqual(db,before)

 def test_case_study_and_ipo_goal_prompts(self):
  self.assertIn('導入事例・支援事例インタビューの公開日',p.c.SINGLE_PROMPT)
  self.assertIn('IPOの目標年・次期資金調達',Path(p.__file__).read_text())
  self.assertIn('目標時期を確定した上場日とせず',Path(p.__file__).read_text())

if __name__=='__main__':unittest.main()
