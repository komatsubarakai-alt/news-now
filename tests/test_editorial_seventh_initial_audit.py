import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c

class SeventhInitialAudit(unittest.TestCase):
 def test_mixed_warning_schema_has_no_first_report(self):
  q={'id':'r','case_candidates':[],'body':'', 'feed':'jma_extra'}
  hint=[{'kind':'暴風警報','status':'解除'},{'kind':'波浪警報','status':'発表'}]
  raw={'fact_basis':'actual_change','category':'災害','relation':'unknown','case_id':'','evidence_ids':[],'reason':'混在'}
  def ask(args):
   prop=args['text']['format']['schema']['properties']['r']['properties']['relation']
   self.assertEqual(prop['enum'],['prior_changed','unknown'])
   return {'r':raw}
  with patch.object(p,'warning_change_hint',return_value=hint),patch.object(p,'warning_facts',return_value=([{'status':'解除'}],'ai')),patch.object(p,'earthquake_identity',return_value=None),patch.object(c,'proof_candidates',return_value={}):
   p.classify(q,ask)
 def test_concrete_municipal_report_never_auto_excluded(self):
  q={'id':'r','case_candidates':[],'body':'市民の方から寄せられています。水道部を名乗って電話があった。','feed':'ebetsu_city'}
  raw={'fact_basis':'other_non_event','category':'対象外','relation':'not_applicable','case_id':'','evidence_ids':[],'reason':'注意喚起'}
  with patch.object(p,'warning_change_hint',return_value=None),patch.object(p,'earthquake_identity',return_value=None),patch.object(c,'proof_candidates',return_value={}):
   old,norm=p.classify(q,lambda _: {'r':raw})
   self.assertEqual(old,raw);self.assertEqual(norm['route'],'unresolved');self.assertEqual(norm['category'],'事件・事故')
 def test_exact_repair_preserves_prior_raw(self):
  key='c11a3436a5969feeb2d6f569c34eaaf9485ea96d1d1603e9579389c3dc6a3122'
  q={'id':'r','case_candidates':[],'body':'古い注意喚起','feed':'kddi_important','source_url':'test','date':'2021','rss_title':'test'}
  raw={'fact_basis':'prior_report','category':'企業・組織','relation':'prior_context','case_id':''}
  db={'x':{'state':'review','body_key':key,'raw_answer':copy.deepcopy(raw),'answer':{'route':'unresolved'}}}
  with patch.object(p,'body',side_effect=lambda _,k:q if k==key else None),patch.object(p,'payload_id',return_value=key),patch.object(p,'_exact_audit',side_effect=lambda _,n,*args,**kwargs:(q,{'r':raw}) if n==2 else None):
   self.assertEqual(p.repair_seventh_initial_route_audit(None,db,datetime.now(timezone.utc),'new'),1)
   self.assertEqual(db['x']['state'],'excluded');self.assertEqual(db['x']['raw_answer'],raw)
   self.assertEqual(p.repair_seventh_initial_route_audit(None,db,datetime.now(timezone.utc),'new'),0)

 def test_verified_tracking_audit_saves_private_outbox_before_public(self):
  state=Path('private');db={'r':{'state':'accepted'}};outbox={'e':{'status':'prepared'}};events=[{'event_id':'e','next_watch':'corrected'}];public=copy.deepcopy(events)
  order=[]
  with patch.object(p,'atomic_save',side_effect=lambda file,value:order.append((str(file),copy.deepcopy(value)))):
   p.persist_verified_tracking_audit(state,db,outbox,events,public,lambda:order.append(('persist',None)),True)
  self.assertEqual(order,[('private/queue.json',db),('private/publication_outbox.json',outbox),('persist',None),('events.json',events),('public_events.json',public)])
  order=[]
  with patch.object(p,'atomic_save',side_effect=lambda file,value:order.append(str(file))):
   p.persist_verified_tracking_audit(state,db,outbox,events,public,lambda:order.append('persist'),False)
  self.assertEqual(order,['private/queue.json','private/publication_outbox.json','persist'])
 def test_existing_prepared_audit_replays_after_public_write_interruption(self):
  before={'event_id':'e','next_watch':'old'};after={'event_id':'e','next_watch':'corrected'}
  events=[copy.deepcopy(before)];public=[copy.deepcopy(before)];outbox={'e':{'base_digest':p._hash(before),'event':after,'status':'prepared'}}
  with patch.object(p,'publication_issues',return_value=[]):
   self.assertEqual(p.apply_outbox(events,public,outbox),1)
   self.assertEqual(events,[after]);self.assertEqual(public,[after]);self.assertEqual(p.apply_outbox(events,public,outbox),0)
   self.assertEqual(outbox['e']['status'],'confirmed')
