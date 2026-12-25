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
    def test_archives_without_ai(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);q=forecast();key=p.archive(state,q)
            db={'a':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key}}
            r=j.triage(state,db,p.body,now=D)
            self.assertEqual(r['forecast_explanation'],1)
            self.assertEqual(db['a']['state'],'jma_routine')
            self.assertEqual(p.body(state,key),q)
