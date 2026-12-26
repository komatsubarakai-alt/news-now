import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_system as j
import production as p
from jma_edition import compact_xml
D='2026-12-26T01:06:00+09:00'
def bulletin(code='1',kind='竜巻注意情報',status='発表',headtitle='新潟県気象防災速報（竜巻注意）',headline=None,info='発表',valid='2026-12-26T02:20:00+09:00',variant='50'):
 headline=headline or '上越は、竜巻などの激しい突風が発生しやすい気象状況になっています。空の様子に注意してください。雷や急な風の変化など積乱雲が近づく兆しがある場合には、頑丈な建物内に移動するなど、安全確保に努めてください。落雷、ひょう、急な強い雨にも注意してください。'
 xml=f'<Report><Control><Title>竜巻注意情報</Title><Status>通常</Status><PublishingOffice>気象庁</PublishingOffice></Control><Head><Title>{headtitle}</Title><InfoKind>竜巻注意情報</InfoKind><InfoType>{info}</InfoType><ReportDateTime>{D}</ReportDateTime><ValidDateTime>{valid}</ValidDateTime><Headline><Text>{headline}</Text><Information><Item><Kind><Name>{kind}</Name><Code>{code}</Code></Kind></Item></Information></Headline></Head><Body><Warning type="竜巻注意情報（一次細分区域等）"><Item><Kind><Name>{kind}</Name><Code>{code}</Code><Status>{status}</Status></Kind><Area><Name>上越</Name><Code>150030</Code></Area></Item></Warning></Body></Report>'
 return {'feed':'jma_extra','body_kind':'official_xml','publisher':'気象庁','rss_title':'竜巻注意情報','source_url':f'https://www.data.jma.go.jp/developer/xml/data/20261225160657_0_VPHW{variant}_150000.xml','date':D,'body':compact_xml(xml)}
class Tornado(unittest.TestCase):
 def test_nonwitnessed_risk_only(self):
  for variant in ('50','51'):
   a=bulletin(variant=variant);facts=j.tornado_risk_only(a);self.assertEqual(len(facts),1);self.assertEqual(facts[0]['status'],'発表');self.assertEqual(facts[0]['area_code'],'150030')
  for a in [bulletin(headtitle='新潟県気象防災速報（竜巻目撃）'),bulletin(code='2',kind='竜巻目撃情報'),bulletin(headline='上越では竜巻が発生したとみられます。'),bulletin(info='訂正'),bulletin(valid='2026-12-26T08:00:00+09:00'),bulletin(headline='上越は、竜巻などの激しい突風が発生しやすい気象状況になっています。被害が発生しました。')]:self.assertIsNone(j.tornado_risk_only(a))
 def test_machine_private_and_raw_preserved(self):
  with tempfile.TemporaryDirectory() as d:
   st=Path(d);q=bulletin();key=p.archive(st,q);db={'r':{'row':{'feed':'jma_extra'},'state':'ready','body_key':key,'first_seen_at':'original'}}
   stats=j.triage(st,db,p.body,now=D);self.assertEqual(stats['tornado_risk'],1);self.assertEqual(db['r']['state'],'jma_system_tracked');self.assertEqual(p.body(st,key),q);self.assertEqual(db['r']['first_seen_at'],'original');self.assertEqual(j.triage(st,db,p.body,now=D)['reduced'],0)
 def test_product_label_is_not_a_witness_without_actual_code(self):
  from xml.etree import ElementTree as ET
  for code,kind,ok in [('1','竜巻注意情報',True),('2','竜巻目撃情報',False)]:
   x=bulletin(variant='51',code=code,kind=kind);r=j.roots(x)[0];j.child(j.child(r,'Control'),'Title').text='竜巻注意情報（目撃情報付き）';x['rss_title']='竜巻注意情報（目撃情報付き）';x['body']=compact_xml(ET.tostring(r,encoding='unicode'))
   self.assertEqual(bool(j.tornado_risk_only(x)),ok)
