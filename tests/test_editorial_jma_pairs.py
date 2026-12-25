import json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
from jma_edition import compact_xml
import jma_pairs as jp
import production as p
DATE='2026-12-25T17:00:31+09:00'
def q(variant,serial='3',headline='大雪となる見込みです。',office='岡山地方気象台',eid='FJPHC260019'):
    code='VPFJ'+variant
    title='府県気象情報' if variant=='50' else '府県気象解説情報'
    kind='同一現象用平文情報' if variant=='50' else '気象解説情報'
    url=f'https://www.data.jma.go.jp/developer/xml/data/20261225080032_0_{code}_330000.xml'
    xml=f'<Report><Control><Title>{title}</Title><DateTime>2026-12-25T08:00:31Z</DateTime><Status>通常</Status><EditorialOffice>{office}</EditorialOffice><PublishingOffice>{office}</PublishingOffice></Control><Head><Title>岡山県気象解説情報（大雪）</Title><ReportDateTime>2026-12-25T17:00:00+09:00</ReportDateTime><TargetDateTime>2026-12-25T17:00:00+09:00</TargetDateTime><EventID>{eid}</EventID><Serial>{serial}</Serial><InfoType>発表</InfoType><InfoKind>{kind}</InfoKind><Headline><Text>{headline}</Text></Headline></Head><Body><Text>別形式の全情報{variant}</Text></Body></Report>'
    return {'id':variant,'feed':'jma_extra','source_url':url,'source_refs':[url],'rss_title':title,'body_kind':'official_xml','publisher':'気象庁','date':DATE,'body':compact_xml(xml)}
class Pairs(unittest.TestCase):
    def test_verified_same_issuance_retains_both_full_bodies(self):
        a,b=q('50'),q('51')
        self.assertEqual(jp.pair_key(a)[:2],jp.pair_key(b)[:2])
        for changed in (q('51',serial='4'),q('51',office='島根地方気象台'),q('51',headline='大雨となる見込みです。'),q('51',eid='FJPHC260020')):
            self.assertNotEqual(jp.pair_key(a)[:2],jp.pair_key(changed)[:2])
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);ka,kb=p.archive(state,a),p.archive(state,b)
            db={'x':{'state':'ready','body_key':ka,'row':{'feed':'jma_extra'}},'y':{'state':'ready','body_key':kb,'row':{'feed':'jma_extra'}}}
            stats=jp.pair_ready(state,db,p.body,p.archive);self.assertEqual(stats['pairs'],1)
            self.assertEqual(db['x']['body_key'],db['y']['body_key'])
            merged=p.body(state,db['x']['body_key'])
            self.assertIn(a['body'],merged['body']);self.assertIn(b['body'],merged['body'])
            self.assertEqual(merged['source_refs'],[a['source_url'],b['source_url']])
            self.assertEqual(p.body(state,ka),a);self.assertEqual(p.body(state,kb),b)
            self.assertEqual(jp.pair_ready(state,db,p.body,p.archive)['pairs'],0)
    def test_protected_answer_not_recombined(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);ka,kb=p.archive(state,q('50')),p.archive(state,q('51'))
            db={'x':{'state':'ready','body_key':ka,'row':{'feed':'jma_extra'},'raw_answer':{'proof':True}},'y':{'state':'ready','body_key':kb,'row':{'feed':'jma_extra'}}}
            self.assertEqual(jp.pair_ready(state,db,p.body,p.archive)['pairs'],0)
