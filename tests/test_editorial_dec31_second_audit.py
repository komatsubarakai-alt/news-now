import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit98(unittest.TestCase):
 def setUp(self):
  self.snow=dict(feed='jma_extra',body_kind='official_xml',source_url='https://www.data.jma.go.jp/x_VPFJ51_015000.xml',body='胆振・日高地方 雪の実況 ２４時間降雪量 警報級の大雪となる可能性は低くなりました 胆振・日高地方気象解説情報 終了します')
  self.wave=dict(feed='jma_extra',body_kind='official_xml',source_url='https://www.data.jma.go.jp/x_VPFJ50_474000.xml',body='八重山地方では大しけ。高波に警戒')
 def test_verified_distinct_weather_never_calls_ai(self):
  def no_ai(*args):self.fail('unrelated locality and hazard reached AI')
  self.assertEqual(p.compare_full(self.snow,self.wave,no_ai)['relation'],'different')
  self.assertEqual(p.compare_full(self.wave,self.snow,no_ai)['same_event'],'no')
  self.assertFalse(p._jma_disjoint_pair(self.snow,self.wave|{'source_url':'https://www.data.jma.go.jp/x_VPFJ50_015000.xml'}))
  self.assertFalse(p._jma_disjoint_pair(self.snow,self.wave|{'body':'八重山地方の大雪情報'}))
  self.assertFalse(p._jma_disjoint_pair(self.snow,self.wave|{'feed':'prtimes'}))
  self.assertFalse(p._jma_disjoint_pair(self.wave,self.wave))
 def test_missing_audit_no_change(self):
  with tempfile.TemporaryDirectory() as d:
   db={'key':{'state':'review'}}
   self.assertEqual(p.repair_dec31_second_audit(Path(d),db,datetime.now(timezone.utc)),{'pair_answers':0,'requeued_rows':0})
   self.assertEqual(db,{'key':{'state':'review'}})
