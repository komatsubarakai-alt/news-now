import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
from pending_peer import PendingPeers, _candidate, _egov_pair_hint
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
    def test_verified_egov_different_subjects_do_not_call_ai(self):
        def egov(key,case,subject,feed="egov_list"):
            a=q(key,23,subject+"の一部を改正する省令案に関する御意見の募集について")
            a.update(feed=feed,source_url=f"https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCMMSTDETAIL&id={case}&Mode=0",
                body=f"案件番号 {case} 定めようとする命令などの題名 {subject}の一部を改正する省令 根拠法令条項 架空法 行政手続法に基づく手続か")
            return a
        a=egov("a","123456789","架空市の水道設備基準法")
        b=egov("b","987654321","海洋養殖事業者保護法")
        self.assertIs(_egov_pair_hint(a,b),False)
        self.assertFalse(_candidate(a,b))
        self.bodies={"a":a,"b":b};self.db={k:row(k,v) for k,v in self.bodies.items()}
        self.assertEqual(self.make().resolve("a",A)["reason"],"")
        self.assertEqual(self.calls,[])
        same=egov("c","123456789","異なる表現の資料",feed="egov_result")
        self.assertTrue(_candidate(a,same))
        related=egov("d","987654321","架空市の水道設備基準法")
        self.assertIsNone(_egov_pair_hint(a,related))
        self.assertTrue(_candidate(a,related))
        missing=dict(b,body="案件番号 987654321 行政手続法に基づく手続か")
        self.assertIsNone(_egov_pair_hint(a,missing))
        multi=dict(b,body=b["body"]+" 関連案件番号 123456789")
        self.assertIsNone(_egov_pair_hint(a,multi))
        forged=dict(b,source_url="https://example.test/fake?id=987654321")
        self.assertIsNone(_egov_pair_hint(a,forged))
        self.assertIsNone(_egov_pair_hint(a,dict(b,feed="unrelated")))
        self.assertTrue(_candidate(a,dict(b,source_refs=["x"],source_url=a["source_url"])))
    def test_egov_result_verified_quoted_subject(self):
        title='「情報通信技術の進展等に対応するための刑事訴訟法等の一部を改正する法律の施行に伴う関係政令の整備及び経過措置に関する政令案」に関する意見募集の結果について'
        def result(case,t):
            x=q(case,23,t)
            x.update(feed='egov_result',source_url=f'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id={case}',body=t+f' facebook カテゴリー 刑事 案件番号 {case} 行政手続法に基づく手続か')
            return x
        a=result('300090078',title)
        earlier=result('300090077',title)
        b=result('195260077','「廃棄物の処理及び清掃に関する法律施行規則の一部を改正する省令案」に対する御意見の募集の結果について')
        self.assertIs(_egov_pair_hint(a,b),False)
        self.assertFalse(_candidate(a,b))
        self.assertIsNone(_egov_pair_hint(a,earlier))
        self.assertTrue(_candidate(a,earlier))
        self.assertIsNone(_egov_pair_hint(dict(a,body='別の内容 '+a['body']),b))
        self.assertIsNone(_egov_pair_hint(dict(a,body=a['body']+' 関連案件番号 300090077'),b))
    def test_deboilerplate_on_existing_official_cases_never_prunes_same_subject(self):
        from production import compare_full
        from unittest.mock import Mock
        def off(key,num,subject):
            x=q(key,23)
            x.update(feed='egov_result',source_url=f'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id={num}&Mode=1',
                body=f'案件番号 {num} 定めようとする命令などの題名 {subject} 根拠法令条項 架空法',rss_title=subject)
            return x
        a=off('a','123456789','厚生労働大臣が指定する特殊材料製品の一部を改正する件')
        b=off('b','987654321','厚生労働大臣が定める給与評価基準の一部改正')
        self.assertIs(_egov_pair_hint(a,b),False)
        ask=Mock(side_effect=AssertionError('paid'))
        self.assertEqual(compare_full(a,b,ask)['same_event'],'no');ask.assert_not_called()
        similar=off('c','987654320','厚生労働大臣が指定する特殊材料製品の一部改正')
        self.assertIsNone(_egov_pair_hint(a,similar))
        self.assertIs(_egov_pair_hint(a,dict(b,source_url=a['source_url'],body=a['body'])),True)
        self.assertIsNone(_egov_pair_hint(a,dict(b,body=b['body']+' 関連案件番号 123456789')))
    def test_official_distinct_categories_with_missing_legal_names_and_references(self):
        def off(case,cat,law,subject,extra='',named=True):
            x=q(case,23,subject)
            x.update(feed='egov_list',body_kind='publisher_article_body',rss_title=subject,source_url=f'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCMMSTDETAIL&id={case}&Mode=0',body=subject+f' カテゴリー {cat} 案件番号 {case} 定めようとする命令などの題名 '+(subject if named else '－')+f' 根拠法令条項 {law} 行政手続法に基づく手続か 行政手続法に基づく手続 '+extra)
            return x
        a=off('495260212','厚生','医療法（昭和23年法律第205号）第6条','医療法施行規則の一部を改正する省令案に関する意見募集について')
        b=off('495260316','労働','職業能力開発促進法（昭和44年法律第64号）第44条','職業能力開発促進法施行規則の一部を改正する省令案に関する御意見の募集について','関連案件番号 495260265')
        c=off('155260824','陸運','－','西日本旅客鉄道株式会社の鉄道事業の旅客運賃等の上限変更に関する意見募集について',named=False)
        same=off('495260336','厚生','医療法第30条の4','医療法施行規則の一部を改正する省令案に関する御意見の募集について')
        self.assertIs(_egov_pair_hint(a,b),False)
        self.assertIs(_egov_pair_hint(a,c),False)
        self.assertIsNone(_egov_pair_hint(a,same))
        self.assertIsNone(_egov_pair_hint(a,dict(b,body=b['body']+' 関連案件番号 495260212')))
        self.assertIsNone(_egov_pair_hint(dict(a,body=a['body']+' 関連案件番号 495260265'),b))
        self.assertIsNone(_egov_pair_hint(a,dict(c,body='不一致 '+c['body'])))
        self.assertIsNone(_egov_pair_hint(a,dict(c,source_url='https://example.com/'+c['source_url'])))
    def test_cache_invalidated_when_body_changes(self):
        self.verdict="different"
        self.peers.resolve("a",A)
        self.bodies["z"]["body"]+="なお復旧日時の情報が別に追加されました。"
        self.make().resolve("a",A)
        self.assertEqual(len(self.calls),2)
if __name__=="__main__":unittest.main()
