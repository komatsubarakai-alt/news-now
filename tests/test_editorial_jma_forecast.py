import unittest,tempfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_system as j
from jma_edition import compact_xml
import production as p
D='2026-12-25T17:00:31+09:00'
def forecast(variant='51',obs=False,head='明日は大雪となる見込みです。',unexpected=False):
    title='府県気象解説情報' if variant=='51' else '府県気象情報'
    kind='気象解説情報' if variant=='51' else '同一現象用平文情報'
    c='<MeteorologicalInfos type="概況"><MeteorologicalInfo><Type>気象概況</Type><Text>明日は寒気が流れ込む見込みです。</Text></MeteorologicalInfo></MeteorologicalInfos><MeteorologicalInfos type="予想"><MeteorologicalInfo><Type>雪の予想</Type><Text>今夜から予想される１２時間降雪量は多い所で、</Text><Text>北部では大雪となるでしょう。</Text></MeteorologicalInfo></MeteorologicalInfos><MeteorologicalInfos type="防災事項"><MeteorologicalInfo><Type>防災事項</Type><Text>交通障害に警戒してください。</Text></MeteorologicalInfo></MeteorologicalInfos><MeteorologicalInfos type="付加情報"><MeteorologicalInfo><Type>補足事項</Type><Text>今後発表する防災気象情報に留意してください。次は明日６時に発表する予定です。</Text></MeteorologicalInfo></MeteorologicalInfos>'
    if variant=='50':c='<Notice/><Comment><Text>［気象概況］\n明日は寒気が流れ込む見込みです。\n［雪の予想］\n北部では大雪となるでしょう。\n今夜から予想される１２時間降雪量は多い所で、\n　北部山地　１５センチ\n［防災事項］\n交通障害に警戒してください。\n［補足事項］\n次の情報は明日６時に発表する予定です。</Text></Comment>'
    if obs:c=c.replace('大雪となるでしょう。','被害が発生しました。')
    if unexpected:c+= '<MeteorologicalInfos type="実況"><MeteorologicalInfo><Type>観測</Type></MeteorologicalInfo></MeteorologicalInfos>'
    xml=f'<Report><Control><Title>{title}</Title><Status>通常</Status></Control><Head><InfoType>発表</InfoType><InfoKind>{kind}</InfoKind><Headline><Text>{head}</Text></Headline></Head><Body>{c}</Body></Report>'
    url=f'https://www.data.jma.go.jp/developer/xml/data/20261225080032_0_VPFJ{variant}_330000.xml'
    return {'feed':'jma_extra','publisher':'気象庁','body_kind':'official_xml','rss_title':title,'date':D,'source_url':url,'source_refs':[url],'body':compact_xml(xml)}
class ForecastOnly(unittest.TestCase):
    def test_narrow_forecast_explicit_positive_language_and_exclusions(self):
        for variant in ['50','51']:
            self.assertTrue(j.forecast_explanation_only(forecast(variant)))
            self.assertFalse(j.forecast_explanation_only(forecast(variant,obs=True)))
            self.assertFalse(j.forecast_explanation_only(forecast(variant,head='大雪警報を発表しました。')))
            self.assertFalse(j.forecast_explanation_only(forecast(variant,unexpected=True)))
        a,b=forecast('50'),forecast('51')
        both=dict(b,body=a['body']+'\n'+b['body'])
        self.assertTrue(j.forecast_explanation_only(both))
        self.assertFalse(j.forecast_explanation_only(dict(b,body=forecast('50',obs=True)['body']+'\n'+b['body'])))
    def test_forecast_only_issue_completion_and_wave_table(self):
        from xml.sax.saxutils import escape
        def q(variant,heading,parts):
            x=forecast(variant);title=x['rss_title'];kind='気象解説情報' if variant=='51' else '同一現象用平文情報'
            if variant=='50':b='<Notice/><Comment><Text>'+escape('\n'.join('［'+k+'］\n'+t for k,t in parts))+'</Text></Comment>'
            else:
                typ={'気象概況':'概況','波の予想':'予想','防災事項':'防災事項','補足事項':'付加情報'}
                b=''.join('<MeteorologicalInfos type="'+typ[k]+'"><MeteorologicalInfo><Type>'+k+'</Type><Text>'+escape(t)+'</Text></MeteorologicalInfo></MeteorologicalInfos>' for k,t in parts)
            x['body']=compact_xml(f'<Report><Control><Title>{title}</Title><Status>通常</Status></Control><Head><InfoType>発表</InfoType><InfoKind>{kind}</InfoKind><Headline><Text>{heading}</Text></Headline></Head><Body>{b}</Body></Report>');return x
        for v in ('50','51'):
            heading='山口県では、落雷や竜巻などの激しい突風のおそれはなくなりました。'
            self.assertTrue(j.forecast_explanation_only(q(v,heading,[('気象概況',heading),('補足事項','これで情報を終了します。')])))
            self.assertTrue(j.forecast_explanation_only(q(v,'落雷や竜巻などの激しい突風に注意してください。',[('気象概況','寒気が流れ込み、大気の状態が不安定となる見込みです。'),('防災事項','安全確保に努めてください。'),('補足事項','これで情報を終了します。')])))
            self.assertFalse(j.forecast_explanation_only(q(v,'山口県では、大雨のおそれはなくなりました。',[('気象概況','道路が冠水しているため、安全確保に努めてください。'),('補足事項','これで情報を終了します。')])))
            self.assertFalse(j.forecast_explanation_only(q(v,heading,[('気象概況','大雨警報を解除しました。'),('補足事項','これで情報を終了します。')])))
            self.assertFalse(j.forecast_explanation_only(q(v,heading,[('気象概況','落雷による被害が発生しました。'),('補足事項','これで情報を終了します。')])))
        wave=[('気象概況','海はしけとなる見込みです。'),('波の予想','２６日に予想される波の高さ\n嶺北 ６メートル うねりを伴う'),('補足事項','この情報は「福井県気象解説情報（大雪・高波）」を引き継ぐものです。')]
        self.assertTrue(j.forecast_explanation_only(q('50','高波に警戒してください。',wave)))
        self.assertTrue(j.forecast_explanation_only(q('51','高波に警戒してください。',[wave[0],('波の予想','２６日に予想される波の高さ'),wave[2]])))
    def test_archives_without_ai(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);q=forecast();key=p.archive(state,q)
            db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}}
            r=j.triage(state,db,p.body,now=D)
            self.assertEqual(r['forecast_explanation'],1)
            self.assertEqual(db['a']['state'],'jma_routine')
            self.assertEqual(p.body(state,key),q)
    def test_wind_forecast_table_is_not_actual_observation(self):
        from xml.etree import ElementTree as ET
        for v in ('50','51'):
            x=forecast(v);r=j.roots(x)[0];b=j.child(r,'Body')
            if v=='50':
                t=j.child(j.child(b,'Comment'),'Text')
                t.text+='\n［風の予想］\n２５日から２６日にかけて予想される最大風速（最大瞬間風速）\n沿岸海上 ２０メートル （３０メートル）'
            else:
                m=ET.SubElement(b,'MeteorologicalInfos',{'type':'予想'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='風の予想';t=ET.SubElement(mi,'Text');t.text='予想される最大風速（最大瞬間風速）'
            x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertTrue(j.forecast_explanation_only(x))
            for unsafe in ('実際に最大風速３０メートルを観測しました。','暴風警報を発表しました。','冠水して交通障害が発生しました。'):
                original=t.text;t.text+='\n'+unsafe;x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertFalse(j.forecast_explanation_only(x));t.text=original
    def test_synoptic_motion_and_future_assumptions_not_damage(self):
        from xml.etree import ElementTree as ET
        for v in ('50','51'):
            x=forecast(v);r=j.roots(x)[0];b=j.child(r,'Body')
            synoptic='低気圧が日本海にあって、発達しながら北東へ進んでいます。今後、別の低気圧が沖合で発生して、冬型の気圧配置が強まる見込みです。'
            if v=='50':
                t=j.child(j.child(b,'Comment'),'Text')
                t.text=t.text.replace('明日は寒気が流れ込む見込みです。',synoptic)
            else:
                t=next(n for n in b.iter() if j.local(n)=='Text')
                t.text=synoptic
            x['body']=compact_xml(ET.tostring(r,encoding='unicode'))
            self.assertTrue(j.forecast_explanation_only(x))
            original=t.text
            for unsafe in ('現在、道路が冠水しています。','低気圧が発達して停電が発生しました。','実際の最大風速を観測しました。','大雨警報を発表しました。'):
                t.text=original+unsafe;x['body']=compact_xml(ET.tostring(r,encoding='unicode'))
                self.assertFalse(j.forecast_explanation_only(x))
        self.assertTrue(j._forecast_narrative('冬型の気圧配置が現在の予想以上に強まった場合には、高波となる可能性があります。'))
        self.assertFalse(j._forecast_narrative('現在、高波による被害が発生しました。'))
        self.assertFalse(j._forecast_narrative('低気圧が日本海にあって、北東へ進んでいます。'))
        self.assertTrue(j._forecast_narrative('低気圧が日本海にあって、北東へ進んでいます。','気象概況'))
    def test_tide_prediction_tables_and_local_advisories(self):
        from xml.etree import ElementTree as ET
        for v in ('50','51'):
            x=forecast(v);r=j.roots(x)[0];b=j.child(r,'Body')
            if v=='50':
                t=j.child(j.child(b,'Comment'),'Text')
                t.text+='\n市町村毎の早期注意情報（警報級の可能性）、警報・注意報などの詳細については、気象庁ホームページをご覧ください。\n［潮位の予想］\n２６日に予想される最高潮位\n沿岸地方 標高 １．１メートル\n１２月２６日に予想される満潮時刻\n沿岸地方\n港 ０５時５０分 １５時２５分'
            else:
                m=ET.SubElement(b,'MeteorologicalInfos',{'type':'予想'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='潮位の予想';t=ET.SubElement(mi,'Text');t.text='２６日に予想される最高潮位。１２月２６日に予想される満潮時刻。'
            x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertTrue(j.forecast_explanation_only(x))
            orig=t.text
            for unsafe in ('高潮によって既に住宅が浸水した。','潮位を観測しました。','潮位の警報を発表しました。'):
                t.text=orig+'\n'+unsafe;x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertFalse(j.forecast_explanation_only(x))
        self.assertTrue(j._forecast_narrative('（山地は標高２００メートルを超える地域）','雪の予想'))
        self.assertFalse(j._forecast_narrative('山地の住宅が浸水した','雪の予想'))
        self.assertTrue(j._forecast_narrative('なお、交通機関の乱れなどが予想されますので、時間に余裕をもった行動を心がけてください。','防災事項'))
        self.assertFalse(j._forecast_narrative('交通機関が運休となった。','防災事項'))
    def test_historical_notice_requires_earlier_verified_identical_pair(self):
        from xml.etree import ElementTree as ET
        from hashlib import sha256
        from unittest.mock import patch
        import json,unicodedata
        notice='令和８年の地震後の暫定基準で運用しています。'
        office='金沢地方気象台'
        def pair(stamp,idx,changed=False):
            texts=[]
            for v in ('50','51'):
                q=forecast(v);r=j.roots(q)[0];c=j.child(r,'Control');h=j.child(r,'Head');b=j.child(r,'Body')
                ET.SubElement(c,'PublishingOffice').text=office;ET.SubElement(h,'ReportDateTime').text=stamp
                n=notice if not changed else notice+'新たな変更'
                if v=='50':j.child(j.child(b,'Comment'),'Text').text+='\n［お知らせ］\n'+n
                else:
                    m=ET.SubElement(b,'MeteorologicalInfos',{'type':'付加情報'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='お知らせ';ET.SubElement(mi,'Text').text=n
                texts.append(compact_xml(ET.tostring(r,encoding='unicode')))
            q['body']='\n'.join(texts);q['date']=stamp;q['source_url']=f'https://www.data.jma.go.jp/developer/xml/data/20261225080032_{idx}_VPFJ51_170000.xml';return q
        with tempfile.TemporaryDirectory() as d,patch.object(j,'_HISTORICAL_FORECAST_NOTES',{office:sha256(unicodedata.normalize('NFKC',notice).encode()).hexdigest()}):
            state=Path(d);qs=[pair('2026-12-25T16:00:00+09:00',1),pair('2026-12-25T17:00:00+09:00',2),pair('2026-12-25T18:00:00+09:00',3,True)]
            keys=[p.archive(state,q) for q in qs];db={k:{'row':{'feed':'jma_extra','url':q['source_url']},'state':'ready','body_key':k} for k,q in zip(keys,qs)}
            self.assertFalse(j.forecast_explanation_only(qs[1]))
            self.assertIsNone(j.forecast_threshold_notice(qs[2]))
            result=j.triage(state,db,p.body,now=D)
            self.assertEqual(result['forecast_explanation'],1)
            self.assertEqual([db[k]['state'] for k in keys],['ready','jma_routine','ready'])
            rec=json.loads((state/'jma_system_records'/(keys[1]+'.v'+str(j.PARSER_VERSION)+'.json')).read_text())
            self.assertEqual(rec['historical_notice_prior_body_key'],keys[0])
            self.assertEqual(p.body(state,keys[1]),qs[1])
    def test_future_table_and_bulletin_limit_language(self):
        from xml.etree import ElementTree as ET
        for v in ('50','51'):
            x=forecast(v,head='高潮にも十分注意が必要です。');r=j.roots(x)[0];b=j.child(r,'Body')
            tail='この情報は、「福岡県気象解説情報（強い寒気）」を引き継ぐものです。\n「福岡県気象解説情報（雪）」は、本号限りです。\n今後、注意報級または警報級の可能性を見込む場合は発表します。'
            if v=='50':
                t=j.child(j.child(b,'Comment'),'Text');t.text+='\n［雪の予想］\n西部の山地（標高５００メートル以上） ５センチ\n５センチ以上を予想する地域を記載しています。\n［補足事項］\n'+tail
            else:
                m=ET.SubElement(b,'MeteorologicalInfos',{'type':'付加情報'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='補足事項';t=ET.SubElement(mi,'Text');t.text=tail
            x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertTrue(j.forecast_explanation_only(x))
            t.text+='\n大雪警報を解除しました。';x['body']=compact_xml(ET.tostring(r,encoding='unicode'));self.assertFalse(j.forecast_explanation_only(x))
    def test_exact_paired_tide_closure_keeps_future_risk_not_actual_damage(self):
        from xml.sax.saxutils import escape
        def pair(changed=False,alternate=False):
            area='石川県';head=area+'の沿岸では、２８日頃にかけて潮位上昇による海岸や河口付近の低い土地への浸水や冠水のおそれがあります。';caution='海岸や河口付近の低い土地への浸水や冠水に注意してください。';end='今後発表する時系列情報に留意してください。\n石川県気象解説情報（高い潮位）はこれで終了します。';texts=[]
            if alternate:head=head.replace('２８日頃にかけて','２５日から２６日にかけて、');end='今後発表する時系列情報に留意してください。\nこれで、「石川県気象解説情報（高い潮位）」は終了します。'
            for v in ('50','51'):
                q=forecast(v);title='府県気象情報' if v=='50' else '府県気象解説情報';kind='同一現象用平文情報' if v=='50' else '気象解説情報';other=end+('住宅が浸水した。' if changed and v=='51' else '')
                if v=='50':b='<Comment><Text>［防災事項］\n'+escape(caution)+'\n\n［補足事項］\n'+escape(end)+'</Text></Comment>'
                else:b=''.join('<MeteorologicalInfos type="'+typ+'"><MeteorologicalInfo><Type>'+name+'</Type><Text>'+escape(txt)+'</Text></MeteorologicalInfo></MeteorologicalInfos>' for typ,name,txt in [('防災事項','防災事項',caution),('付加情報','補足事項',other)])
                raw=f'<Report><Control><Title>{title}</Title><PublishingOffice>金沢地方気象台</PublishingOffice><Status>通常</Status></Control><Head><ReportDateTime>{D}</ReportDateTime><InfoType>発表</InfoType><InfoKind>{kind}</InfoKind><Headline><Text>{head}</Text></Headline></Head><Body>{b}</Body></Report>';texts.append(compact_xml(raw))
            q['body']='\n'.join(texts);return q
        self.assertTrue(j.forecast_explanation_only(pair()));self.assertTrue(j.forecast_explanation_only(pair(alternate=True)));self.assertFalse(j.forecast_explanation_only(pair(True)));self.assertFalse(j.forecast_explanation_only(pair(True,True)))
        q=pair();q['body']=q['body'].split('\n名前表=')[0];self.assertFalse(j._tide_forecast_closure(q))
    def test_synoptic_comma_variants_and_future_caution_are_not_observations(self):
        self.assertTrue(j._forecast_narrative('低気圧が九州付近にあって東に進んでいます。','気象概況'))
        self.assertTrue(j._forecast_narrative('低気圧が前線を伴って、本州の南岸を東北東へ進んでいます。','気象概況'))
        self.assertFalse(j._forecast_narrative('低気圧が九州付近にあって暴風による被害が出ました。','気象概況'))
        self.assertTrue(j._forecast_narrative('また、交通機関の乱れなどが予想されますので時間に余裕をもった行動を心がけてください。','防災事項'))
        self.assertFalse(j._forecast_narrative('交通機関の運休が発生しました。','防災事項'))
        self.assertTrue(j._forecast_narrative('群馬県では、警報級の大雪となる可能性は低くなりました。','気象概況'))
        self.assertFalse(j._forecast_narrative('群馬県では、大雪警報を解除しました。','気象概況'))
    def test_qualitative_marine_context_separate_from_future_only_and_damage(self):
        from xml.etree import ElementTree as ET
        context='宮古島地方では、北の風が強く、沿岸の海域ではうねりを伴いしけています。'
        def paired(changed=False):
            parts=[]
            for v in ('50','51'):
                x=forecast(v);r=j.roots(x)[0];c,h,b=(j.child(r,k) for k in ('Control','Head','Body'));ET.SubElement(c,'PublishingOffice').text='宮古島地方気象台';ET.SubElement(h,'ReportDateTime').text=x['date'];j.child(j.child(h,'Headline'),'Text').text=context+'高波に注意してください。'
                extra=context+('漁船の被害が発生しました。' if changed and v=='51' else '')
                if v=='50':j.child(j.child(b,'Comment'),'Text').text+='\n［防災事項］\n'+extra
                else:
                    m=ET.SubElement(b,'MeteorologicalInfos',{'type':'防災事項'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='防災事項';ET.SubElement(mi,'Text').text=extra
                parts.append(compact_xml(ET.tostring(r,encoding='unicode')))
            x['body']='\n'.join(parts);x['source_url']='https://www.data.jma.go.jp/developer/xml/data/20261225080032_0_VPFJ51_473000.xml';return x
        q=paired();self.assertFalse(j.forecast_explanation_only(q));facts=j.qualitative_marine_forecast_context(q);self.assertIsNotNone(facts);self.assertEqual(facts[0]['kind'],'qualitative_marine_context');self.assertIsNone(j.qualitative_marine_forecast_context(paired(True)))
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);key=p.archive(state,q);db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}};stats=j.triage(state,db,p.body,now=D);self.assertEqual(stats['qualitative_marine_context'],1);self.assertEqual(db['a']['state'],'jma_system_tracked');self.assertEqual(p.body(state,key),q)

class AtmosphericContext(unittest.TestCase):
    def test_exact_paired_atmospheric_context_retains_observed_text_and_holds_warnings(self):
        from xml.etree import ElementTree as ET
        text='沖縄本島地方では、前線の影響で大気の状態が非常に不安定となっています。沖縄本島地方では、激しい雨の降っている所があります。'
        def pair(extra='',mismatch=False):
            parts=[]
            for v in ('50','51'):
                x=forecast(v);r=j.roots(x)[0];c,h,b=(j.child(r,k) for k in ('Control','Head','Body'))
                ET.SubElement(c,'PublishingOffice').text='沖縄気象台';ET.SubElement(h,'ReportDateTime').text=x['date']
                if v=='50':
                    j.child(j.child(b,'Comment'),'Text').text+='\n［防災事項］\n'+text+extra
                else:
                    m=ET.SubElement(b,'MeteorologicalInfos',{'type':'防災事項'});mi=ET.SubElement(m,'MeteorologicalInfo');ET.SubElement(mi,'Type').text='防災事項';ET.SubElement(mi,'Text').text=text.split('。')[0]+'。' if mismatch else text+extra
                parts.append(compact_xml(ET.tostring(r,encoding='unicode')))
            x['body']='\n'.join(parts);x['source_url']='https://www.data.jma.go.jp/developer/xml/data/20261225080032_0_VPFJ51_471000.xml';return x
        q=pair();facts=j.qualitative_atmospheric_forecast_context(q)
        self.assertFalse(j.forecast_explanation_only(q));self.assertEqual(len(facts),2);self.assertTrue(all(f['kind']=='qualitative_atmospheric_context' for f in facts))
        self.assertIsNone(j.qualitative_atmospheric_forecast_context(pair(extra='大雨警報を発表しました。')))
        self.assertIsNone(j.qualitative_atmospheric_forecast_context(pair(extra='住宅が浸水した。')))
        self.assertIsNone(j.qualitative_atmospheric_forecast_context(pair(extra='最大雨量３０ミリを観測しました。')))
        self.assertIsNone(j.qualitative_atmospheric_forecast_context(pair(mismatch=True)))
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);key=p.archive(state,q);db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}}
            stat=j.triage(state,db,p.body,now=D)
            self.assertEqual(stat['qualitative_atmospheric_context'],1);self.assertEqual(db['a']['state'],'jma_system_tracked');self.assertEqual(p.body(state,key),q)

class DatedPressureForecast(unittest.TestCase):
    def test_dated_hypothetical_formation_not_current_incident(self):
        text='２３日夜までに東海道沖に低気圧が発生して東北東へ進み、２４日はじめにかけて伊豆諸島付近を通過する見込みです。'
        self.assertTrue(j._forecast_narrative(text,'気象概況'))
        self.assertTrue(j._forecast_narrative('東京地方では警報級の大雪となる可能性は低くなりました。','気象概況'))
        self.assertFalse(j._forecast_narrative('東京地方では大雪警報を解除しました。','気象概況'))
        self.assertFalse(j._forecast_narrative(text.replace('２３日夜までに','すでに'),'気象概況'))
        self.assertFalse(j._forecast_narrative(text.replace('低気圧が','土砂災害が'),'気象概況'))
        self.assertFalse(j._forecast_narrative(text+'住宅の浸水が確認された。','気象概況'))
        self.assertFalse(j._forecast_narrative(text.replace('伊豆諸島付近を通過する','住宅で浸水が発生したため対応する'),'気象概況'))

class CompoundRiskLower(unittest.TestCase):
 def test_conditional_risk_end_is_not_a_reported_incident(self):
  self.assertTrue(j._forecast_narrative('宮古島地方では、落雷や竜巻などの激しい突風が発生するおそれはなくなり、警報級の大雨となる可能性は低くなりました。'))
  self.assertTrue(j._forecast_narrative('発達した雨雲は、宮古島地方の東海上に遠ざかっています。','気象概況'))
  self.assertTrue(j._forecast_narrative('これで「宮古島地方気象解説情報（大雨・落雷・突風）」を終了します。','補足事項'))
  self.assertFalse(j._forecast_narrative('宮古島地方では、竜巻が発生しました。'))
  self.assertFalse(j._forecast_narrative('発達した雨雲は、宮古島地方の東海上に遠ざかっています。住宅に被害が出ました。','気象概況'))

class SynopticFormedPressure(unittest.TestCase):
 def test_only_precise_low_pressure_movement_not_observed_impact(self):
  for here,there in [('で','へ'),('に','に')]:
   text=f'20日夜に対馬海峡{here}発生した低気圧が、21日にかけて九州北部地方{there}進む見込みです。'
   self.assertTrue(j._forecast_narrative(text,'気象概況'))
   self.assertFalse(j._forecast_narrative(text+'住家の被害が発生しました。','気象概況'))
  self.assertFalse(j._forecast_narrative('20日夜に対馬海峡で発生した事故が、21日にかけて九州北部地方へ進む見込みです。','気象概況'))

class SnowTopographyAndFront(unittest.TestCase):
 def test_precise_terrain_definition_and_synoptic_front(self):
  front='前線が南西諸島付近から日本の南にのび、前線上の低気圧が日本の南と南西諸島付近にあって、ともに東北東に進んでいます。'
  self.assertTrue(j._forecast_narrative(front,'気象概況'))
  self.assertFalse(j._forecast_narrative(front+'被害が発生しました。','気象概況'))
  self.assertTrue(j._forecast_narrative('※山地は標高500メートル以上の地域です。','雪の予想'))
  self.assertFalse(j._forecast_narrative('※山地は標高500メートル以上の地域です。','防災事項'))
  self.assertFalse(j._forecast_narrative('※山地は標高500メートル以上の地域です。住宅が倒壊しました。','雪の予想'))

class ExplicitSnowAndMarineWording(unittest.TestCase):
 def test_exact_wrapped_snow_and_advice(self):
  self.assertTrue(j._forecast_narrative('26日から山地、平地ともに\n大雪となるおそれがあります。','気象概況'))
  self.assertFalse(j._forecast_narrative('26日から山地、平地ともに\n大雪の被害が発生しました。','気象概況'))
  self.assertTrue(j._forecast_narrative('この情報は本号限りです。','補足事項'))
  self.assertTrue(j._forecast_narrative('交通機関などは積雪や路面凍結に対する備えが必要です。','防災事項'))
 def test_exact_marine_observation_separate_from_forecast(self):
  text='沖縄本島地方の沿岸の海域では、しけています。'
  self.assertFalse(j._forecast_narrative(text,'防災事項'))
  self.assertTrue(j._forecast_narrative(text,'防災事項',marine_office='沖縄気象台'))
  self.assertFalse(j._forecast_narrative(text+'船に被害が出ました。','防災事項',marine_office='沖縄気象台'))
