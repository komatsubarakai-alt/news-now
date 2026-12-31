import sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from tracking_v1 import merge_schedules

class Audit100(unittest.TestCase):
 def test_absent_immutable_evidence_does_not_mutate(self):
  with tempfile.TemporaryDirectory() as d:
   self.assertEqual(p.repair_jan1_first_audit(Path(d),{},[],[],{},datetime.now(timezone.utc)),{'classification_rows':0,'tracking_answers':0,'public_repairs':0,'withdrawals':0})
 def test_continuation_prefecture_is_not_new_issue(self):
  q=dict(feed='jma_extra',body_kind='official_xml',body='XML')
  raw=dict(reason='網走・北見・紋別地方で暴風雪警報が発表され、紋別地方に発表。')
  ans=dict(category='災害',route='continuation_candidate',reason=raw['reason'])
  facts=[dict(area_type='府県予報区等',area='網走・北見・紋別地方',kind='暴風雪警報',status='継続'),dict(area_type='一次細分区域等',area='紋別地方',kind='暴風雪警報',status='発表')]
  with patch.object(p,'warning_facts',return_value=(facts,None)):
   result=p._audit_route_guard(q,raw,ans)
   self.assertIn('府県単位で継続',result['reason']);self.assertIn('紋別地方',result['reason']);self.assertEqual(result['route'],'continuation_candidate')
 def test_municipal_duty_not_excluded(self):
  q=dict(feed='sapporo_city',body='医療法改正に伴い、届出が義務付けられました。令和9年4月1日以降に開始')
  ans=dict(category='対象外',route='out_of_scope')
  self.assertEqual(p._audit_route_guard(q,{},ans)['category'],'政策・制度')
  self.assertEqual(p._audit_route_guard(q|{'body':'通知の一覧'}, {},ans),ans)
 def test_schedule_uses_actual_title_not_body(self):
  e={};a=[dict(title='銭湯2027年7月開業へ',url='https://example.com/a',published='2026-12-25T09:30:00+09:00')]
  merge_schedules(e,[dict(label='着工',quote='2027年3月着工',source_url=a[0]['url'],status='scheduled'),dict(label='開業',quote='2027年7月開業へ',source_url=a[0]['url'],status='scheduled')],a)
  self.assertEqual(len(e['schedules']),1);self.assertEqual(e['schedules'][0]['due_end'],'2027-07-31')
