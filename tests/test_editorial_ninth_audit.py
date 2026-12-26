import copy,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import jma_system as j
import pending_peer as pp
from jma_edition import compact_xml
from test_editorial_jma_system import make_q,row
NOW=datetime(2026,12,26,tzinfo=timezone.utc)

class NinthAudit(unittest.TestCase):
 def test_historical_warning_requires_all_explicit_later_facts_and_public_guard(self):
  def bulletin(status='発表',area='150010',late=False,other=False):
   name='波浪警報' if not late else '波浪注意報';code='07' if not late else '16';q=make_q(name=name,status=status,code=code,area=area,idx=1 if late else 0)
   r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body');j.child(h,'Title').text='新潟県気象警報・注意報';ET.SubElement(h,'InfoKind').text='気象警報・注意報';head=ET.SubElement(h,'Headline');ET.SubElement(head,'Text').text='高波に注意してください。' if late else '高波に警戒してください。';ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
   if late:q['date']='2026-12-25T15:00:00+09:00';j.child(h,'ReportDateTime').text=q['date']
   if other:
    w=j.child(b,'Warning');i=copy.deepcopy(j.child(w,'Item'));j.child(j.child(i,'Area'),'Code').text='150030';j.child(j.child(i,'Area'),'Name').text='中越';w.append(i)
   q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  for other,expected in [(False,1),(True,0)]:
   with tempfile.TemporaryDirectory() as d:
    st=Path(d);a,b=bulletin(other=other),bulletin('警報から注意報',late=True);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)};db['a']['jma_system']={'mode':'warning_ai'};proof=j.warning_downward_transition(b);self.assertIsNotNone(proof);db['b'].update(state='jma_system_tracked',jma_warning_transition={'decision':'official_downward_transition_private','report_at':b['date'],'track_keys':proof['track_keys']});original=copy.deepcopy(db)
    self.assertEqual(p.archive_resolved_historical_warnings(st,db,[],NOW)['resolved'],expected)
    self.assertEqual(db['a']['state'],'jma_system_tracked' if expected else 'ready');self.assertEqual(p.body(st,ka),a)
    if expected:self.assertEqual(db['a']['jma_historical_warning']['later_body_key'],kb)
    self.assertEqual(p.archive_resolved_historical_warnings(st,db,[],NOW)['resolved'],0)
    event={'event_id':'public','category':'災害','event_name':'高波災害','articles':[{'published':a['date'],'url':'https://example.test/weather','title':'高波災害'}]}
    self.assertEqual(p.archive_resolved_historical_warnings(st,original,[event],NOW)['resolved'],0)
 def test_pair_filter_distinct_short_law_and_actual_tax_subject(self):
  def q(case,subject,extra=''):
   return {'feed':'egov_result','body_kind':'publisher_article_body','source_url':f'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id={case}&Mode=1','rss_title':subject,'body':f'案件番号 {case} 定めようとする命令などの題名 {subject} 根拠法令条項 法律 行政手続法に基づく手続か '+extra}
  a=q('410080080','「国税通則法第７章の２（国税の調査）等関係通達の制定について」の一部改正について（法令解釈通達）（令和８年12月22日付課総４－11ほか６課共同）')
  b=q('410080081','令和８年12月23日付課法２－37「消費税法等の施行に伴う法人税の取扱いについて」等の一部改正について（法令解釈通達）')
  self.assertIs(pp._egov_pair_hint(a,b),False)
  medical=q('495260336','医療法施行規則の一部を改正する省令');nutrition=q('495260248','栄養士法施行規則の一部を改正する省令（令和８年厚生労働省令第173号）')
  self.assertIs(pp._egov_pair_hint(medical,nutrition),False)
  self.assertIsNone(pp._egov_pair_hint(nutrition,q('495260212','栄養士法施行規則の一部を改正する省令')))
  self.assertIsNone(pp._egov_pair_hint(medical,q('495260248','栄養士法施行規則の一部を改正する省令','関連案件番号 495260336')))
 def test_absent_audit_originals_never_repaired(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);self.assertEqual(sum(p.correct_verified_tracking_event(st,{},[],[],{},x,NOW,run=p._NINTH_RUN) for x in p._NINTH_TRACKING_AUDIT),0)
   self.assertEqual(p.operator_attach_actual_aftershock_end(st,{},[],[],{},NOW),0)
 def test_mixed_ordinary_rain_requires_all_new_and_continuing_keys_ended(self):
  def form(prod,late=False,partial=False,extra=''):
   specific=prod=='VPWW55';title='気象警報・注意報（Ｒ０６）（大雨）' if specific else '気象特別警報・警報・注意報'
   q=make_q(kind=prod,name=('レベル２大雨注意報' if late else 'レベル３大雨警報') if specific else ('大雨注意報' if late else '大雨警報'),status=j.DOWNGRADE if late else '発表',code='10' if late else '03',title=title)
   r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body');j.child(h,'Title').text='新潟県'+('大雨警報・注意報' if specific else '気象警報・注意報')
   if late:q['date']='2026-12-25T14:00:00+09:00';j.child(h,'ReportDateTime').text=q['date']
   ET.SubElement(h,'InfoKind').text='気象警報・注意報';ET.SubElement(h,'TargetDateTime').text=q['date'];head=ET.SubElement(h,'Headline');ET.SubElement(head,'Text').text='大雨に注意してください。' if late else '大雨に警戒してください。'
   w=j.child(b,'Warning');first=j.child(w,'Item')
   if not partial:
    other=copy.deepcopy(first);area=j.child(other,'Area');j.child(area,'Code').text='150020';j.child(area,'Name').text='中越'
    if not late:j.child(j.child(other,'Kind'),'Status').text='継続'
    w.append(other)
   if not late:
    advisory=copy.deepcopy(first);area=j.child(advisory,'Area');j.child(area,'Code').text='150030';j.child(area,'Name').text='下越'
    k=j.child(advisory,'Kind');j.child(k,'Name').text='レベル２大雨注意報' if specific else '大雨注意報';j.child(k,'Code').text='10';w.append(advisory)
   if not specific:ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
   if extra:ET.SubElement(b,'Text').text=extra
   q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  for prod in ('VPWW53','VPWW55'):
   a=form(prod);self.assertTrue(j.parallel_warning_signature(a) if prod=='VPWW53' else j.rain_specific_warning_signature(a))
   if prod=='VPWW55':self.assertIsNone(j.rain_specific_warning_signature(form(prod,extra='住宅が浸水した。')))
   for partial,expected in ((False,1),(True,0)):
    with tempfile.TemporaryDirectory() as d:
     st=Path(d);b=form('VPWW53',late=True,partial=partial);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)};db['a']['jma_system']={'mode':'warning_ai'};proof=j.warning_downward_transition(b);db['b'].update(state='jma_system_tracked',jma_warning_transition={'decision':'official_downward_transition_private','report_at':b['date'],'track_keys':proof['track_keys']})
     self.assertEqual(p.archive_resolved_historical_warnings(st,db,[],NOW)['resolved'],expected)
     self.assertEqual(db['a']['state'],'jma_system_tracked' if expected else 'ready')
     if expected:self.assertEqual(len(db['a']['jma_historical_warning']['track_keys']),2);self.assertTrue(db['a']['jma_historical_warning']['all_active_ordinary_rain_warning_keys_verified'])
