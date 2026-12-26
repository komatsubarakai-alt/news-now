import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_system as j
import production as p
from jma_edition import compact_xml
from test_editorial_jma_system import make_q,row
NOW=datetime(2026,12,26,tzinfo=timezone.utc)

def issue(code='VPWW53',area='150010',extra=''):
 q=make_q(kind=code,name='波浪警報',status='発表',code='05',area=area)
 r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body')
 ET.SubElement(h,'InfoKind').text='気象警報・注意報'
 he=ET.SubElement(h,'Headline');ET.SubElement(he,'Text').text='沿岸では、高波に警戒してください。'
 ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
 if code=='VPWW54':
  m=ET.SubElement(b,'MeteorologicalInfos',{'type':'量的予想時系列（市町村等）'})
  ET.SubElement(m,'Sentence').text='以後も警報級'
  if extra:ET.SubElement(m,'Text').text=extra
 q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q

class ParallelWarning(unittest.TestCase):
 def test_parallel_detail_requires_full_status_equivalence(self):
  a,b=issue(),issue('VPWW54')
  self.assertEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(b))
  self.assertNotEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(issue('VPWW54','150020')))
  self.assertIsNone(j.parallel_warning_signature(issue('VPWW54',extra='住宅の浸水を確認した。')))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b)
   db={'a':row(a,ka),'b':row(b,kb)}
   for x in db.values():x['jma_system']={'mode':'warning_ai'}
   db['b'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication')
   backup=copy.deepcopy(db);self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1)
   self.assertEqual(db['a']['state'],'ready');self.assertEqual(db['b']['state'],'jma_system_tracked')
   self.assertEqual(db['a']['jma_parallel_detail_keys'],[kb])
   self.assertEqual(db['b']['jma_parallel_warning_detail']['canonical_body_key'],ka)
   self.assertEqual(p.body(st,ka),a);self.assertEqual(p.body(st,kb),b);self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),0)
   backup['b']['raw_answer']={'original':'keep'}
   self.assertEqual(p.archive_parallel_warning_details(st,backup,NOW),0)
