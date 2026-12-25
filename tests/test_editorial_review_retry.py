import copy
import sys,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
from review_retry import prepare_review_retries,mark_review,retry_payload
NOW=datetime(2026,12,25,12,tzinfo=timezone.utc)
URL='https://example.test/report'
OLD='https://example.test/old'
Q={'source_url':URL,'rss_title':'試験道路の通行止め解除について','date':'2026-12-25T11:00:00+00:00','body':'試験道路の交通規制解除が確認されました。','case_candidates':[]}
PRIOR={'source_url':OLD,'rss_title':'試験道路の通行止めについて','date':'2026-12-24T11:00:00+00:00','body':'試験道路で交通規制を実施しています。','case_candidates':[]}
A={'route':'continuation_candidate','case_id':'','category':'インフラ・地域'}
def event(verified='p',held=False):
 return {'event_id':'e','event_name':'試験道路の通行止めについて','publication_status':'held' if held else 'published',
         'articles':[{'url':OLD,'title':PRIOR['rss_title'],'published':PRIOR['date'],'verified_body_key':verified}]}
def item(reason='prior_case_missing',**kw):
 return {'state':'review','reason':reason,'first_seen_at':'2026-12-25T10:00:00+00:00','body_key':'q',
         'answer':A.copy(),'raw_answer':{'a':1},**kw}
class Retry(unittest.TestCase):
 def setUp(self):
  self.db={'a':item(),'b':item()};self.bodies={'q':Q,'p':PRIOR};self.events=[];self.outbox={}
 def load(self,key): return self.bodies.get(key)
 def check(self,now=NOW,policy='v1',cap=24):
  return prepare_review_retries(self.db,self.events,self.outbox,body_loader=self.load,now=now,policy_revision=policy,max_bodies=cap)
 def hold(self,reason='prior_case_missing',when=NOW,policy='v1'):
  mark_review(list(self.db.values()),Q,self.db,self.events,self.outbox,body_loader=self.load,now=when,policy_revision=policy,reason=reason)
 def test_prior_new_verified_case_tracking_only_grouped_no_repeat(self):
  self.assertEqual(self.check()['baselined'],1)
  self.assertEqual(self.check(NOW+timedelta(hours=50))['scheduled'],0)
  self.events.append(event())
  r=self.check();self.assertEqual((r['scheduled'],r['tracking_only']),(1,1))
  self.assertTrue(all(v['state']=='classified' for v in self.db.values()))
  self.assertTrue(all(v['first_seen_at']=='2026-12-25T10:00:00+00:00' for v in self.db.values()))
  self.assertTrue(all(v['raw_answer']=={'a':1} for v in self.db.values()))
  self.hold('tracking_uncertain')
  self.assertEqual(self.check(NOW+timedelta(hours=100))['scheduled'],0)
 def test_prior_body_arrival_triggers(self):
  self.events.append(event());del self.bodies['p']
  self.hold('prior_verified_body_missing')
  self.assertEqual(self.check()['scheduled'],0)
  self.bodies['p']=PRIOR
  self.assertEqual(self.check()['scheduled'],1)
 def test_policy_change_reclassifies_and_preserves(self):
  self.hold('unresolved')
  self.assertEqual(self.check(policy='v2')['reclassified'],1)
  self.assertEqual(self.db['a']['state'],'ready')
  h=self.db['a']['review_retry']['history'][0]
  self.assertEqual(h['raw_answer'],{'a':1});self.assertEqual(h['answer'],A);self.assertEqual(h['reason'],'unresolved')
  q=retry_payload(Q,[event()]);self.assertEqual(q['body'],Q['body']);self.assertEqual(q['case_candidates'][0]['id'],'e')
 def test_transient_bounded_and_backoff(self):
  self.hold('retry_format')
  self.assertEqual(self.check(NOW+timedelta(minutes=59))['scheduled'],0)
  t=NOW+timedelta(hours=1);self.assertEqual(self.check(t)['scheduled'],1);self.hold('retry_format',t)
  t+=timedelta(hours=4);self.assertEqual(self.check(t)['scheduled'],1);self.hold('retry_format',t)
  t+=timedelta(hours=24);self.assertEqual(self.check(t)['scheduled'],1);self.hold('retry_format',t)
  self.assertEqual(self.check(t+timedelta(days=10))['scheduled'],0)
 def test_existing_hold_retry_only_if_real_prior_now_available(self):
  self.events=[event()]
  self.assertEqual(self.check()['scheduled'],1)
 def test_correction_preserved_and_protected_after_policy_change(self):
  self.db['a']['editorial_correction']='audit-1';self.events=[event()]
  before=copy.deepcopy(self.db)
  self.assertEqual(self.check(policy='new')['protected'],1)
  self.assertEqual(self.db,before)
 def test_peer_accepted_triggers_and_temporary_state_does_not(self):
  for v in self.db.values():v['prior_body_keys']=['p']
  self.hold('peer_prior_unresolved')
  self.db['peer']={'body_key':'p','state':'ready'}
  self.assertEqual(self.check()['scheduled'],0)
  self.db['peer']['state']='accepted';self.db['peer']['event_id']='e'
  self.assertEqual(self.check()['scheduled'],1)
 def test_new_verified_pending_peer_discovery(self):
  self.bodies['q']=Q|{'body_kind':'html'};self.bodies['p']=PRIOR|{'body_kind':'html'}
  self.assertEqual(self.check()['baselined'],1)
  self.db['peer']={'body_key':'p','state':'ready'}
  self.assertEqual(self.check()['scheduled'],1)
  mark_review([self.db['a'],self.db['b']],self.bodies['q'],self.db,self.events,self.outbox,body_loader=self.load,now=NOW,policy_revision='v1',reason='peer_prior_unresolved')
  for state in ('classified','review','excluded'):
   self.db['peer']['state']=state;self.db['peer']['reason']='other'
   self.assertEqual(self.check(NOW+timedelta(hours=100))['scheduled'],0)
 def test_legacy_review_can_consider_existing_pending_peer_once(self):
  self.bodies['q']=Q|{'body_kind':'html'};self.bodies['p']=PRIOR|{'body_kind':'html'}
  self.db['peer']={'body_key':'p','state':'ready'}
  self.assertEqual(self.check()['scheduled'],1)
  mark_review([self.db['a'],self.db['b']],self.bodies['q'],self.db,self.events,self.outbox,body_loader=self.load,now=NOW,policy_revision='v1',reason='peer_prior_unresolved')
  self.assertEqual(self.check(NOW+timedelta(hours=100))['scheduled'],0)
 def test_unverified_case_does_not_trigger(self):
  self.assertEqual(self.check()['baselined'],1)
  self.events=[event('unknown')]
  self.assertEqual(self.check()['scheduled'],0)
 def test_bound_keeps_eligible_for_later(self):
  self.events=[event()]
  self.assertEqual(self.check(cap=0)['deferred'],1)
  self.assertEqual(self.check()['scheduled'],1)
 def test_terminal_alias_cannot_be_resurrected(self):
  self.db['b']['state']='accepted';self.events=[event()]
  self.assertEqual(self.check()['protected'],1)
if __name__=='__main__':unittest.main()
