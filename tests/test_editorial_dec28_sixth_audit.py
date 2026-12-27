import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import pending_peer as pp
from test_editorial_dec28_third_audit import ThirdAuditTest

class SixthAuditTest(unittest.TestCase):
 def initial(self):
  return {'id':'first','feed':'docomo_network','publisher':'NTTドコモ','body_kind':'publisher_article_body','source_url':'https://www.docomo.ne.jp/info/network/kanto/pages/261116_00_m.html','date':'2026-11-16T00:00:00+09:00','rss_title':'【障害発生】携帯電話サービスについて','body':'【障害発生】携帯電話サービス（音声通話・データ通信・SMS）について。影響の詳細につきましては、確認がとれ次第。１．発生日時 2026年11月16日 ※発生時刻は確認中 ２．影響エリア 全国 ３．対象サービスと影響 携帯電話サービスの影響は確認中。'}
 def recovery(self):
  q=ThirdAuditTest().report('last',16,'三',3,58, guidance='再起動、機内モード');q.update(publisher='NTTドコモ',date='2026-11-16T00:00:00+09:00',rss_title='【お詫び/復旧】携帯電話サービスについて',source_url='https://www.docomo.ne.jp/info/network/kanto/pages/261116_07_m.html')
  q['body']=q['body'].replace('【第三報】','【お詫び/復旧】').replace('午前10時34分から継続中','午前10時34分から2026年11月16日午後3時58分まで')+' ドコモ回線利用MVNOには影響ございません。完全復旧し、現在サービスが正常にご利用いただけることを確認しました。'
  return q
 def test_same_chain_first_uncertain_later_confirmed(self):
  a,b=self.initial(),self.recovery();pr={v['id']:p.c.proof_candidates(v) for v in (a,b)}
  self.assertTrue(pp._docomo_initial_chain(a,b))
  for first,second in ((a,b),(b,a)):
   v=pp.docomo_verified_pair(first,second,pr);self.assertEqual((v['same_event'],v['relation'],v['earlier_id'],v['later_id']),('yes','changed','first','last'))
   self.assertTrue(p.c.accept_pair(v,first,second,pr))
   refs=v['evidence_b' if first==a else 'evidence_a']; self.assertTrue(any('完全復旧' in pr['last'][k] for k in refs))
  self.assertEqual(p.compare_full(b,a,lambda _:self.fail('No AI for proved chain'))['relation'],'changed')
  self.assertFalse(pp._docomo_initial_chain(a,dict(b,source_url=b['source_url'].replace('261116','261117'))))
  self.assertFalse(pp._docomo_initial_chain(a,dict(b,body=b['body']+' 別の障害')))
  self.assertFalse(pp._docomo_initial_chain(a,dict(b,source_url=b['source_url'].replace('www.docomo.ne.jp','other.jp'))))
 def test_nonadjacent_customer_guidance_changed(self):
  m=ThirdAuditTest();a=m.report('a',11,'七',4,30,guidance='ネットワーク設定において4Gを選択、再起動か機内モード');b=m.report('b',11,'十一',8,15,'第十報からの更新情報はありません。',guidance='携帯電話の再起動または機内モードのON/OFF')
  for q in (a,b):q['rss_title']='携帯電話サービスについて'
  pr={q['id']:p.c.proof_candidates(q) for q in (a,b)}
  v=pp.docomo_verified_pair(a,b,pr);self.assertEqual(v['relation'],'changed')
  self.assertTrue(p.c.accept_pair(v,a,b,pr))
 def test_do_not_publish_old_first_as_current_when_recovery_saved(self):
  a,b=self.initial(),self.recovery()
  with tempfile.TemporaryDirectory() as td:
   state=Path(td);self.assertFalse(p.known_docomo_restoration(a,state));k=p.archive(state,b);p.atomic_save(state/'queue.json',{'b':{'body_key':k,'state':'ready','row':{'feed':'docomo_network','title':b['rss_title']}}})
   self.assertTrue(p.known_docomo_restoration(a,state))
   self.assertEqual(p.update_candidate(a,{'route':'new_candidate'},[],state,lambda _:self.fail('No stale report'),None),(None,'docomo_known_restoration_reconcile'))
if __name__=='__main__':unittest.main()
