import copy,json,tempfile,unittest,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import jma_system as j
from test_editorial_jma_system import make_q,row
from jma_edition import compact_xml

NOW=datetime(2026,12,26,0,tzinfo=timezone.utc)
class DownwardTransition(unittest.TestCase):
 def test_official_downward_only_no_actual_damage_or_new_issue(self):
  a=make_q(name='波浪注意報',status='警報から注意報',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>')
  self.assertIsNotNone(j.warning_downward_transition(a))
  from xml.etree import ElementTree as ET
  root=j.roots(a)[0];body=j.child(root,'Body');n=ET.SubElement(body,'Notice');n.text='［危険警報・氾濫特別警報の発表状況］\nなし';self.assertIsNotNone(j.warning_downward_transition(dict(a,body=compact_xml(ET.tostring(root,encoding='unicode')))))
  n.text+='\n［お知らせ］\n土砂災害警報の発表基準は暫定基準に変更します。';self.assertIsNone(j.warning_downward_transition(dict(a,body=compact_xml(ET.tostring(root,encoding='unicode')))))
  self.assertIsNotNone(j.warning_downward_transition(make_q(name='波浪警報',code='05',status='解除')))
  self.assertIsNone(j.warning_downward_transition(make_q(name='波浪警報',code='05',status='発表')))
  self.assertIsNone(j.warning_downward_transition(make_q(name='波浪注意報',status='警報から注意報',info='訂正')))
  b=make_q(name='波浪注意報',status='警報から注意報',extra='<Text>冠水して車が動けません。</Text>')
  self.assertIsNone(j.warning_downward_transition(b))
  # One actual new alert makes the entire report ineligible for this path.
  mixed=dict(a,body=a['body']+'\n'+make_q(name='大雪警報',code='06',status='発表')['body']);self.assertIsNone(j.warning_downward_transition(mixed))
  unknown=dict(a,body=a['body']+'\n'+make_q(name='波浪注意報',status='継続',area='150020',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>')['body']);self.assertIsNone(j.warning_downward_transition(unknown))
 def test_private_state_only_if_no_related_public_case(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);a=make_q(name='波浪注意報',status='警報から注意報',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>');key=p.archive(st,a)
   db={'a':row(a,key)};db['a'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'},raw_answer={'prior':True},jma_ai_lane=True)
   saved=copy.deepcopy(db)
   unrelated=make_q(name='波浪警報',code='05',status='発表',area='150020',idx=1);u=p.archive(st,unrelated)
   other={'event_id':'different','category':'災害','event_name':'波浪警報','articles':[p.event_article(unrelated)]}
   result=p.archive_unlinked_warning_transitions(st,db,[other],NOW);self.assertEqual(result['archived'],1);self.assertEqual(db['a']['state'],'jma_system_tracked');self.assertEqual(db['a']['raw_answer'],{'prior':True});self.assertEqual(db['a']['first_seen_at'],'original');self.assertEqual(p.body(st,key),a);self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[other],NOW)['archived'],0)
   related=make_q(name='波浪警報',code='05',status='発表',idx=2);p.archive(st,related);e={'event_id':'same','category':'災害','event_name':'波浪警報','articles':[p.event_article(related)]}
   self.assertEqual(p.archive_unlinked_warning_transitions(st,copy.deepcopy(saved),[e],NOW),{'archived':0,'public_case_held':1})
   protected=copy.deepcopy(saved);protected['a']['editorial_correction']='preserve';self.assertEqual(p.archive_unlinked_warning_transitions(st,protected,[],NOW)['archived'],0)
   # Later private downgrade cannot allow a backdated issuance to be publicly
   # portrayed as the current active warning; keep full issue for reconciliation.
   q=copy.deepcopy(saved['a']['row']);old=make_q(name='波浪警報',code='05',status='発表',idx=3);old['body']=old['body'].replace('2026-12-25T12:00:00+09:00','2026-12-25T11:00:00+09:00');old['date']='2026-12-25T11:00:00+09:00';p.atomic_save(st/'queue.json',db);self.assertTrue(p.known_later_warning_transition(old,st));self.assertFalse(p.known_later_warning_transition(unrelated,st))
if __name__=='__main__': unittest.main()
