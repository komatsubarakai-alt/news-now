import copy,datetime,hashlib,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
NOW=datetime.datetime.fromisoformat('2026-12-26T16:08:00+09:00')

class IshikariTransport(unittest.TestCase):
 def test_missing_or_modified_proof_never_publishes(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);db={};events=[];public=[];out={}
   self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),0)
   for i,(k,_,f) in enumerate(p._ISHIKARI_CURRENT_TRANSPORT):
    db[str(i)]={'body_key':k,'state':('review','jma_system_tracked','ready','ready')[i],'reason':('jma_large_verified_body_needs_structured_adjudication','jma_parallel_warning_detail','','')[i]}
   before=copy.deepcopy(db)
   self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),0)
   self.assertEqual(db,before);self.assertEqual(public,[]);self.assertEqual(out,{})
   db['0']['event_id']='existing'
   self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),0)
 def test_exact_media_sources_and_parallel_weather_required(self):
  def q(feed,title,b,url,dt):
   return {'id':'fixture','feed':feed,'publisher':'公式発行者','rss_title':title,'source_url':url,'date':dt,'body_kind':'publisher_article_body','body':b,'source_refs':[url],'case_candidates':[]}
  hbc=q('hbcv','大雪で札幌周辺の交通網に大きな影響','午後3時30分現在　60便以上の欠航　午後12時30分から全線で運休　417本(特急:45本、エアポート:71本、普通・快速:301本)　札幌圏については運転見合わせは行っておらず　快速エアポート　釧網線', 'https://news.yahoo.co.jp/articles/hbcfixture','2026-12-26T15:52:14+09:00')
  stv=q('stv','降雪で147本運休','12月26日9時30分　運休は計147本　降雪の影響　快速エアポート　釧網線','https://news.yahoo.co.jp/articles/stvfixture','2026-12-26T09:46:01+09:00')
  a=q('jma_extra','気象特別警報・警報・注意報','検証用の公式原本','https://www.data.jma.go.jp/developer/xml/data/20261226064932_0_VPWW53_016000.xml','2026-12-26T15:49:30+09:00')
  b=copy.deepcopy(a);b['source_url']=b['source_refs'][0]='https://www.data.jma.go.jp/developer/xml/data/20261226064932_0_VPWW54_016000.xml';b['body']='検証用の別版原本'
  qq=(a,b,hbc,stv)
  facts=[{'office':'札幌管区気象台','report_at':'2026-12-26T15:49:00+09:00','status':'警報から注意報','area':'札幌市','kind':k} for k in ('大雪注意報','風雪注意報')]+[{'office':'札幌管区気象台','report_at':'2026-12-26T15:49:00+09:00','status':'警報から注意報','area':str(i),'kind':'大雪注意報'} for i in range(21)]
  facts.extend({'office':'札幌管区気象台','report_at':'2026-12-26T15:49:00+09:00','status':'継続','area':str(i),'kind':'大雪注意報'} for i in range(194))
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);db={};events=[];public=[];out={};spec=[]
   for i,x in enumerate(qq):
    k=p.archive(st,x);spec.append((k,hashlib.sha256(x['body'].encode()).hexdigest(),x['feed']))
    db[str(i)]={'body_key':k,'state':('review','jma_system_tracked','ready','ready')[i],'reason':('jma_large_verified_body_needs_structured_adjudication','jma_parallel_warning_detail','','')[i]}
   with patch.object(p,'_ISHIKARI_CURRENT_TRANSPORT',tuple(spec)),patch.object(p,'warning_facts',return_value=(facts,'ai')),patch.object(p,'parallel_warning_signature',return_value=('matched',)),patch.object(p,'warning_downward_transition',return_value={'changes':facts}),patch.object(p,'load_corrections',return_value={}):
    with patch.object(p,'parallel_warning_signature',side_effect=[('one',),('two',)]):
     self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),0)
    self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),1)
    self.assertEqual(p.operator_reviewed_ishikari_transport(st,db,events,public,out,NOW),0)
    self.assertEqual(len(public),1);self.assertEqual(len(public[0]['articles']),2)
    self.assertEqual(public[0]['progress_count'],0);self.assertIn('全面復旧は確認されていません',public[0]['summary'])
    self.assertEqual(db['0']['state'],'jma_system_tracked');self.assertEqual(db['1']['state'],'jma_system_tracked')
    self.assertEqual(db['2']['state'],'accepted');self.assertEqual(db['3']['state'],'accepted')
    self.assertTrue(all(not a['description'] for a in public[0]['articles']))
