import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit105(unittest.TestCase):
 def test_no_archive_is_noop(self):
  with tempfile.TemporaryDirectory() as d:
   db={'a':{'state':'review','raw_answer':{'a':1}}};before=copy.deepcopy(db)
   self.assertFalse(any(p.repair_jan2_second_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()))
   self.assertEqual(db,before)
 def test_wrong_body_or_protected_row_noop(self):
  key='88035d49d365f23ddcb48e67278ad39290109df770c4bafc8b278bd1641c606a'
  raw={'fact_basis':'material_decision','relation':'first_report'}
  q={'source_url':'https://example.com','date':'2026-12-25','rss_title':'新契約','body':'基本合意','feed':'prtimes','id':'r1'}
  for protected in (False,True):
   db={'a':{'state':'review','reason':'tracking_uncertain','body_key':key,'raw_answer':raw,'editorial_correction':'prior' if protected else ''}};before=copy.deepcopy(db)
   with tempfile.TemporaryDirectory() as d,patch.object(p,'_exact_audit',side_effect=lambda _,seq,stage,run:(q,{'r1':raw}) if seq==3 else None),patch.object(p,'body',return_value=q):
    self.assertFalse(any(p.repair_jan2_second_audit(Path(d),db,[],[],{},datetime.now(timezone.utc)).values()));self.assertEqual(db,before)
 def test_prompt_addresses_base_agreement_and_product_history(self):
  self.assertIn('既に公表した基本合意を具体化する契約締結',p.c.SINGLE_PROMPT)
  self.assertIn('開発初期からの共同契約',p.c.SINGLE_PROMPT)
  self.assertIn('府県の継続を発表と言い換えない',p.c.SINGLE_PROMPT)
if __name__=='__main__':unittest.main()
