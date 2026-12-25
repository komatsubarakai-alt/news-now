import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c
from pending_peer import PendingPeers

def src(i):
 return dict(id=str(i),source_url=f'https://example.test/{i}',date='2026-12-23T00:00:00+09:00',rss_title=f'架空の制度 {i} の意見募集について',body=f'案件番号 {i} について異なる制度の意見募集を開始しています。',feed='test',publisher='test',body_kind='publisher_article_body',case_candidates=[])

class Tests(unittest.TestCase):
 def test_normalize(self):
  a,b=src(1),src(2);pr={q['id']:c.proof_candidates(q) for q in (a,b)};e1,e2=(next(iter(pr[q['id']])) for q in (a,b))
  raw={'same_event':'no','relation':'different','earlier_id':a['id'],'later_id':b['id'],'evidence_a':[e1],'evidence_b':[e2]}
  self.assertFalse(c.accept_pair(raw,a,b,pr));self.assertEqual(c.normalize_negative_pair(raw,a,b,pr),raw|{'earlier_id':'','later_id':''});self.assertEqual(raw['earlier_id'],a['id'])
  for change in ({'earlier_id':'bogus'},{'evidence_a':['bad']},{'evidence_a':[]},{'relation':'changed'},{'same_event':'unknown'},{'same_event':'yes'}): self.assertIsNone(c.normalize_negative_pair(raw|change,a,b,pr))
 def test_actual_shape_replay_without_ai(self):
  with tempfile.TemporaryDirectory() as d:
   state=Path(d);db={};bodies=[]
   for i in range(3):
    q=src(i+1);k=p.archive(state,q);bodies.append((k,dict(q,id='peer_'+k)))
    db[k]={'state':'review','body_key':k,'reason':'retry_format','format_error':'pair_format_or_evidence_invalid','answer':{'route':'new_candidate'},'raw_answer':{'relation':'first_report'},'first_seen_at':'original'}
   (k,a),(l,b),(_,untouched)=sorted(bodies)
   pr={q['id']:c.proof_candidates(q) for q in (a,b)};raw={'same_event':'no','relation':'different','earlier_id':a['id'],'later_id':b['id'],'evidence_a':[next(iter(pr[a['id']]))],'evidence_b':[next(iter(pr[b['id']]))]}
   audit=state/'ai_audit'/'51789225123-1';audit.mkdir(parents=True)
   for n in (2,4,7,9,11,13,15,17,20):
    record={'run_id':'51789225123','attempt':'1','stage':'comparison','sequence':n,'request':{'instructions':c.PAIR_PROMPT,'input':json.dumps([q|{'evidence_candidates':pr[q['id']]} for q in (a,b)])},'response':{'status':'completed','output':[{'content':[{'type':'output_text','text':json.dumps(raw)}]}]}}
    (audit/f'{n:04d}-test.json').write_text(json.dumps(record))
   before=copy.deepcopy(db);peers=PendingPeers(state,db,p.body,p.compare_full,lambda _:self.fail('unexpected provider'))
   self.assertEqual(peers.repair_audited_negatives(),{'pairs':1,'responses':9,'requeued':2})
   self.assertEqual(db[k]['raw_answer'],before[k]['raw_answer']);self.assertEqual(db[k]['first_seen_at'],'original');self.assertEqual(db[k]['state'],'classified');self.assertEqual(db[l]['state'],'classified');self.assertEqual(db[untouched['id'][5:]],before[untouched['id'][5:]])
   self.assertEqual(peers._compare(k,l)['same_event'],'no'); self.assertEqual(peers.repair_audited_negatives(),{'pairs':0,'requeued':0})
   self.assertEqual(json.loads((audit/'0002-test.json').read_text())['response']['output'][0]['content'][0]['text'],json.dumps(raw))
if __name__=='__main__':unittest.main()
