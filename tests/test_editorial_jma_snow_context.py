import unittest,tempfile,sys,json
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_system as j
import production as p
from jma_edition import compact_xml

STAMP='2026-12-21T04:25:00+09:00'
WHEN='2026-12-21T04:00:00+09:00'
HEAD='群馬県では、警報級の大雪となる可能性は低くなりました。'
END='今後発表する防災気象情報に留意してください。\nこれで、「群馬県気象解説情報（大雪）」は終了します。'
OBS_HEADER='２１日０４時現在の主な地点の実況・解析は以下のとおりです。'
DATA=[('２４時間降雪量（アメダスによる速報値）','SnowfallDepthPart','SnowfallDepth','２４時間の降雪深さ',28),('積雪の深さ（アメダスによる速報値）','SnowDepthPart','SnowDepth','積雪深',25)]
URL='https://www.data.jma.go.jp/developer/xml/data/20261220192550_0_VPFJ51_100000.xml'
def el(parent,name,txt=None,**attr):
    n=ET.SubElement(parent,name,attr);n.text=txt;return n
def pair():
    rs=[]
    for v in ('50','51'):
        r=ET.Element('Report');c=el(r,'Control');h=el(r,'Head');b=el(r,'Body')
        el(c,'Title','府県気象情報' if v=='50' else '府県気象解説情報');el(c,'Status','通常');el(c,'PublishingOffice','前橋地方気象台')
        el(h,'Title','群馬県気象解説情報（大雪）');el(h,'InfoType','発表');el(h,'InfoKind','同一現象用平文情報' if v=='50' else '気象解説情報');el(h,'ReportDateTime',STAMP);el(h,'Serial','1');el(h,'EventID','case');el(el(h,'Headline'),'Text',HEAD)
        if v=='50':
            el(b,'Notice');el(el(b,'Comment'),'Text','［気象概況］\n'+HEAD+'\n［雪の実況］\n'+'\n'.join(OBS_HEADER+'\n'+row[0]+'\n草津 '+str(row[4])+'センチ' for row in DATA)+'\n［補足事項］\n'+END)
        else:
            def narrative(typ,name,text):
                z=el(b,'MeteorologicalInfos',type=typ);mi=el(z,'MeteorologicalInfo');el(mi,'DateTime',STAMP);pr=el(el(el(mi,'Item'),'Kind'),'Property');el(pr,'Type',name);el(pr,'Text',text,type='本文')
            narrative('概況','気象概況',HEAD)
            ob=el(b,'MeteorologicalInfos',type='観測実況')
            for label,partname,ename,etype,value in DATA:
                mi=el(ob,'MeteorologicalInfo');el(mi,'DateTime',STAMP)
                def record():
                    item=el(mi,'Item');pr=el(el(item,'Kind'),'Property');el(pr,'Type','雪の実況');return item,pr
                _,first=record();el(first,'Text',OBS_HEADER,type='解説');el(first,'Text',label,type='気象要素')
                item,pr=record();part=el(pr,partname);el(part,'Sentence',str(value)+'センチ');el(part,ename,str(value),unit='cm',type=etype,description=str(value)+'センチ');el(part,'Time',WHEN)
                st=el(item,'Station');el(st,'Name','草津');el(st,'Code','42121',type='アメダス地点番号');el(st,'Location','群馬県')
                _,last=record();el(last,'Text',type='補足')
            narrative('付加情報','補足事項',END)
        rs.append(r)
    return rs
def q(rs):
    return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':'府県気象解説情報','source_url':URL,'source_refs':[URL,URL.replace('VPFJ51','VPFJ50')],'date':STAMP,'body':'\n'.join(compact_xml(ET.tostring(r,encoding='unicode')) for r in rs)}
class SnowContext(unittest.TestCase):
    def test_pair_keeps_observed_values_and_archives_privately(self):
        qs=q(pair());facts=j.snow_observation_context(qs)
        self.assertEqual({f['value_cm'] for f in facts},{25,28})
        self.assertTrue(all(f['station_code']=='42121' and f['observed_at']==WHEN for f in facts))
        self.assertFalse(j.forecast_explanation_only(qs))
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);key=p.archive(state,qs);db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}}
            stats=j.triage(state,db,p.body,now=STAMP)
            self.assertEqual(stats['snow_observation_context'],1);self.assertEqual(db['a']['state'],'jma_system_tracked')
            self.assertEqual(p.body(state,key),qs)
            self.assertEqual(json.loads((state/'jma_system_records'/(key+'.v'+str(j.PARSER_VERSION)+'.json')).read_text())['facts'],facts)
    def test_mismatch_larger_unknown_actual_harm_and_unpaired_do_not_pass(self):
        for mode in ('mismatch','larger','harm','unknown','time','warning','unpaired'):
            rs=pair();old,new=rs;raw=j.child(j.child(j.child(old,'Body'),'Comment'),'Text')
            if mode=='mismatch':raw.text=raw.text.replace('28センチ','27センチ')
            if mode=='larger':
                raw.text=raw.text.replace('28センチ','99センチ')
                e=next(x for x in new.iter() if j.local(x)=='SnowfallDepth');e.text='99';e.set('description','99センチ')
                next(x for x in new.iter() if j.local(x)=='Sentence').text='99センチ'
            if mode=='harm':raw.text=raw.text.replace(HEAD,HEAD+'住宅が倒壊しました。')
            if mode=='unknown':next(x for x in new.iter() if j.local(x)=='Code').text='99999'
            if mode=='time':next(x for x in new.iter() if j.local(x)=='Time').text='2026-12-21T03:00:00+09:00'
            if mode=='warning':raw.text=raw.text.replace(HEAD,'大雪警報を発表しました。')
            if mode=='unpaired':rs=rs[:1]
            self.assertIsNone(j.snow_observation_context(q(rs)),mode)
    def test_historical_notice_requires_prior_immutable_document(self):
        from hashlib import sha256
        from unittest.mock import patch
        note='令和8年4月18日に発生した長野県北部の地震で、揺れの大きかった大町市については、土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。'
        risk='長野県の警報級の可能性は低くなりましたが、21日明け方にかけて、断続的に雪が降るでしょう。'
        heading='長野県の警報級の可能性は低くなりましたが、21日明け方にかけて、引き続き大雪や路面の凍結による交通障害に注意してください。'
        def nagano(stamp,when,day,hour):
            rs=pair()
            for r in rs:
                for eln in r.iter():
                    if eln.text:
                        eln.text=eln.text.replace(HEAD,risk).replace('群馬県','長野県').replace('前橋地方気象台','長野地方気象台').replace('草津','上田市菅平').replace('42121','48216').replace(STAMP,stamp).replace(WHEN,when).replace(OBS_HEADER,f'{day}日{hour}時現在の主な地点の実況・解析は以下のとおりです。')
                j.child(j.child(j.child(r,'Head'),'Headline'),'Text').text=heading
            old,new=rs
            j.child(j.child(j.child(old,'Body'),'Comment'),'Text').text+='\n［お知らせ］\n'+note
            info=next(x for x in j.child(new,'Body') if x.get('type')=='付加情報')
            mi=el(info,'MeteorologicalInfo');el(mi,'DateTime',stamp);pr=el(el(el(mi,'Item'),'Kind'),'Property');el(pr,'Type','お知らせ');el(pr,'Text',note)
            qs=q(rs);qs['date']=stamp;qs['source_url']=URL.replace('100000','200000').replace('20261220192550','20261220'+hour+'2550');qs['source_refs']=[qs['source_url'],qs['source_url'].replace('VPFJ51','VPFJ50')]
            return qs
        early=nagano('2026-12-21T03:25:00+09:00','2026-12-21T03:00:00+09:00','21','03')
        late=nagano(STAMP,WHEN,'21','04')
        with tempfile.TemporaryDirectory() as d,patch.object(j,'_HISTORICAL_FORECAST_NOTES',{'長野地方気象台':sha256(note.encode()).hexdigest()}):
            state=Path(d);k1=p.archive(state,early);k2=p.archive(state,late)
            db={'a':{'row':{'feed':'jma_extra','url':late['source_url']},'state':'ready','body_key':k2}}
            self.assertIsNone(j.snow_observation_context(late))
            self.assertEqual(j.triage(state,db,p.body,now=STAMP).get('snow_observation_context',0),0)
        with tempfile.TemporaryDirectory() as d,patch.object(j,'_HISTORICAL_FORECAST_NOTES',{'長野地方気象台':sha256(note.encode()).hexdigest()}):
            state=Path(d);k1=p.archive(state,early);k2=p.archive(state,late)
            db={'a':{'row':{'feed':'jma_extra','url':late['source_url']},'state':'ready','body_key':k2},'b':{'row':{'feed':'jma_extra','url':early['source_url']},'state':'ready','body_key':k1}}
            result=j.triage(state,db,p.body,now=STAMP)
            self.assertEqual(result['snow_observation_context'],1)
            self.assertEqual(db['a']['state'],'jma_system_tracked')
            self.assertEqual(db['b']['state'],'ready')
            saved=json.loads((state/'jma_system_records'/(k2+'.v'+str(j.PARSER_VERSION)+'.json')).read_text())
            self.assertEqual(saved['historical_notice_prior_body_key'],k1)
            self.assertEqual(len(saved['facts']),2)
if __name__=='__main__':unittest.main()

class RegionalSnowContext(unittest.TestCase):
    def test_exact_regional_review_pin_only(self):
        from hashlib import sha256
        from unittest.mock import patch
        rs=pair()
        for r in rs:
            c=j.child(r,'Control')
            j.child(c,'PublishingOffice').text='気象庁'
            j.child(c,'Title').text=j.val(c,'Title').replace('府県','地方')
        item=q(rs)
        url=URL.replace('VPFJ51_100000','VPCJ51_130000')
        item.update(source_url=url,source_refs=[url,url.replace('VPCJ51','VPCJ50')])
        pin={sha256(item['body'].encode()).hexdigest():('20261220192550','130000','case','1',STAMP,2)}
        with patch.object(j,'_REGIONAL_SNOW_CLOSURE',pin):
            facts=j.regional_snow_observation_context(item)
            self.assertEqual({f['value_cm'] for f in facts},{25,28})
            self.assertEqual({f['location'] for f in facts},{'群馬県'})
            self.assertIsNone(j.regional_snow_observation_context(dict(item,body=item['body']+' ')))
            self.assertIsNone(j.regional_snow_observation_context(dict(item,source_refs=[url])))
            self.assertIsNone(j.regional_snow_observation_context(dict(item,publisher='unknown')))
            with tempfile.TemporaryDirectory() as d:
                state=Path(d);key=p.archive(state,item)
                db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}}
                self.assertEqual(j.triage(state,db,p.body,now=STAMP)['snow_observation_context'],1)
                self.assertEqual(db['a']['state'],'jma_system_tracked')
                self.assertEqual(p.body(state,key),item)

class ReviewedPrefectureSnow(unittest.TestCase):
    def test_pinned_prefecture_pair_retains_measurements_and_caution(self):
        from unittest.mock import patch
        from hashlib import sha256
        item=q(pair())
        pin={sha256(item['body'].encode()).hexdigest():('20261220192550','100000','前橋地方気象台','case','1',STAMP,2)}
        with patch.object(j,'_PREFECTURE_SNOW_CLOSURES',pin):
            facts=j.reviewed_prefecture_snow_context(item)
            self.assertEqual({f['value_cm'] for f in facts if f['kind']=='snow_observation_context'},{25,28})
            self.assertEqual([f['text'] for f in facts if f['kind']=='snow_advisory_context'],[HEAD])
            self.assertIsNone(j.reviewed_prefecture_snow_context(dict(item,body=item['body']+' ')))
            self.assertIsNone(j.reviewed_prefecture_snow_context(dict(item,source_refs=item['source_refs'][:1])))
            self.assertIsNone(j.reviewed_prefecture_snow_context(dict(item,publisher='unknown')))
