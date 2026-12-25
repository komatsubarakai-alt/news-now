import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
from pending_peer import PendingPeers
from classifier_v4 import proof_candidates
from ai_cost_control import BudgetExceeded

A={"route":"new_candidate","case_id":"","category":"インフラ・地域","link":"none","progress":"new_event"}
def q(key,day,title="架空市の水道障害と復旧のお知らせ"):
    return dict(id=key,source_url="https://example.test/"+key,date=f"2026-12-{day:02d}T12:00:00+09:00",rss_title=title,
                body="架空市の設備で断水が確認されました。正式発表によると調査のため午後に現場を確認します。",
                feed="test",publisher="test",body_kind="publisher_article_body",case_candidates=[])
def row(key,body):
    return {"body_key":key,"state":"ready","row":{"date":body["date"]},"first_seen_at":"now"}
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        # Reverse lexical and chronological ordering deliberately.
        self.bodies={"z":q("z",20),"a":q("a",21)}
        self.db={k:row(k,v) for k,v in self.bodies.items()}
        self.calls=[];self.persisted=[];self.verdict="changed"
        self.peers=self.make()
    def make(self):
        return PendingPeers(self.state,self.db,lambda _,k:self.bodies[k],
            self.compare,None,persist=lambda:self.persisted.append(1))
    def compare(self,q,old,_):
        self.calls.append((old["id"],q["id"]))
        if self.verdict=="budget":raise BudgetExceeded("limit")
        if self.verdict in ("different","unknown"):
            return dict(same_event="no" if self.verdict=="different" else "unknown",relation=self.verdict,
                        earlier_id="",later_id="",evidence_a=[],evidence_b=[])
        self.assertIn("断水",old["body"]);self.assertIn("断水",q["body"])
        earlier,later=sorted((q,old),key=lambda x:x["date"])
        return dict(same_event="yes",relation=self.verdict,earlier_id=earlier["id"],later_id=later["id"],
                    evidence_a=[next(iter(proof_candidates(old)))],evidence_b=[next(iter(proof_candidates(q)))])
    def test_changed(self):
        self.assertEqual([x[0] for x in sorted(self.db.items(),key=self.peers.order_key)],["z","a"])
        self.assertEqual(self.peers.resolve("a",A)["reason"],"peer_prior_unresolved")
        p=self.peers.resolve("z",A);self.assertEqual(p["reason"],"");self.assertEqual(p["answer"],A)
        self.db["z"].update(state="accepted",event_id="event1")
        p=self.make().resolve("a",A)
        self.assertEqual(p["required_event_id"],"event1")
        self.assertEqual(p["answer"]["route"],"continuation_candidate")
        self.assertEqual(p["prior_body_keys"],["z"])
        self.assertEqual(A["route"],"new_candidate")
        self.assertEqual(len(self.calls),1);self.assertEqual(len(self.persisted),1)
        raw=json.loads(next((self.state/"peer_comparisons").glob("*.json")).read_text())["verdict"]
        self.assertEqual(raw["earlier_id"],"peer_z")
    def test_later_already_accepted(self):
        self.db["a"].update(state="accepted",event_id="later")
        self.assertEqual(self.peers.resolve("z",A)["reason"],"peer_later_already_published")
    def test_unrelated(self):
        self.verdict="different"
        self.assertEqual(self.peers.resolve("a",A)["answer"],A)
        self.assertEqual(self.peers.resolve("z",A)["reason"],"")
        self.assertEqual(len(self.calls),1)
    def test_ambiguous(self):
        self.verdict="unknown"
        for k in self.db:
            self.assertEqual(self.peers.resolve(k,A)["reason"],"peer_identity_or_order_unknown")
        self.assertEqual(len(self.calls),1)
    def test_budget(self):
        self.verdict="budget"
        with self.assertRaises(BudgetExceeded):self.peers.resolve("a",A)
        self.assertFalse((self.state/"peer_comparisons").exists())
        self.verdict="changed"
        self.assertEqual(self.make().resolve("a",A)["reason"],"peer_prior_unresolved")
        self.assertEqual(len(self.calls),2)
    def test_all_plausible(self):
        self.verdict="different"
        for i in range(10):
            key="x"+str(i);self.bodies[key]=q(key,21);self.db[key]=row(key,self.bodies[key])
        self.assertEqual(self.peers.resolve("a",A)["reason"],"")
        self.assertEqual(len(self.calls),11)
    def test_cache_invalidated_when_body_changes(self):
        self.verdict="different"
        self.peers.resolve("a",A)
        self.bodies["z"]["body"]+="なお復旧日時の情報が別に追加されました。"
        self.make().resolve("a",A)
        self.assertEqual(len(self.calls),2)
if __name__=="__main__":unittest.main()
