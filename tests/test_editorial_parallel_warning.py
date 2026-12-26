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

 def test_wind_subset_requires_same_issuance_full_coverage_and_no_new_fact(self):
  def wind(kind,change='発表',area='150010',extra='',headline='佐渡では、暴風に警戒してください。'):
   primary=kind=='VPWW53'
   q=make_q(kind=kind,name='暴風警報',status=change,code='05',area=area,title='気象特別警報・警報・注意報' if primary else '気象警報・注意報（Ｒ０６）（暴風）')
   r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body');j.child(h,'Title').text='新潟県'+('気象警報・注意報' if primary else '暴風（雪）警報・注意報')
   ET.SubElement(h,'InfoKind').text='気象警報・注意報';ET.SubElement(h,'TargetDateTime').text=q['date']
   head=ET.SubElement(h,'Headline');ET.SubElement(head,'Text').text=headline
   w=j.child(b,'Warning');i=ET.SubElement(w,'Item');k=ET.SubElement(i,'Kind');ET.SubElement(k,'Name').text='雷注意報' if primary else '';ET.SubElement(k,'Code').text='14' if primary else '';ET.SubElement(k,'Status').text='継続' if primary else j.NO_WARNING
   a=ET.SubElement(i,'Area');ET.SubElement(a,'Name').text='中越';ET.SubElement(a,'Code').text='150020'
   if primary:ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
   if extra:ET.SubElement(b,'Text').text=extra
   q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  a,b=wind('VPWW53'),wind('VPWW58')
  self.assertIsNotNone(j.wind_edition_identity(a));self.assertEqual(j.wind_edition_identity(a),j.wind_edition_identity(b))
  self.assertNotEqual(j.wind_edition_identity(a),j.wind_edition_identity(wind('VPWW58','解除')))
  self.assertNotEqual(j.wind_edition_identity(a),j.wind_edition_identity(wind('VPWW58',area='150030')))
  self.assertIsNone(j.wind_edition_identity(wind('VPWW58',extra='被害が発生した')))
  self.assertNotEqual(j.wind_edition_identity(a),j.wind_edition_identity(wind('VPWW58',headline='佐渡では、警戒してください。')))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)}
   for v in db.values():v['jma_system']={'mode':'warning_ai'}
   self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1)
   self.assertEqual(db['a']['state'],'ready');self.assertEqual(db['b']['state'],'jma_system_tracked');self.assertEqual(db['b']['jma_parallel_warning_detail']['supplementary_product'],'VPWW58')
   self.assertEqual(db['a']['jma_parallel_detail_keys'],[kb]);self.assertEqual(p.body(st,kb),b);self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),0)

 def test_wave_snow_exact_scope_and_no_unrecognized_note(self):
  for code,label,kind,kcode in [('VPWW59','波浪','波浪警報','07'),('VPWW60','大雪','大雪警報','06')]:
   with self.subTest(code=code):
    def build(specific,extra=''):
     q=make_q(kind=code if specific else 'VPWW53',name=kind,status='発表',code=kcode,title='気象警報・注意報（Ｒ０６）（'+label+'）' if specific else '気象特別警報・警報・注意報')
     r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body');j.child(h,'Title').text='新潟県'+(label+'警報・注意報' if specific else '気象警報・注意報');ET.SubElement(h,'InfoKind').text='気象警報・注意報';ET.SubElement(h,'TargetDateTime').text=q['date'];head=ET.SubElement(h,'Headline');ET.SubElement(head,'Text').text=label+'に警戒してください。'
     if not specific:ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
     if extra:ET.SubElement(j.child(j.child(b,'Warning'),'Item'),'Note').text=extra
     q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
    a,b=build(False),build(True);self.assertIsNotNone(j.specific_warning_identity(a,code));self.assertEqual(j.specific_warning_identity(a,code),j.specific_warning_identity(b,code));self.assertIsNone(j.specific_warning_identity(build(True,'新たな地滑りの現地情報'),code));self.assertIsNone(j.specific_warning_identity(b,'VPWW58'))

 def test_large_canonical_review_preserved_and_only_exact_known_notice(self):
  from hashlib import sha256
  from unittest.mock import patch
  notice='［危険警報・氾濫特別警報の発表状況］\nなし\n［お知らせ］\n令和７年１２月８日および令和８年６月２５日の地震で揺れの大きかった一部の市町村では、土砂災害に関する警報等の発表基準を通常より引き下げて運用しています。'
  def make(code,extra='',office='青森地方気象台'):
   q=issue(code);r=j.roots(q)[0];c=j.child(r,'Control');j.child(c,'PublishingOffice').text=office;b=j.child(r,'Body');j.child(b,'Notice').text=notice+extra
   q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  a,b=make('VPWW53'),make('VPWW54');self.assertIsNotNone(j.parallel_warning_signature(a));self.assertEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(b));self.assertIsNone(j.parallel_warning_signature(make('VPWW54','\n新しい基準に変更')));self.assertIsNotNone(j.parallel_warning_signature(make('VPWW54',office='盛岡地方気象台')));self.assertIsNone(j.parallel_warning_signature(make('VPWW54',office='別地方気象台')));self.assertIsNone(j.parallel_warning_signature(make('VPWW54','\n新しい基準に変更',office='盛岡地方気象台')))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)}
   for v in db.values():v.update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'})
   initial=copy.deepcopy(db);self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1);self.assertEqual(db['a']['state'],'review');self.assertEqual(db['a']['reason'],initial['a']['reason']);self.assertEqual(db['b']['state'],'jma_system_tracked');self.assertEqual(p.body(st,ka),a);self.assertEqual(p.body(st,kb),b)
   initial['a']['raw_answer']={'previous':'retain'};self.assertEqual(p.archive_parallel_warning_details(st,initial,NOW),0)
 def test_wind_last_kind_links_mixed_historical_issue_only_with_exact_sources(self):
  def form(product,status,name,kindcode,stamp,previous=None,mixed=False):
   primary=product=='VPWW53';title='気象特別警報・警報・注意報' if primary else '気象警報・注意報（Ｒ０６）（暴風）'
   q=make_q(kind=product,name=name,status=status,code=kindcode,title=title)
   r=j.roots(q)[0];h=j.child(r,'Head');b=j.child(r,'Body')
   j.child(h,'Title').text='新潟県'+('気象警報・注意報' if primary else '暴風（雪）警報・注意報')
   j.child(h,'ReportDateTime').text=stamp;ET.SubElement(h,'TargetDateTime').text=stamp
   ET.SubElement(h,'InfoKind').text='気象警報・注意報';head=ET.SubElement(h,'Headline');ET.SubElement(head,'Text').text='佐渡では、暴風雪に警戒してください。' if status=='発表' else '佐渡では、風雪に注意してください。'
   item=j.child(j.child(b,'Warning'),'Item')
   if mixed:
    k=ET.SubElement(item,'Kind')
    for tag,val in [('Name','大雪注意報'),('Code','12'),('Status','発表')]:ET.SubElement(k,tag).text=val
   if previous:
    lk=ET.SubElement(j.child(item,'Kind'),'LastKind');ET.SubElement(lk,'Name').text=previous[0];ET.SubElement(lk,'Code').text=previous[1]
   if primary:ET.SubElement(b,'Notice').text='［危険警報・氾濫特別警報の発表状況］\nなし'
   q['date']=stamp;q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  earlier='2026-12-25T12:00:00+09:00';later='2026-12-25T14:00:00+09:00'
  a=form('VPWW53','発表','暴風雪警報','02',earlier,mixed=True)
  b=form('VPWW58','発表','暴風雪警報','02',earlier)
  c=form('VPWW58',j.DOWNGRADE,'風雪注意報','13',later,('暴風雪警報','02'))
  bad=form('VPWW58',j.DOWNGRADE,'風雪注意報','13',later,('暴風警報','05'))
  self.assertEqual(j.wind_edition_identity(a),j.wind_edition_identity(b))
  self.assertEqual(j.explicit_prior_wind_warning_keys(c),{j.track_key(j.warning_facts(b)[0][0])})
  self.assertFalse(j.explicit_prior_wind_warning_keys(bad));self.assertFalse(j.explicit_prior_wind_warning_keys(form('VPWW58',j.DOWNGRADE,'風雪注意報','13',later)))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb,kc=[p.archive(st,x) for x in (a,b,c)]
   db={'a':row(a,ka),'b':row(b,kb),'c':row(c,kc)}
   for v in db.values():v['jma_system']={'mode':'warning_ai'}
   self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1)
   self.assertEqual(p.archive_unlinked_warning_transitions(st,db,[],NOW)['archived'],1)
   initial=copy.deepcopy(db)
   p.atomic_save(st/'queue.json',db);self.assertTrue(p.known_later_warning_transition(a,st))
   no_parallel=copy.deepcopy(db);no_parallel['a'].pop('jma_parallel_detail_keys')
   self.assertEqual(p.archive_resolved_historical_warnings(st,no_parallel,[],NOW)['resolved'],0)
   public={'event_id':'related','category':'災害','event_name':'暴風雪警報','articles':[p.event_article(a)]}
   self.assertEqual(p.archive_resolved_historical_warnings(st,copy.deepcopy(db),[public],NOW)['resolved'],0)
   bad_time=copy.deepcopy(db);bad_time['c']['jma_warning_transition']['report_at']='2026-12-25T14:01:00+09:00'
   self.assertEqual(p.archive_resolved_historical_warnings(st,bad_time,[],NOW)['resolved'],0)
   self.assertEqual(p.archive_resolved_historical_warnings(st,db,[],NOW)['resolved'],1)
   self.assertEqual(db['a']['state'],'jma_system_tracked');self.assertEqual(db['a']['jma_historical_warning']['verified_wind_parallel_body_key'],kb)
   self.assertEqual(p.body(st,ka),a);self.assertEqual(p.body(st,kc),c)
   self.assertEqual(p.archive_resolved_historical_warnings(st,db,[],NOW)['resolved'],0)

 def test_nagano_exact_historical_notice_parallel_only(self):
  notice='［危険警報・氾濫特別警報の発表状況］\nなし\n［お知らせ］\n令和８年４月１８日に発生した長野県北部の地震で、揺れの大きかった大町市については、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。'
  def make(code,office='長野地方気象台',extra='',area='150010'):
   q=issue(code,area=area);r=j.roots(q)[0];c=j.child(r,'Control');j.child(c,'PublishingOffice').text=office;b=j.child(r,'Body');j.child(b,'Notice').text=notice+extra;q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  a,b=make('VPWW53'),make('VPWW54')
  self.assertIsNotNone(j.parallel_warning_signature(a))
  self.assertEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(b))
  self.assertIsNone(j.parallel_warning_signature(make('VPWW54',office='別地方気象台')))
  self.assertIsNone(j.parallel_warning_signature(make('VPWW54',extra='\n現在、新しい基準変更を発表。')))
  self.assertNotEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(make('VPWW54',area='150020')))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)}
   for v in db.values():v.update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'})
   self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1)
   self.assertEqual(db['a']['state'],'review')
   self.assertEqual(db['b']['state'],'jma_system_tracked')
   self.assertEqual(p.body(st,ka),a)
   self.assertEqual(p.body(st,kb),b)
   self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),0)

class LateParallelWarning(unittest.TestCase):
 def test_completed_downward_canonical_late_h27_keeps_verified_decision(self):
  def downgraded(code,area='150010',extra=''):
   q=issue(code,area,extra);r=j.roots(q)[0];k=j.child(j.child(j.child(r,'Body'),'Warning')[0],'Kind');j.child(k,'Name').text='波浪注意報';j.child(k,'Code').text='16';j.child(k,'Status').text='警報から注意報';q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  a,b=downgraded('VPWW53'),downgraded('VPWW54');self.assertEqual(j.parallel_warning_signature(a),j.parallel_warning_signature(b));self.assertIsNotNone(j.parallel_warning_signature(a))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)}
   for v in db.values():v['jma_system']={'mode':'warning_ai'}
   db['a'].update(state='jma_system_tracked',reason='jma_warning_downward_transition_private',jma_warning_transition={'body_key':ka,'report_at':a['date'],'track_keys':j.warning_downward_transition(a)['track_keys'],'decision':'official_downward_transition_private','public_case_matches':[]})
   db['b'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication');before=copy.deepcopy(db)
   for field,value in [('public_case_matches',['related']),('track_keys',['bad']),('report_at','2026-12-24T12:00:00+09:00'),('body_key','bad')]:
    changed=copy.deepcopy(before);changed['a']['jma_warning_transition'][field]=value;self.assertEqual(p.archive_parallel_warning_details(st,changed,NOW),0,field)
   edited=copy.deepcopy(before);edited['a']['raw_answer']={'retain':True};self.assertEqual(p.archive_parallel_warning_details(st,edited,NOW),0)
   edited=copy.deepcopy(before);edited['b']['event_id']='related';self.assertEqual(p.archive_parallel_warning_details(st,edited,NOW),0)
   for other in (downgraded('VPWW54','150020'),downgraded('VPWW54',extra='被害が発生した')):
    key=p.archive(st,other);edited=copy.deepcopy(before);edited['b']=row(other,key);edited['b'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'});self.assertEqual(p.archive_parallel_warning_details(st,edited,NOW),0)
   self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1);self.assertEqual(db['a']['jma_warning_transition'],before['a']['jma_warning_transition']);self.assertEqual(db['b']['jma_parallel_warning_detail']['canonical_body_key'],ka);self.assertEqual(p.body(st,kb),b);self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),0)

class ExactRegionalNoticePairs(unittest.TestCase):
 def test_five_verified_unchanged_threshold_notices_only(self):
  common='［危険警報・氾濫特別警報の発表状況］\nなし\n［お知らせ］\n'
  examples={
   '松江地方気象台':'令和８年１月６日の島根県東部の地震で、揺れの大きかった松江市や安来市では、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。',
   '帯広測候所':'令和８年４月２７日の地震で、揺れの大きかった浦幌町では、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。',
   '鳥取地方気象台':'令和８年１月６日の島根県東部の地震で揺れの大きかった境港市、日野町及び江府町では、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。',
   '金沢地方気象台':'令和８年８月２７日からの大雨による河川の堤防損傷等の状況を考慮し、羽咋市では大雨に関する警報等の発表基準（流域雨量指数基準）を通常より引き下げた暫定基準で運用しています。\n令和６年能登半島地震に伴い、揺れの大きかった珠洲市では、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。',
   '名瀬測候所':'令和７年７月３日の地震で揺れの大きかった十島村と、令和８年５月２０日の地震で揺れの大きかった与論町では、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。',
  }
  def make(code,office,note,area='150010',extra=''):
   q=issue(code,area=area,extra=extra);r=j.roots(q)[0];j.child(j.child(r,'Control'),'PublishingOffice').text=office;j.child(j.child(r,'Body'),'Notice').text=common+note;q['body']=compact_xml(ET.tostring(r,encoding='unicode'));return q
  for office,note in examples.items():
   with self.subTest(office=office):
    a,b=make('VPWW53',office,note),make('VPWW54',office,note);sig=j.parallel_warning_signature(a);self.assertIsNotNone(sig);self.assertEqual(sig,j.parallel_warning_signature(b));self.assertIsNone(j.parallel_warning_signature(make('VPWW54',office,note+'\n新しい災害が発生しました。')));self.assertIsNone(j.parallel_warning_signature(make('VPWW54','他の気象台',note)));self.assertIsNone(j.parallel_warning_signature(make('VPWW54',office,note,extra='冠水した')));self.assertNotEqual(sig,j.parallel_warning_signature(make('VPWW54',office,note,area='150020')))
    with tempfile.TemporaryDirectory() as d:
     st=Path(d);ka,kb=p.archive(st,a),p.archive(st,b);db={'a':row(a,ka),'b':row(b,kb)}
     for v in db.values():v.update(state='review',reason='jma_large_verified_body_needs_structured_adjudication',jma_system={'mode':'warning_ai'})
     self.assertEqual(p.archive_parallel_warning_details(st,db,NOW),1);self.assertEqual(db['a']['state'],'review');self.assertEqual(db['b']['state'],'jma_system_tracked');self.assertEqual(p.body(st,ka),a);self.assertEqual(p.body(st,kb),b)
