import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Audit97(unittest.TestCase):
 def test_staffing_is_not_only_recruitment(self):
  q=dict(feed='prtimes',rss_title='協議会は事務局を分野別の担当体制へ',body='事務局を分野別の担当体制に整えます。4つの分野に担当を置き、この体制づくりにあわせて募集します。')
  raw=dict(fact_basis='ordinary_recruitment')
  answer=dict(category='対象外',route='out_of_scope',reason='求人')
  fixed=p._audit_route_guard(q,raw,answer)
  self.assertEqual((fixed['category'],fixed['route']),('企業・組織','unresolved'))
  self.assertEqual(p._audit_route_guard(q|{'rss_title':'募集のお知らせ'},raw,answer),answer)
 def test_mixed_prefecture_warning(self):
  q=dict(feed='jma_extra',body_kind='official_xml',body='XML')
  raw=dict(reason='新潟県の気象警報情報で、暴風警報が解除され、波浪警報が新たに発表された。')
  ans=dict(category='災害',route='unresolved',reason=raw['reason'])
  facts=[dict(area_type='府県予報区等',area='新潟県',kind='波浪警報',status='継続'),dict(area_type='府県予報区等',area='新潟県',kind='暴風警報',status='解除'),dict(area_type='一次細分区域等',area='中越',kind='波浪警報',status='発表')]
  with patch.object(p,'warning_facts',return_value=(facts,None)):
   out=p._audit_route_guard(q,raw,ans)
   self.assertIn('府県単位で継続',out['reason']);self.assertIn('中越',out['reason']);self.assertIn('暴風警報を解除',out['reason'])
  with patch.object(p,'warning_facts',return_value=(facts[:2],None)),patch.object(p,'_jma_prior_explicit_transition',return_value=False):
   self.assertEqual(p._audit_route_guard(q,raw,ans),ans)
 def test_absent_audit_never_updates(self):
  with tempfile.TemporaryDirectory() as d:
   self.assertEqual(p.repair_dec31_first_audit(Path(d),{},[],[],{},datetime.now(timezone.utc)),dict(classification_rows=0,tracking_answers=0,public_repairs=0))

class Title97(unittest.TestCase):
 def test_anchor_is_exact_and_guard_stays_strict(self):
  import title_screen_pilot as s
  x=dict(id='1',title='ご当地特集の商品を発売',feed='atpress')
  req=s.request([x]);anchor=req['text']['format']['schema']['properties']['1']['properties']['anchor']
  self.assertEqual(anchor['enum'],['','発売'])
  self.assertFalse(s.candidate(x,dict(decision='candidate',reason='promotion',anchor='ご当地特集')))
  self.assertTrue(s.candidate(x,dict(decision='candidate',reason='promotion',anchor='発売')))
  self.assertFalse(s.candidate(x|{'title':'自主回収のお知らせ 商品発売'},dict(decision='candidate',reason='promotion',anchor='発売')))
