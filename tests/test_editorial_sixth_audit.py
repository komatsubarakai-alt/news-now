import copy,json,tempfile,unittest,sys
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as cl
import jma_system as j
from jma_edition import compact_xml
from test_editorial_fifth_audit import detail,row,NOW

def variant(code='VXSE52',eid='20261218214215',report='2026-12-18T21:44:00+09:00',mag='2.3',idx=0,info='発表',maxlg='2',warning='71'):
 title,head,kind={'VXSE52':('震源に関する情報','震源に関する情報','震源速報'),'VXSE62':('長周期地震動に関する観測情報','長周期地震動に関する観測情報','長周期地震動に関する観測情報'),'VTSE41':('津波警報・注意報・予報a','津波予報','津波警報・注意報・予報')}[code]
 headline='<Text>１８日２１時４２分ころ、地震がありました。</Text>' if code=='VXSE52' else '<Text>津波予報（若干の海面変動）を発表しました。</Text>' if code=='VTSE41' else '<Text>長周期地震動を観測しました。</Text>'
 eq=f'<Earthquake><OriginTime>2026-12-18T21:42:00+09:00</OriginTime><Hypocenter><Area><Name>熊本県天草・芦北地方</Name><Code>743</Code></Area></Hypocenter><Magnitude type="Mj">{mag}</Magnitude></Earthquake>'
 body=eq+'<Comments><ForecastComment codeType="固定付加文"><Text>この地震による津波の心配はありません。</Text><Code>0215</Code></ForecastComment></Comments>' if code=='VXSE52' else eq+f'<Intensity><Observation><MaxInt>1</MaxInt><MaxLgInt>{maxlg}</MaxLgInt><Pref><Name>熊本県</Name><MaxLgInt>{maxlg}</MaxLgInt></Pref></Observation></Intensity><Comments/>' if code=='VXSE62' else eq+f'<Tsunami><Forecast><Item><Area><Name>熊本県</Name><Code>690</Code></Area><Category><Kind><Name>津波予報（若干の海面変動）</Name><Code>{warning}</Code></Kind><LastKind><Name>津波なし</Name><Code>00</Code></LastKind></Category><MaxHeight><TsunamiHeight unit="m" type="津波の高さ" description="０．２ｍ未満">0.2</TsunamiHeight></MaxHeight></Item></Forecast></Tsunami><Text>これらの沿岸では今後半日程度は若干の海面変動が継続する可能性が高いと考えられます。</Text><Comments><Text>＜津波予報（若干の海面変動）＞\n若干の海面変動が予想されますが、被害の心配はありません。</Text></Comments>'
 raw=f'<Report><Control><Title>{title}</Title><Status>通常</Status><PublishingOffice>気象庁</PublishingOffice></Control><Head><Title>{head}</Title><ReportDateTime>{report}</ReportDateTime><InfoType>{info}</InfoType><InfoKind>{kind}</InfoKind><EventID>{eid}</EventID><Headline>{headline}</Headline></Head><Body>{body}</Body></Report>'
 return dict(id=f'variant_{idx}',feed='jma_eqvol',publisher='気象庁',rss_title=title,body_kind='official_xml',source_url=f'https://www.data.jma.go.jp/developer/xml/data/20261218124503_{idx}_{code}_270000.xml',date=report,body=compact_xml(raw),case_candidates=[])

class SixthAudit(unittest.TestCase):
 def test_variants_attach_and_archive_only_one_verified_case(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);e=[];v=[];o={};base=detail()
   key=p.archive(st,base);db={'initial':row(base,key)}
   j.triage(st,db,p.body,now=NOW.isoformat());self.assertEqual(p.machine_quake_publications(st,db,e,v,o,NOW)['published_rows'],1)
   fixtures={'hypo':variant(idx=1),'long':variant('VXSE62',idx=2),'minor':variant('VTSE41',idx=3),'other':variant(idx=4,eid='20261218214216'),'mag':variant(idx=5,mag='2.8'),'warning':variant('VTSE41',idx=6,warning='52'),'unknown':variant('VXSE62',idx=7,maxlg='5'),'correction':variant(idx=8,info='訂正'),'newer':variant(idx=9,report='2026-12-18T21:46:00+09:00')}
   for k,q in fixtures.items():db[k]=row(q,p.archive(st,q))
   for k in ('hypo','minor','long'):self.assertEqual(j.earthquake_identity(fixtures[k]),'20261218214215')
   for k in ('warning','unknown','correction'):self.assertIsNone(j.earthquake_identity(fixtures[k]))
   out=p.resolve_quake_variants(st,db,e,v,o,NOW)
   self.assertEqual(out['earlier_hypocenters_archived'],1);self.assertEqual(out['minor_tsunami_forecasts_tracked'],1);self.assertEqual(out['long_period_observations_attached'],1)
   self.assertEqual(len(v),1);self.assertEqual(v[0]['article_count'],2);self.assertEqual(v[0]['progress_count'],0);self.assertIn('最大階級2',v[0]['summary'])
   self.assertEqual(db['long']['state'],'accepted');self.assertEqual(db['hypo']['state'],'jma_system_tracked');self.assertEqual(db['minor']['state'],'jma_system_tracked')
   self.assertTrue(all(db[k]['state']=='ready' for k in ('other','mag','warning','unknown','correction','newer')))
   self.assertEqual(p.confirmed_quake_fact(v[0],st)['event_id'],'20261218214215')
   self.assertEqual(p.resolve_quake_variants(st,db,e,v,o,NOW)['published_updates'],0)
   fn=Mock(side_effect=AssertionError('paid'));self.assertEqual(p.compare_full(fixtures['other'],base,fn)['same_event'],'no');fn.assert_not_called()
 def test_policy_prompt_prevents_positive_exclusion(self):
  self.assertIn('not_applicableは対象外専用',cl.SINGLE_PROMPT);self.assertIn('過去の手続きが存在するというだけでunknownにしない',cl.SINGLE_PROMPT)
 def test_no_manual_audited_policy_without_exact_raw(self):
  q=p._SIXTH_POLICY_DECISIONS[0]
  self.assertFalse(p.verified_sixth_policy_audit(Path('/tmp/absent-sixth-audit'),{},q[0],[]))

if __name__=='__main__':unittest.main()
