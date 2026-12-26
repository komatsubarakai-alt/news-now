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
 def test_historical_threshold_notice_requires_verified_earlier_identical_source(self):
  from xml.etree import ElementTree as ET
  def with_notice(q,notice):
   r=j.roots(q)[0];ET.SubElement(j.child(r,'Control'),'EditorialOffice').text='長野地方気象台';n=ET.SubElement(j.child(r,'Body'),'Notice');n.text=notice
   return dict(q,body=compact_xml(ET.tostring(r,encoding='unicode')))
  notice='［危険警報・氾濫特別警報の発表状況］\nなし\n［お知らせ］\n令和８年４月１８日に発生した長野県北部の地震で、揺れの大きかった大町市については、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。'
  current=with_notice(make_q(name='波浪注意報',status='警報から注意報',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>'),notice)
  prior=with_notice(make_q(name='波浪警報',code='05',status='発表',idx=1),notice)
  prior['body']=prior['body'].replace('2026-12-25T12:00:00+09:00','2026-12-25T11:00:00+09:00');prior['date']='2026-12-25T11:00:00+09:00'
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ck=p.archive(st,current);pk=p.archive(st,prior);db={'c':row(current,ck)}
   db['c'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'})
   self.assertIsNone(j.warning_downward_transition(current));self.assertIsNotNone(j.historical_threshold_notice(current))
   self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[],NOW)['archived'],0)
   db['p']=row(prior,pk);db['p']['row']['date']=prior['date'];db['p'].update(jma_system={'mode':'warning_ai'})
   # R06 hazard-specific products carry no general notice; the most
   # recent general product, not this intervening product, is the proof.
   detail=make_q(kind='VPWW59',name='波浪注意報',idx=2)
   detail['date']='2026-12-25T11:59:00+09:00';detail['body']=detail['body'].replace('2026-12-25T12:00:00+09:00',detail['date'])
   db['r06']=row(detail,p.archive(st,detail));db['r06']['row']['date']=detail['date']
   with_changed=copy.deepcopy(db);changed=with_notice(make_q(idx=3),notice.replace('大町市','松本市'))
   changed['date']='2026-12-25T11:58:00+09:00';changed['body']=changed['body'].replace('2026-12-25T12:00:00+09:00',changed['date'])
   with_changed['changed']=row(changed,p.archive(st,changed));with_changed['changed']['row']['date']=changed['date']
   self.assertEqual(p.archive_unlinked_warning_transitions(st,with_changed,[],NOW)['archived'],0)
   self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[],NOW)['archived'],1)
   self.assertEqual(db['c']['jma_warning_transition']['previous_identical_threshold_notice']['prior_body_key'],pk)
   self.assertEqual(db['p']['state'],'ready')

 def test_secondary_expansion_needs_earlier_top_warning_and_retains_initial_issue(self):
  from xml.etree import ElementTree as ET
  def form(top_status,lower_status,idx,when):
   q=make_q(name='大雪警報',code='06',status=lower_status,idx=idx)
   r=j.roots(q)[0];b=j.child(r,'Body');w=ET.SubElement(b,'Warning',{'type':'気象警報・注意報（府県予報区等）'})
   item=ET.SubElement(w,'Item');kind=ET.SubElement(item,'Kind')
   for k,v in [('Name','大雪警報'),('Code','06'),('Status',top_status)]:ET.SubElement(kind,k).text=v
   ar=ET.SubElement(item,'Area');ET.SubElement(ar,'Name').text='新潟県';ET.SubElement(ar,'Code').text='150000'
   q['body']=compact_xml(ET.tostring(r,encoding='unicode')).replace('2026-12-25T12:00:00+09:00',when);q['date']=when
   return q
  cur=form('継続','発表',0,'2026-12-25T12:00:00+09:00');prev=form('発表','発表',1,'2026-12-25T10:00:00+09:00')
  release=form('解除','解除',2,'2026-12-25T11:00:00+09:00')
  self.assertIsNotNone(j.warning_secondary_expansion(cur));self.assertIsNone(j.warning_secondary_expansion(prev));self.assertIsNone(j.warning_secondary_expansion(release))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);db={}
   for k,q in [('c',cur),('p',prev),('x',release)]:
    db[k]=row(q,p.archive(st,q));db[k]['row']['date']=q['date'];db[k]['jma_system']={'mode':'warning_ai'}
   no_prior={'c':copy.deepcopy(db['c'])}
   self.assertEqual(p.archive_unlinked_warning_transitions(st,no_prior,[],NOW)['archived'],0)
   with_release=copy.deepcopy(db);p.archive_unlinked_warning_transitions(st,with_release,[],NOW);self.assertEqual(with_release['c']['state'],'ready')
   db.pop('x');r=p.archive_unlinked_warning_transitions(st,db,[],NOW)
   self.assertEqual(r['expansion_archived'],1);self.assertEqual(db['c']['state'],'jma_system_tracked');self.assertEqual(db['p']['state'],'ready')
   self.assertEqual(db['c']['jma_warning_transition']['previous_top_warning']['prior_body_key'],db['p']['body_key'])

 def test_exact_previously_audited_downward_row_can_finish_without_rewriting_answer(self):
  from xml.etree import ElementTree as ET
  from unittest.mock import patch
  q=make_q(name='波浪注意報',status='警報から注意報',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>');r=j.roots(q)[0];w=j.child(j.child(r,'Body'),'Warning');seed=j.child(w,'Item')
  for i in range(12):
   item=copy.deepcopy(seed);a=j.child(item,'Area');j.child(a,'Code').text=str(150100+i);j.child(a,'Name').text='地域'+str(i);w.append(item)
  q['body']=compact_xml(ET.tostring(r,encoding='unicode'));key='ea04b6c9c357cf38838e575324a6eeb73186fe87bce6b81e2464f05443805c91'
  original=row(q,key);original.update(state='review',reason='prior_case_missing',editorial_correction='2026-12-26-fourth-audit',jma_system={'mode':'ai'},answer={'category':'災害','progress':'changed'},previous_normalized_answer={'previous':True},raw_answer={'initial':True})
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=q):
   st=Path(d);db={'a':copy.deepcopy(original)};self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[],NOW)['archived'],1);self.assertEqual(db['a']['answer'],original['answer']);self.assertEqual(db['a']['raw_answer'],original['raw_answer']);self.assertEqual(db['a']['editorial_correction'],original['editorial_correction']);self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[],NOW)['archived'],0)
   modified=copy.deepcopy(original);modified['body_key']='different';modified['jma_system']={'mode':'warning_ai'};self.assertEqual(p.archive_unlinked_warning_transitions(st,{'b':modified},[],NOW)['archived'],0)

if __name__=='__main__': unittest.main()
