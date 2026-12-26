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
