import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import pending_peer as pp
from test_editorial_dec28_third_audit import ThirdAuditTest

class SeventhAuditTest(unittest.TestCase):
 def test_nonadjacent_investigation_and_full_restoration(self):
  m=ThirdAuditTest();a=m.report('a',16,'二',10,30);b=m.report('b',16,'四',1,0,'第三報からの更新情報はありません。')
  # Match report chronology with explicit morning/afternoon and same occurrence.
  a['body']=a['body'].replace('午後10時30','午前10時30');b['source_url']=b['source_url'].replace('_01_','_03_')
  b['body']=b['body'].replace('原因 調査中','原因 調査中 なお、不正アクセスの形跡やサイバー攻撃を示す事象は確認されておりません')
  r=m.report('r',16,'六',3,58);r['source_url']=r['source_url'].replace('_01_','_07_');r['body']=r['body'].replace('【第六報】','【お詫び/復旧】').replace('午前10時34分から継続中','午前10時34分から2026年11月16日午後3時58分まで')+' 完全復旧し、現在サービスが正常にご利用いただけることを確認しました。'
  for doc in (a,b,r):doc.update(rss_title="携帯電話サービスの情報",date="2026-11-16T00:00:00+09:00")
  for older,newer in ((a,b),(a,r),(b,r)):
   for x,y in ((older,newer),(newer,older)):
    proof=m.pr(x,y);v=pp.docomo_verified_pair(x,y,proof)
    self.assertEqual((v['same_event'],v['relation'],v['earlier_id'],v['later_id']),('yes','changed',older['id'],newer['id']))
    self.assertTrue(p.c.accept_pair(v,x,y,proof))
    self.assertEqual(p.compare_full(y,x,lambda _:self.fail('proved official chain must not use AI'))['relation'],'changed')
  other=m.report('other',15,'三',3,30)
  self.assertIsNone(pp.docomo_verified_pair(other,r,m.pr(other,r)))
 def test_numbered_weather_observation_not_unchanged_or_outside(self):
  q={'feed':'jma_extra','body_kind':'official_xml','body':'釧路・根室地方気象解説情報（暴風雪・高波・大雪）。雪の実況 ２４時間降雪量 羅臼４２センチ。猛ふぶき、波浪に警戒。第２号」を引き継ぐ。'}
  ans={'category':'未確定','route':'unresolved'}
  fixed=p._audit_route_guard(q,{'fact_basis':'prior_report'},ans)
  self.assertEqual((fixed['category'],fixed['route'],fixed['progress']),('災害','unresolved','unknown'))
  self.assertEqual(p._audit_route_guard(dict(q,body=q['body'].replace('雪の実況','雪の予想')),{},ans),ans)
  self.assertEqual(p._audit_route_guard(dict(q,feed='prtimes'),{},ans),ans)
  allowed={'category':'災害','route':'continuation_candidate','progress':'changed'}
  self.assertEqual(p._audit_route_guard(q,{},allowed),allowed)
if __name__=='__main__':unittest.main()
