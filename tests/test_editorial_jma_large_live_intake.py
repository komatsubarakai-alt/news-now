import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import personal_pipeline as pp
import production as p
from private_snapshot import read_snapshot

class LargeLiveJMA(unittest.TestCase):
 def source(self,mismatch=False):
  title='気象特別警報・警報・注意報'
  row={'feed':'jma_extra','publisher':'気象庁','title':title,'url':'https://www.data.jma.go.jp/developer/xml/data/20261226033500_0_VPWW53_016000.xml','date':'2026-12-26T03:35:00Z','summary':'【架空地域】暴風雪に警戒してください。'}
  root=ET.Element('Report');c=ET.SubElement(root,'Control');h=ET.SubElement(root,'Head');b=ET.SubElement(root,'Body')
  for k,v in [('Title',title if not mismatch else '別の情報'),('DateTime','2026-12-26T03:35:00Z'),('PublishingOffice','架空地方気象台'),('Status','通常')]:ET.SubElement(c,k).text=v
  ET.SubElement(h,'ReportDateTime').text='2026-12-26T12:35:00+09:00';ET.SubElement(h,'InfoType').text='発表'
  headline=ET.SubElement(h,'Headline');ET.SubElement(headline,'Text').text='架空地域では暴風雪に警戒してください。'
  w=ET.SubElement(b,'Warning',{'type':'気象警報・注意報（市町村等）'});i=ET.SubElement(w,'Item');kind=ET.SubElement(i,'Kind');area=ET.SubElement(i,'Area')
  for k,v in [('Name','暴風雪警報'),('Code','02'),('Status','発表')]:ET.SubElement(kind,k).text=v
  ET.SubElement(area,'Name').text='架空市';ET.SubElement(area,'Code').text='0110000'
  ET.SubElement(b,'Notice').text='検証用の長い公式原本の付加情報。'*3000
  full=ET.tostring(root,encoding='unicode');verified=dict(row,source_refs=[row['url']])
  return row,verified,full
 def test_full_archive_without_model_input_and_snapshot_integrity(self):
  row,verified,full=self.source()
  with tempfile.TemporaryDirectory() as d,patch.object(pp,'verified_detail',return_value=(verified,full)):
   old=pp.prepare_personal([row],lambda _:None);self.assertEqual(old['held'][0]['reason'],'full_detail_over_existing_limit')
   result=pp.prepare_personal([row],lambda _:None,archive_dir=d,preserve_large_jma=True)
   self.assertEqual(result['payload'],[]);self.assertEqual(result['summary']['verified_details'],1)
   record=result['structured_jma'][p.edition_id(row)];self.assertTrue(record['identity_verified'])
   self.assertGreater(len(record['input']['body']),32000);self.assertIn('検証用の長い公式原本',record['input']['body'])
   self.assertEqual(read_snapshot(next(Path(d).glob('*.json'))),result)
 def test_source_identity_mismatch_retained_but_not_ready(self):
  row,verified,full=self.source(mismatch=True)
  with patch.object(pp,'verified_detail',return_value=(verified,full)):
   result=pp.prepare_personal([row],lambda _:None,preserve_large_jma=True)
   self.assertFalse(result['structured_jma'][p.edition_id(row)]['identity_verified']);self.assertEqual(result['payload'],[])
 def test_production_preserves_full_body_and_never_calls_paid_ai(self):
  row,verified,full=self.source()
  class Reader:
   left=240;jma_left=120;other_left=120;failure_reason={}
   def __call__(self,url):raise AssertionError('unexpected network')
  with tempfile.TemporaryDirectory() as d:
   cwd=os.getcwd()
   try:
    os.chdir(d);state=Path('state')
    with patch.object(p,'read_registered_feeds',return_value=({},[])),patch.object(p,'collect_snapshot',return_value=([row],[])),patch.object(pp,'verified_detail',return_value=(verified,full)):
     r=p.run(state,reader=Reader(),collect=True,allow_ai=False,ask_fn=lambda _:self.fail('unexpected AI'))
    q=json.loads((state/'queue.json').read_text())[p.edition_id(row)]
    self.assertEqual(q['state'],'review');self.assertEqual(q['reason'],'jma_large_verified_body_needs_structured_adjudication')
    self.assertGreater(len(p.body(state,q['body_key'])['body']),32000)
    self.assertEqual(r['structured_jma_retained_this_run'],1);self.assertEqual(r['verified_this_run'],1);self.assertEqual(r['ai_classified'],0)
   finally:os.chdir(cwd)

 def test_two_verified_formats_over_combined_limit_are_separately_retained(self):
  from jma_edition import XML,HEAD,compact_xml
  rows=[];fixtures={}
  for product,title in [('VPWW53','気象特別警報・警報・注意報'),('VPWW54','気象警報・注意報（Ｈ２７）')]:
   root=ET.Element(XML+'Report');c=ET.SubElement(root,XML+'Control');h=ET.SubElement(root,HEAD+'Head');b=ET.SubElement(root,'Body')
   for k,v in [('Title',title),('DateTime','2026-12-26T03:35:00Z'),('EditorialOffice','架空地方気象台'),('PublishingOffice','架空地方気象台'),('Status','通常')]:ET.SubElement(c,XML+k).text=v
   for k,v in [('Title','架空地域気象警報・注意報'),('ReportDateTime','2026-12-26T12:35:00+09:00'),('TargetDateTime','2026-12-26T12:35:00+09:00'),('InfoType','発表'),('InfoKind','気象警報・注意報')]:ET.SubElement(h,HEAD+k).text=v
   ET.SubElement(ET.SubElement(h,HEAD+'Headline'),HEAD+'Text').text='架空地域では暴風雪に警戒してください。'
   w=ET.SubElement(b,'Warning',{'type':'気象警報・注意報（市町村等）'});item=ET.SubElement(w,'Item');kind=ET.SubElement(item,'Kind');area=ET.SubElement(item,'Area')
   for k,v in [('Name','暴風雪警報'),('Code','02'),('Status','発表')]:ET.SubElement(kind,k).text=v
   ET.SubElement(area,'Name').text='架空市';ET.SubElement(area,'Code').text='0110000'
   ET.SubElement(b,'Notice').text=('検証付加情報'+product)*1900
   full=ET.tostring(root,encoding='unicode');self.assertLess(len(compact_xml(full)),32000)
   row={'feed':'jma_extra','publisher':'気象庁','title':title,'url':f'https://www.data.jma.go.jp/developer/xml/data/20261226033500_0_{product}_016000.xml','date':'2026-12-26T03:35:00Z','summary':'架空地域では暴風雪に警戒してください。'}
   rows.append(row);fixtures[row['url']]=(dict(row,source_refs=[row['url']]),full)
  with patch.object(pp,'verified_detail',side_effect=lambda row,fetch:fixtures[row['url']]):
   old=pp.prepare_personal(rows,lambda _:None);self.assertEqual(old['held'][0]['reason'],'paired_full_details_over_limit')
   new=pp.prepare_personal(rows,lambda _:None,preserve_large_jma=True)
   self.assertEqual(len(new['structured_jma']),2);self.assertEqual(new['payload'],[])
   self.assertTrue(all(x['identity_verified'] for x in new['structured_jma'].values()))
   self.assertEqual(new['summary']['verified_details'],2)
