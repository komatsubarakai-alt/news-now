import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit99(unittest.TestCase):
 def setUp(self):
  self.snow=dict(feed='jma_extra',body_kind='official_xml',source_url='https://www.data.jma.go.jp/x_VPFJ51_014030.xml',body='十勝地方気象解説情報（大雪） 大雪警報を解除しました。雪の実況。これで十勝地方気象解説情報は終了します。')
 def test_tokachi_and_confirmed_distinct_okinawa_wave(self):
  def no_ai(*args):self.fail('verified distinct region and hazard reached AI')
  for product,code,region in [('VPWW59','471000','沖縄本島地方'),('VPFJ51','473000','宮古島地方'),('VPFJ51','471000','沖縄本島地方'),('VPCJ51','471000','沖縄本島地方'),('VPFJ50','473000','宮古島地方')]:
   wave=dict(feed='jma_extra',body_kind='official_xml',source_url=f'https://www.data.jma.go.jp/x_{product}_{code}.xml',body=f'{region}では大しけ。高波に警戒')
   with self.subTest(product=product,code=code):
    self.assertEqual(p.compare_full(self.snow,wave,no_ai)['relation'],'different')
    self.assertEqual(p.compare_full(wave,self.snow,no_ai)['same_event'],'no')
    self.assertFalse(p._jma_disjoint_pair(self.snow|{'source_url':'https://www.data.jma.go.jp/x_VPFJ51_471000.xml'},wave))
    self.assertFalse(p._jma_disjoint_pair(self.snow,wave|{'source_url':'https://www.data.jma.go.jp/x_VPFJ51_014030.xml'}))
    self.assertFalse(p._jma_disjoint_pair(self.snow,wave|{'body':region+'では大雪に警戒'}))
    self.assertFalse(p._jma_disjoint_pair(self.snow,wave|{'feed':'prtimes'}))
    self.assertFalse(p._jma_disjoint_pair(wave,wave))
