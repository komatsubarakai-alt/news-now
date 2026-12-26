import copy,tempfile,sys,unittest
from pathlib import Path
from datetime import datetime,timezone
from xml.etree import ElementTree as ET
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import jma_system as j
from jma_edition import compact_xml

NOW=datetime(2026,12,26,tzinfo=timezone.utc)
STAMP='2026-12-21T00:05:00+09:00'
ISSUE='2026-12-20T15:06:00+09:00'
END='2026-12-20T23:13:00+09:00'
def add(parent,name,value=None,**attrs):
 n=ET.SubElement(parent,name,attrs);n.text=value;return n
def content(speed='24.7'):
 rs=[]
 for v in ('50','51'):
  r=ET.Element('Report');c=add(r,'Control');h=add(r,'Head');b=add(r,'Body')
  add(c,'Title','府県気象情報' if v=='50' else '府県気象解説情報');add(c,'PublishingOffice','沖縄気象台');add(c,'Status','通常')
  add(h,'EventID','FJPOK260024');add(h,'Serial','5');add(h,'ReportDateTime',STAMP);add(h,'InfoType','発表');add(add(h,'Headline'),'Text','波浪警報を波浪注意報に切り替えました。')
  if v=='50':add(add(b,'Comment'),'Text','［風の実況］\n２０日００時から２０日２３時までの最大風速と最大瞬間風速（アメダスによる速報値　単位：メートル）\n久米島空港\n最大風速 19.2メートル 北 （２０日０９時５４分）\n最大瞬間風速 24.7メートル 北北東 （２０日０９時４４分）\n［補足事項］\n今後発表する情報に留意してください。')
  else:
   info=add(b,'MeteorologicalInfos',type='観測実況');ts=add(info,'TimeSeriesInfo');it=add(ts,'Item');k=add(it,'Kind')
   for typ,sp,direct,when in [('最大風速','19.2','北','2026-12-20T09:54:00+09:00'),('最大瞬間風速',speed,'北北東','2026-12-20T09:44:00+09:00')]:
    pr=add(k,'Property');add(pr,'Type','風の実況');pa=add(pr,'WindPart');add(pa,'WindDirection',direct);add(pa,'WindSpeed',sp,unit='m/s',type=typ);add(pa,'Time',when)
   st=add(it,'Station');add(st,'Name','久米島空港');add(st,'Code','91141');add(st,'Location','沖縄県')
  rs.append(r)
 url='https://www.data.jma.go.jp/developer/xml/data/20261220150521_0_VPFJ51_471000.xml'
 return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':'府県気象解説情報','source_url':url,'source_refs':[url,url.replace('VPFJ51','VPFJ50')],'date':STAMP,'body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in rs)}
class ReviewedExplanations(unittest.TestCase):
 def test_all_maximum_and_gust_values_match_both_editions(self):
  q=content();facts=p._paired_wind_measurements(q)
  self.assertEqual(len(facts),2);self.assertEqual({x['speed_mps'] for x in facts},{19.2,24.7})
  self.assertIsNone(p._paired_wind_measurements(content('25.7')))
  self.assertIsNone(p._paired_wind_measurements(dict(q,body=q['body'].split('\n名前表=')[0])))
 def test_exact_original_and_all_lifecycle_proofs_required(self):
  q=content();key=p.payload_id(q)
  issued=[];ended=[]
  for i in range(45):
   shape={'office':'沖縄気象台','area_type':'市町村等','area_code':str(470000+i),'phenomenon':'波浪'}
   issued.append(dict(shape,kind='波浪警報',status='発表',report_at=ISSUE))
   ended.append(dict(shape,kind='波浪注意報',status='警報から注意報',report_at=END))
  keys={p.jma_track_key(x) for x in ended}
  prior='prior';down='down'
  ledger={'a':{'body_key':key,'state':'ready','jma_ai_lane':True},'b':{'body_key':key,'state':'ready','jma_ai_lane':True},'i':{'body_key':prior,'state':'jma_system_tracked','reason':'jma_resolved_historical_warning'},'d':{'body_key':down,'state':'jma_system_tracked','jma_warning_transition':{'decision':'official_downward_transition_private','track_keys':list(keys),'report_at':END,'public_case_matches':[]}}}
  orig={key:q,prior:{'test':'prior'},down:{'test':'down'}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_OKINAWA_WAVE_EXPLANATIONS',{key:('FJPOK260024','5','downgraded',2,(down,))}),patch.object(p,'_OKINAWA_WAVE_ISSUE',prior),patch.object(p,'_OKINAWA_WAVE_COUNTS',{down:45}),patch.object(p,'body',side_effect=lambda state,k:orig.get(k)),patch.object(p,'warning_downward_transition',return_value={'changes':ended,'track_keys':list(keys)}),patch.object(p,'warning_facts',return_value=(issued,'ai')),patch.object(p,'parallel_warning_signature',return_value=True):
   st=Path(d)
   no=copy.deepcopy(ledger);no.pop('d');self.assertEqual(p.archive_reviewed_warning_explanations(st,no,[],NOW),0)
   no=copy.deepcopy(ledger);no['d']['jma_warning_transition']['track_keys']=[];self.assertEqual(p.archive_reviewed_warning_explanations(st,no,[],NOW),0)
   no=copy.deepcopy(ledger);no['a']['editorial_correction']='keep';self.assertEqual(p.archive_reviewed_warning_explanations(st,no,[],NOW),0)
   e={'category':'災害','articles':[{'url':q['source_url'],'published':STAMP}]};self.assertEqual(p.archive_reviewed_warning_explanations(st,copy.deepcopy(ledger),[e],NOW),0)
   self.assertEqual(p.archive_reviewed_warning_explanations(st,ledger,[],NOW),2)
   self.assertEqual(ledger['a']['state'],'jma_system_tracked');self.assertEqual(len(ledger['a']['jma_warning_explanation']['observed_wind']),2);self.assertEqual(p.archive_reviewed_warning_explanations(st,ledger,[],NOW),0)

def rain_pair(region=False,changed=False):
 rs=[]
 for v in ('50','51'):
  r=ET.Element('Report');c=add(r,'Control');h=add(r,'Head');b=add(r,'Body');prefix='地方' if region else '府県'
  add(c,'Title',prefix+('気象情報' if v=='50' else '気象解説情報'));add(c,'PublishingOffice','沖縄気象台');add(c,'Status','通常')
  add(h,'EventID','regional' if region else 'local');add(h,'Serial','1');add(h,'ReportDateTime',STAMP);add(h,'InfoType','発表');add(add(h,'Headline'),'Text','危険のおそれはなくなりました。')
  vals=[('地点'+('甲乙丙丁戊己'[i]),str(91000+i),float(50+i)) for i in range(6)]
  heading='降り始め（２０日００時）から２０日１０時まで'
  if v=='50':add(add(b,'Comment'),'Text','［雨の実況］\n'+heading+'の降水量（アメダスによる速報値）\n'+'\n'.join(name+' '+str(value)+'ミリ' for name,code,value in vals))
  else:
   ob=add(b,'MeteorologicalInfos',type='観測実況');ts=add(ob,'TimeSeriesInfo');defs=add(ts,'TimeDefines');td=add(defs,'TimeDefine',timeId='1');add(td,'DateTime','2026-12-20T00:00:00+09:00');add(td,'Duration','PT10H');add(td,'Name',heading)
   for name,code,value in vals:
    if changed and name=='地点甲':value+=1
    it=add(ts,'Item');kind=add(it,'Kind');pr=add(kind,'Property');add(pr,'Type','雨の実況');part=add(pr,'PrecipitationPart');add(part,'Sentence',str(value)+'ミリ');add(part,'Precipitation',str(value),refID='1',unit='mm',type='降水量');add(part,'Time','2026-12-20T10:00:00+09:00');st=add(it,'Station');add(st,'Name',name);add(st,'Code',code);add(st,'Location','沖縄県')
  rs.append(r)
 url='https://www.data.jma.go.jp/developer/xml/data/20261220150521_0_'+('VPCJ51' if region else 'VPFJ51')+'_471000.xml'
 return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':prefix+'気象解説情報','source_url':url,'source_refs':[url,url.replace('51_','50_')],'date':STAMP,'body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in rs)}

class RainObservations(unittest.TestCase):
 def test_paired_rain_period_values_and_cross_documents(self):
  left,right=rain_pair(),rain_pair(True);facts=p._paired_rain_measurements(left)
  self.assertEqual(len(facts),6);self.assertEqual(facts,p._paired_rain_measurements(right))
  self.assertIsNone(p._paired_rain_measurements(rain_pair(changed=True)))
  ka,kb=p.payload_id(left),p.payload_id(right)
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_OKINAWA_RAIN_PAIRS',{ka:('local','1'),kb:('regional','1')}):
   state=Path(d);p.archive(state,left);p.archive(state,right)
   db={x+str(i):{'body_key':key,'state':'ready','jma_ai_lane':True} for x,key in [('a',ka),('b',kb)] for i in range(2)}
   partial=copy.deepcopy(db);partial.pop('a0');self.assertEqual(p.archive_reviewed_rain_observations(state,partial,[],NOW),0)
   bad=copy.deepcopy(db);bad['b0']['editorial_correction']='keep';self.assertEqual(p.archive_reviewed_rain_observations(state,bad,[],NOW),0)
   public={'category':'災害','articles':[{'url':right['source_url'],'published':STAMP}]};self.assertEqual(p.archive_reviewed_rain_observations(state,copy.deepcopy(db),[public],NOW),0)
   self.assertEqual(p.archive_reviewed_rain_observations(state,db,[],NOW),4)
   self.assertEqual(db['a0']['jma_rain_context']['observed_rain'],facts);self.assertEqual(p.archive_reviewed_rain_observations(state,db,[],NOW),0)

class RainWarningExplanations(unittest.TestCase):
 def test_earlier_issue_and_later_downward_cover_all_areas_with_observations(self):
  from unittest.mock import patch
  def revised(q,serial,stamp,ground=False,remove_obs=False):
   roots=j.roots(q);result=[]
   for r in roots:
    h=j.child(r,'Head');b=j.child(r,'Body');j.child(h,'EventID').text='FJPOK260023';j.child(h,'Serial').text=serial;j.child(h,'ReportDateTime').text=stamp
    com=j.child(b,'Comment')
    if remove_obs:
     if com is not None:j.child(com,'Text').text='［防災事項］\n大雨に警戒してください。'
     else:
      for x in list(b):b.remove(x)
    if ground:
     word='これまでに降った雨で地盤の緩んでいる所があります'
     if com is not None:j.child(com,'Text').text+='\n［補足事項］\n'+word
     else:add(b,'Text',word)
    result.append(compact_xml(ET.tostring(r,encoding='unicode')))
   q=dict(q,body='\n'.join(result),date=stamp)
   if remove_obs:q['source_url']=q['source_url'].replace('150521','140520')
   return q
  issue=revised(rain_pair(),'6','2026-12-20T10:05:00+09:00',remove_obs=True)
  closure=revised(rain_pair(),'7','2026-12-20T12:05:00+09:00',ground=True)
  ka,kb=p.payload_id(issue),p.payload_id(closure);prior='prior';down='down'
  start='2026-12-20T10:00:00+09:00';end='2026-12-20T11:40:00+09:00'
  prev=[];ended=[]
  for i in range(12):
   a={'office':'沖縄気象台','area_type':'一次細分区域等' if i<2 else '市町村等','area_code':str(470000+i),'area':['本島中南部','本島北部'][i] if i<2 else str(i),'phenomenon':'大雨'}
   prev.append(dict(a,kind='大雨警報',status='発表',report_at=start))
   ended.append(dict(a,kind='大雨注意報',status=j.DOWNGRADE,report_at=end))
  keys=[p.jma_track_key(x) for x in ended]
  db={x+str(i):{'body_key':k,'state':'ready'} for x,k in [('a',ka),('b',kb)] for i in range(2)}
  db['i']={'body_key':prior,'state':'jma_system_tracked','jma_historical_warning':{'all_active_ordinary_rain_warning_keys_verified':True,'track_keys':keys}}
  db['d']={'body_key':down,'state':'jma_system_tracked','jma_warning_transition':{'decision':'official_downward_transition_private','track_keys':keys}}
  orig={ka:issue,kb:closure,prior:{'example':'prior'},down:{'example':'down'}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_OKINAWA_RAIN_WARNING_ISSUE',prior),patch.object(p,'_OKINAWA_RAIN_WARNING_END',down),patch.object(p,'_OKINAWA_RAIN_WARNING_EXPLANATIONS',{ka:('6','issued',0),kb:('7','downgraded',6)}),patch.object(p,'body',side_effect=lambda st,k:orig.get(k)),patch.object(p,'warning_facts',return_value=(prev,'ai')),patch.object(p,'warning_downward_transition',return_value={'changes':ended,'track_keys':keys}),patch.object(p,'parallel_warning_signature',return_value=True):
   st=Path(d);no=copy.deepcopy(db);no['d']['jma_warning_transition']['track_keys']=keys[:-1];self.assertEqual(p.archive_reviewed_rain_warning_explanations(st,no,[],NOW),0)
   self.assertEqual(p.archive_reviewed_rain_warning_explanations(st,db,[],NOW),4)
   self.assertEqual(len(db['b0']['jma_rain_warning_context']['observed_rain']),6);self.assertIn('地盤の緩んでいる',db['b0']['jma_rain_warning_context']['ground_context'])
   self.assertEqual(p.archive_reviewed_rain_warning_explanations(st,db,[],NOW),0)

class MiyakoClosedWave(unittest.TestCase):
 def test_finite_mixed_warning_and_explanation_require_complete_proof(self):
  key,downkey,explkey='i','d','e'
  q=content()
  q['body']=q['body'].replace('沖縄気象台','宮古島地方気象台').replace('FJPOK260024','FJPWB260023')
  issue=dict(q,source_url='issue');end=dict(q,source_url='down')
  facts=[];ended=[]
  for i in range(6):
   shape={'office':'宮古島地方気象台','area_type':'市町村等','area_code':str(473000+i),'phenomenon':'波浪'}
   facts.append(dict(shape,kind='波浪警報',status='発表',report_at=ISSUE))
   facts.append(dict(shape,kind='雷注意報',status='解除',report_at=ISSUE))
   facts.append(dict(shape,kind='強風注意報',status='継続',report_at=ISSUE))
   ended.append(dict(shape,kind='波浪注意報',status='警報から注意報',report_at=END))
  tracks={p.jma_track_key(f) for f in ended}
  ledger={k+str(i):{'body_key':k,'state':'ready','jma_ai_lane':True} for k in (key,downkey,explkey) for i in range(2)}
  for k in ('d0','d1'):ledger[k].update(state='jma_system_tracked',jma_warning_transition={'decision':'official_downward_transition_private','track_keys':list(tracks),'report_at':END,'public_case_matches':[]})
  detail=dict(q,source_url='r06',source_refs=['r06']);ledger['r06']={'body_key':'r06','state':'ready','jma_ai_lane':True}
  orig={key:issue,downkey:end,explkey:q,'r06':detail};obs=[{'station':str(i)} for i in range(4)]
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_MIYAKO_WAVE_ISSUE',key),patch.object(p,'_MIYAKO_WAVE_END',downkey),patch.object(p,'_MIYAKO_WAVE_EXPLANATION',explkey),patch.object(p,'_MIYAKO_WAVE_EXTRA',{'r06':('','detailed_issue',1)}),patch.object(p,'body',side_effect=lambda state,k:orig.get(k)),patch.object(p,'payload_id',side_effect=lambda v:next(k for k,x in orig.items() if x is v)),patch.object(p,'warning_facts',side_effect=lambda obj:([f for f in facts if f['kind']=='波浪警報'],'ai') if obj is detail else (facts,'ai')),patch.object(p,'warning_downward_transition',return_value={'changes':ended,'track_keys':list(tracks)}),patch.object(p,'_paired_wind_measurements',return_value=obs):
   st=Path(d)
   bad=copy.deepcopy(ledger);bad['d0']['jma_warning_transition']['track_keys']=[];self.assertEqual(p.archive_miyako_closed_wave(st,bad,[],NOW),0)
   bad=copy.deepcopy(ledger);bad['e0']['editorial_correction']='preserve';self.assertEqual(p.archive_miyako_closed_wave(st,bad,[],NOW),0)
   public={'category':'災害','articles':[{'url':q['source_url'],'published':STAMP}]}
   self.assertEqual(p.archive_miyako_closed_wave(st,copy.deepcopy(ledger),[public],NOW),0)
   self.assertEqual(p.archive_miyako_closed_wave(st,ledger,[],NOW),5)
   self.assertEqual(ledger['r06']['jma_warning_explanation']['warning_change'],'detailed_issue')
   self.assertEqual(ledger['e0']['jma_warning_explanation']['observed_wind'],obs)
   self.assertEqual(p.archive_miyako_closed_wave(st,ledger,[],NOW),0)

class IwateFiniteProof(unittest.TestCase):
 def test_incomplete_or_edited_finite_set_is_not_reclassified(self):
  current=p._IWATE_MIXED_CURRENT;prior=p._IWATE_MIXED_PRIOR;r06=p._IWATE_MIXED_R06
  ledger={k:{'body_key':k,'state':'jma_system_tracked' if k in (*prior,r06) else 'ready'} for k in (*current,*prior,r06)}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d)
   missing=copy.deepcopy(ledger);missing.pop(r06)
   self.assertEqual(p.archive_iwate_reviewed_mixed_downgrade(st,missing,[],NOW),0)
   edited=copy.deepcopy(ledger);edited[current[0]]['editorial_correction']='keep'
   self.assertEqual(p.archive_iwate_reviewed_mixed_downgrade(st,edited,[],NOW),0)
   self.assertEqual(p.archive_iwate_reviewed_mixed_downgrade(st,ledger,[],NOW),0)
   self.assertTrue(all(v['state']=='ready' for k,v in ledger.items() if k in current))

class YaeyamaFiniteWave(unittest.TestCase):
 def test_missing_or_unverified_yaeyama_lifecycle_stays_pending(self):
  ids=('aeeb89ae401af09a5d11108f4469a52b542cafba218455ce04b285ad8343b1f4','c023ea61fee433e82385e1645d89d1da95f1fba31f779588400f00e814164802','63f1389b613d2f410f3bacf82e8c3c61d414a294d9f89abe4078670920439b4f')
  ledger={k+str(i):{'body_key':k,'state':'jma_system_tracked' if k==ids[1] else 'ready'} for k in ids for i in range(2)}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   state=Path(d);missing=copy.deepcopy(ledger);missing.pop(ids[1]+'0')
   self.assertEqual(p.archive_miyako_closed_wave(state,missing,[],NOW,yaeyama=True),0)
   self.assertEqual(p.archive_miyako_closed_wave(state,ledger,[],NOW,yaeyama=True),0)
   self.assertTrue(all(v['state']=='ready' for v in ledger.values() if v['body_key']!=ids[1]))

class ReviewedContextEndings(unittest.TestCase):
 def test_finite_ending_keeps_original_and_never_infers_warning_release(self):
  import hashlib
  rs=[];stamp='2026-12-25T23:00:00+09:00'
  for v in ('50','51'):
   r=ET.Element('Report');c=add(r,'Control');h=add(r,'Head');b=add(r,'Body');add(c,'Title','府県気象情報' if v=='50' else '府県気象解説情報');add(c,'PublishingOffice','気象庁');add(c,'Status','通常');add(h,'EventID','FJPTK260051');add(h,'Serial','4');add(h,'ReportDateTime',stamp);add(h,'InfoType','発表');add(add(h,'Headline'),'Text','伊豆諸島では可能性は低くなりました。');add(add(b,'Comment' if v=='50' else 'MeteorologicalInfos'),'Text','これで解説情報は終了します。');rs.append(r)
  url='https://www.data.jma.go.jp/developer/xml/data/20261225140018_0_VPFJ51_130000.xml';q={'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':'府県気象解説情報','source_url':url,'source_refs':[url,url.replace('VPFJ51','VPFJ50')],'date':stamp,'body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in rs)};key=p.payload_id(q);pin={key:(hashlib.sha256(q['body'].encode()).hexdigest(),'気象庁','FJPTK260051','4',stamp,'130000','20261225140018',('伊豆諸島',),'none')}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_CONTEXT_ENDINGS',pin):
   st=Path(d);p.archive(st,q);db={k:{'body_key':key,'state':'ready','jma_ai_lane':True} for k in ('a','b')}
   self.assertEqual(p.archive_reviewed_context_endings(st,{'a':db['a']},[],NOW),0)
   self.assertEqual(p.archive_reviewed_context_endings(st,db,[{'category':'災害','event_name':'伊豆諸島の大雨','articles':[]}],NOW),0)
   edited=copy.deepcopy(db);edited['b']['answer']={'keep':True};self.assertEqual(p.archive_reviewed_context_endings(st,edited,[],NOW),0)
   self.assertEqual(p.archive_reviewed_context_endings(st,db,[],NOW),2)
   self.assertTrue(db['a']['jma_explanatory_context']['warning_release_not_inferred']);self.assertEqual(p.body(st,key),q)
   self.assertEqual(p.archive_reviewed_context_endings(st,db,[],NOW),0)

class ReviewedEarlierExplanations(unittest.TestCase):
 def test_prior_needs_exact_later_risk_lowering_and_related_cases_stay(self):
  import hashlib
  def paired(serial,stamp,issued,closing):
   rs=[];headline='警報級の大雪となる可能性は低くなりました。' if closing else '大雪に警戒してください。'
   for v in ('50','51'):
    r=ET.Element('Report');c=add(r,'Control');h=add(r,'Head');b=add(r,'Body');add(c,'Title','府県気象情報' if v=='50' else '府県気象解説情報');add(c,'PublishingOffice','気象庁');add(c,'Status','通常');add(h,'EventID','FJPTK260049');add(h,'Serial',serial);add(h,'ReportDateTime',stamp);add(h,'InfoType','発表');add(add(h,'Headline'),'Text',headline);add(add(b,'Comment' if v=='50' else 'MeteorologicalInfos'),'Text',headline+('これで解説情報は終了します。' if closing else '次の情報を発表します。'));rs.append(r)
   url=f'https://www.data.jma.go.jp/developer/xml/data/{issued}_0_VPFJ51_130000.xml';return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':'府県気象解説情報','source_url':url,'source_refs':[url,url.replace('VPFJ51','VPFJ50')],'date':stamp,'body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in rs)}
  q=paired('6','2026-12-20T16:33:00+09:00','20261220073327',False);z=paired('7','2026-12-21T05:17:00+09:00','20261220201739',True);z['source_refs'][1]=z['source_refs'][1].replace('20261220201739','20261220201740');key=p.payload_id(q);end=p.payload_id(z);pin={key:(hashlib.sha256(q['body'].encode()).hexdigest(),end,hashlib.sha256(z['body'].encode()).hexdigest(),'気象庁','FJPTK260049','6','7',0,('東京都',))}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_PRIOR_EXPLANATIONS',pin):
   st=Path(d);p.archive(st,q);p.archive(st,z);db={k:{'body_key':key,'state':'ready','jma_ai_lane':True} for k in ('a','b')};db.update({k:{'body_key':end,'state':'jma_routine','reason':'jma_forecast_explanation'} for k in ('c','d')})
   no_later={k:v for k,v in db.items() if k!='d'};self.assertEqual(p.archive_reviewed_prior_explanations(st,no_later,[],NOW),0)
   self.assertEqual(p.archive_reviewed_prior_explanations(st,db,[{'category':'災害','event_name':'東京都の大雪','articles':[]}],NOW),0)
   for k in ('c','d'):db[k].update(state='jma_system_tracked',reason='jma_reviewed_explanatory_end')
   self.assertEqual(p.archive_reviewed_prior_explanations(st,db,[],NOW),0)
   for k in ('c','d'):db[k]['jma_explanatory_context']={'original_body_key':end,'warning_release_not_inferred':True}
   self.assertEqual(p.archive_reviewed_prior_explanations(st,db,[{'category':'災害','event_name':'東京都の地震','articles':[]}],NOW),2)
   self.assertTrue(db['a']['jma_explanatory_context']['warning_release_not_inferred']);self.assertEqual(db['a']['jma_explanatory_context']['later_body_key'],end)
   self.assertEqual(p.archive_reviewed_prior_explanations(st,db,[],NOW),0)

class ReviewedShimaneWave(unittest.TestCase):
 def test_original_and_exact_later_warning_transition_required(self):
  keys=p._SHIMANE_WAVE_KEYS;db={k:{'body_key':k,'state':'ready'} for k in keys};db[keys[3]]={'body_key':keys[3],'state':'jma_system_tracked','jma_warning_transition':{'decision':'official_downward_transition_private','public_case_matches':[]}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_shimane_wave(st,db,[],NOW),0)
   missing=copy.deepcopy(db);missing.pop(keys[2]);self.assertEqual(p.archive_reviewed_shimane_wave(st,missing,[],NOW),0)
   edited=copy.deepcopy(db);edited[keys[1]]['raw_answer']={'keep':True};self.assertEqual(p.archive_reviewed_shimane_wave(st,edited,[],NOW),0)
   unrelated=copy.deepcopy(db);unrelated[keys[3]]['jma_warning_transition']['public_case_matches']=['public-case'];self.assertEqual(p.archive_reviewed_shimane_wave(st,unrelated,[],NOW),0)

class ReviewedOrdinaryWarningSequences(unittest.TestCase):
 def test_all_exact_inputs_and_later_proof_required(self):
  spec=next(z for z in p._REVIEWED_ORDINARY_WARNING_SEQUENCES if len(z[0])==2);keys,final=spec[0],spec[3];db={k:{'body_key':k,'state':'ready'} for k in keys};db[final]={'body_key':final,'state':'jma_system_tracked','jma_warning_transition':{'decision':'official_downward_transition_private','public_case_matches':[]}}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_ORDINARY_WARNING_SEQUENCES',(spec,)),patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_ordinary_warning_sequences(st,db,[],NOW),0)
   missing=copy.deepcopy(db);missing.pop(keys[1]);self.assertEqual(p.archive_reviewed_ordinary_warning_sequences(st,missing,[],NOW),0)
   answered=copy.deepcopy(db);answered[keys[0]]['raw_answer']={'preserve':True};self.assertEqual(p.archive_reviewed_ordinary_warning_sequences(st,answered,[],NOW),0)
   linked=copy.deepcopy(db);linked[final]['jma_warning_transition']['public_case_matches']=['existing'];self.assertEqual(p.archive_reviewed_ordinary_warning_sequences(st,linked,[],NOW),0)

class ReviewedForecastContext(unittest.TestCase):
 def test_aomori_correction_pair_and_unmodified_ready_required(self):
  spec=next(z for z in p._REVIEWED_FORECAST_CONTEXT if len(z[0])==2);keys=spec[0];db={k:{'body_key':k,'state':'ready'} for k in keys}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_FORECAST_CONTEXT',(spec,)),patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_forecast_context(st,db,[],NOW),0)
   single=copy.deepcopy(db);single.pop(keys[1]);self.assertEqual(p.archive_reviewed_forecast_context(st,single,[],NOW),0)
   edited=copy.deepcopy(db);edited[keys[0]]['answer']={'keep':True};self.assertEqual(p.archive_reviewed_forecast_context(st,edited,[],NOW),0)
   self.assertTrue(all(v['state']=='ready' for v in db.values()))

class ReviewedWindMissingContext(unittest.TestCase):
 def test_missing_value_flag_is_retained_not_inferred(self):
  def pair(typed_flag):
   r0=ET.Element('Report');c=add(r0,'Control');add(c,'Title','府県気象情報');b=add(r0,'Body');add(add(b,'Comment'),'Text','［風の実況］\nアメダスによる速報値\n初山別\n最大風速 16.8メートル 西 ※欠測値を含む （１９日１４時２７分）\n［補足事項］\n情報を終了します。')
   r1=ET.Element('Report');c=add(r1,'Control');add(c,'Title','府県気象解説情報');b=add(r1,'Body');block=add(b,'MeteorologicalInfos',type='観測実況');it=add(add(block,'TimeSeriesInfo'),'Item');k=add(it,'Kind');pr=add(k,'Property');add(pr,'Type','風の実況');pa=add(pr,'WindPart');add(pa,'WindDirection','西');add(pa,'WindSpeed','16.8',unit='m/s',type='最大風速');add(pa,'Time','2026-12-19T14:27:00+09:00');
   if typed_flag:add(pa,'Remark','欠測あり')
   st=add(it,'Station');add(st,'Name','初山別');add(st,'Code','12345');add(st,'Location','北海道')
   return {'body_kind':'official_xml','publisher':'気象庁','body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in (r0,r1))}
  self.assertIsNone(p._paired_wind_measurements(pair(True),location='北海道'))
  self.assertIsNone(p._paired_wind_measurements(pair(False),location='北海道',allow_missing=True))
  facts=p._paired_wind_measurements(pair(True),location='北海道',allow_missing=True);self.assertEqual(len(facts),1);self.assertTrue(facts[0]['missing_values']);self.assertEqual(facts[0]['speed_mps'],16.8)

class ReviewedIshikariDowngrade(unittest.TestCase):
 def test_requires_parallel_and_explicit_later_transition(self):
  keys=p._ISHIKARI_MIXED_KEYS;db={k:{'body_key':k,'state':'jma_system_tracked'} for k in keys};db[keys[0]]['state']='ready';db[keys[1]]['jma_parallel_warning_detail']={'canonical_body_key':keys[0]};db[keys[2]]['jma_warning_transition']={'decision':'official_downward_transition_private','public_case_matches':[]}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_ishikari_mixed(st,db,[],NOW),0)
   missing=copy.deepcopy(db);missing.pop(keys[2]);self.assertEqual(p.archive_reviewed_ishikari_mixed(st,missing,[],NOW),0)
   wrong=copy.deepcopy(db);wrong[keys[1]]['jma_parallel_warning_detail']['canonical_body_key']='different';self.assertEqual(p.archive_reviewed_ishikari_mixed(st,wrong,[],NOW),0)

class ReviewedOshimaHistory(unittest.TestCase):
 def test_missing_hazard_specific_proof_or_ai_answer_keeps_waiting(self):
  keys=p._OSHIMA_WARNING_KEYS;db={k:{'body_key':k,'state':'ready'} for k in keys}
  for i in (7,8):db[keys[i]].update(state='jma_system_tracked',jma_warning_transition={'decision':'official_downward_transition_private','public_case_matches':[]})
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_oshima_history(st,db,[],NOW),0)
   missing=copy.deepcopy(db);missing.pop(keys[8]);self.assertEqual(p.archive_reviewed_oshima_history(st,missing,[],NOW),0)
   edited=copy.deepcopy(db);edited[keys[0]]['raw_answer']={'keep':True};self.assertEqual(p.archive_reviewed_oshima_history(st,edited,[],NOW),0)

class ReviewedOkinawaRoughSea(unittest.TestCase):
 def test_missing_original_or_protected_rows_do_not_publish(self):
  groups={k:2 for k,*_ in p._OKI_CURRENT_PAIRS}
  for a,b,*_ in p._OKI_CURRENT_CORRECTIONS:groups[a[0]]=groups[b[0]]=1
  for general,detail,*_ in p._OKI_CURRENT_WARNINGS:
   for k,_ in general:groups[k]=2 if len(general)==1 else 1
   groups[detail[0]]=1
  db={f'{k}-{n}':{'body_key':k,'state':'jma_system_tracked' if k.startswith('0f134d1c') else 'ready'} for k,count in groups.items() for n in range(count)}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=None):
   st=Path(d);ev=[];pub=[];outbox={}
   self.assertEqual(p.machine_reviewed_okinawa_wave(st,db,ev,pub,outbox,NOW),(0,0))
   edited=copy.deepcopy(db);edited[next(iter(edited))]['answer']={'keep':True}
   self.assertEqual(p.machine_reviewed_okinawa_wave(st,edited,ev,pub,outbox,NOW),(0,0))
   self.assertEqual((ev,pub,outbox),([],[],{}))
   self.assertEqual(sum(v['state']=='ready' for v in db.values()),24)

class ReviewedCurrentWaveHistory(unittest.TestCase):
 def test_needs_later_active_proof_and_preserves_protected_rows(self):
  spec=p._REVIEWED_ACTIVE_WAVE[0];generals,detail,later=spec[:3]
  db={k:{'body_key':k,'state':'ready'} for k,_ in (*generals,detail)}
  db[later[0]]={'body_key':later[0],'state':'jma_system_tracked','reason':'jma_warning_system'}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_ACTIVE_WAVE',(spec,)),patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_active_wave_history(st,db,[],NOW),0)
   no_later=copy.deepcopy(db);no_later.pop(later[0]);self.assertEqual(p.archive_reviewed_active_wave_history(st,no_later,[],NOW),0)
   protected=copy.deepcopy(db);protected[detail[0]]['raw_answer']={'keep':True}
   self.assertEqual(p.archive_reviewed_active_wave_history(st,protected,[],NOW),0)
   self.assertEqual(db[detail[0]]['state'],'ready')

class ReviewedFinalWarningStatus(unittest.TestCase):
 def test_incomplete_proofs_and_existing_answers_are_not_overwritten(self):
  spec=p._REVIEWED_FINAL_WARNING_GROUPS[0];targets,proofs,office,places=spec
  db={k:{'body_key':k,'state':'ready'} for k,_ in (*targets,*proofs)}
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_FINAL_WARNING_GROUPS',(spec,)),patch.object(p,'body',return_value=None):
   st=Path(d);self.assertEqual(p.archive_reviewed_final_warning_status(st,db,[],NOW),0)
   missing=copy.deepcopy(db);missing.pop(proofs[0][0]);self.assertEqual(p.archive_reviewed_final_warning_status(st,missing,[],NOW),0)
   edited=copy.deepcopy(db);edited[targets[0][0]]['raw_answer']={'keep':True};self.assertEqual(p.archive_reviewed_final_warning_status(st,edited,[],NOW),0)
   self.assertTrue(all(v['state']=='ready' for v in db.values()))

class ReviewedNaganoSnowTransition(unittest.TestCase):
 def test_exact_pair_private_and_related_case_protected(self):
  import hashlib
  def doc(stamp,down=False,missing=False):
   r=ET.Element('Report');c=add(r,'Control');h=add(r,'Head');b=add(r,'Body')
   title='気象特別警報・警報・注意報';office='長野地方気象台'
   add(c,'Title',title);add(c,'Status','通常');add(c,'EditorialOffice',office);add(c,'PublishingOffice',office)
   add(h,'ReportDateTime',stamp);add(h,'InfoType','発表');add(add(h,'Headline'),'Text','大雪警報・注意報')
   w=add(b,'Warning',type='市町村等')
   for i in range(18 if missing else 19):
    item=add(w,'Item');kind=add(item,'Kind');add(kind,'Name','大雪注意報' if down else '大雪警報');add(kind,'Code','12' if down else '06');add(kind,'Status','警報から注意報' if down else '発表' if i<11 else '継続');area=add(item,'Area');add(area,'Name','長野'+str(i));add(area,'Code',str(200000+i));add(item,'ChangeStatus','警報・注意報種別に変化有' if down else '変化無')
   add(b,'Notice','［危険警報・氾濫特別警報の発表状況］\nなし\n［お知らせ］\n令和８年４月１８日に発生した長野県北部の地震で、揺れの大きかった大町市については、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。')
   url='https://www.data.jma.go.jp/developer/xml/data/20261226'+('061132' if down else '071608')+'_0_VPWW53_200000.xml'
   return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':title,'source_url':url,'source_refs':[url],'date':stamp,'body':compact_xml(ET.tostring(r,encoding='unicode'))}
  def pin(qq):return tuple((p.payload_id(q),hashlib.sha256(q['body'].encode()).hexdigest(),q['date']) for q in qq)
  q=doc('2026-12-26T07:16:00+09:00');z=doc('2026-12-26T15:11:00+09:00',True);stamp=datetime(2026,12,26,10,tzinfo=timezone.utc);pair=pin([q,z]);a,b=[x[0] for x in pair]
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_NAGANO_SNOW_PAIR',pair):
   st=Path(d);p.archive(st,q);p.archive(st,z);db={'a':{'body_key':a,'state':'review','reason':'jma_large_verified_body_needs_structured_adjudication','jma_ai_lane':True},'b':{'body_key':b,'state':'ready','jma_ai_lane':True}}
   self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,{'a':db['a']},[],stamp),0)
   changed=copy.deepcopy(db);changed['b']['answer']={'keep':True};self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,changed,[],stamp),0)
   for category in ('災害','地域・インフラ','インフラ・地域'):
    self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,db,[{'category':category,'event_name':'長野の大雪','articles':[]}],stamp),0)
   self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,db,[{'category':'その他','articles':[{'url':q['source_url']}]}],stamp),0)
   self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,db,[],stamp),2)
   self.assertEqual(db['a']['jma_historical_warning']['later_body_key'],b);self.assertEqual(len(db['b']['jma_warning_transition']['track_keys']),19);self.assertEqual(p.body(st,a),q);self.assertEqual(p.body(st,b),z)
   self.assertTrue(db['a']['jma_ai_ever']);self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,db,[],stamp),0)
  bad=doc(z['date'],True,True);pair=pin([q,bad])
  with tempfile.TemporaryDirectory() as d,patch.object(p,'_REVIEWED_NAGANO_SNOW_PAIR',pair):
   st=Path(d);p.archive(st,q);p.archive(st,bad);db={k:{'body_key':k,'state':'ready'} for k,_,_ in pair};self.assertEqual(p.archive_reviewed_nagano_snow_transition(st,db,[],stamp),0)
