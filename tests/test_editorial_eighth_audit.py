import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import jma_system as j
from jma_edition import compact_xml
from test_editorial_fifth_audit import detail

def revision(info='発表',event='20261218214215',kind='震源要素更新のお知らせ'):
    title='顕著な地震の震源要素更新のお知らせ';stamp='2026-12-18T22:15:00+09:00'
    xml=f'<Report><Control><Title>{title}</Title><Status>通常</Status></Control><Head><Title>{title}</Title><ReportDateTime>{stamp}</ReportDateTime><InfoType>{info}</InfoType><InfoKind>{kind}</InfoKind><EventID>{event}</EventID></Head><Body><Earthquake><OriginTime>2026-12-18T21:42:00+09:00</OriginTime><Hypocenter><Area><Name>熊本県天草・芦北地方</Name><Code>743</Code></Area></Hypocenter><Magnitude type="Mj">2.5</Magnitude></Earthquake></Body></Report>'
    return dict(id='rev',feed='jma_eqvol',publisher='気象庁',rss_title=title,body_kind='official_xml',source_url='https://www.data.jma.go.jp/developer/xml/data/20261218131503_0_VXSE61_270000.xml',date=stamp,body=compact_xml(xml),case_candidates=[])

class EighthAudit(unittest.TestCase):
    def test_revision_is_same_event_candidate_not_independent_quake(self):
        q=revision()
        self.assertEqual(j.earthquake_revision_fact(q)['magnitude'],'2.5')
        self.assertEqual(j.earthquake_identity(q),'20261218214215')
        self.assertIsNone(j.earthquake_fact(q))
        self.assertIsNone(j.earthquake_revision_fact(revision(info='訂正')))
        self.assertIsNone(j.earthquake_revision_fact(revision(kind='別情報')))
        ask=Mock(side_effect=AssertionError('paid'))
        self.assertEqual(p.compare_full(revision(event='20261218214216'),detail(),ask)['same_event'],'no')
        ask.assert_not_called()
    def test_explicit_end_announcement_comparison_instruction(self):
        a=revision(); a['rss_title']='後発地震注意情報';a['id']='a'
        b=detail();b['id']='b'
        ask=Mock(return_value={'same_event':'unknown','relation':'unknown','earlier_id':'','later_id':'','evidence_a':[],'evidence_b':[]})
        p.compare_full(a,b,ask)
        self.assertIn('終了予定発表は新しい事実なのでchanged',ask.call_args.args[0]['instructions'])
        self.assertIn('先行と後続IDを必ず両方入力',ask.call_args.args[0]['instructions'])
    def test_absent_originals_never_changed(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(p.repair_aftershock_audit(Path(d),{},[],[],{},p.datetime.now(p.timezone.utc)),0)

if __name__=='__main__':unittest.main()
