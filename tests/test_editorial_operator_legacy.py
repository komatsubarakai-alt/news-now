import copy,json,tempfile,sys,unittest
from unittest.mock import patch
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import operator_legacy as l
from pending_triage import group_key

class OperatorLegacyTests(unittest.TestCase):
    def test_finite_sources_are_only_existing_approved_hosts(self):
        db={};now='2026-12-26T00:00:00+09:00'
        self.assertEqual(l.prepare_sources(db,p.merge_rows,now),4)
        self.assertTrue(all(x['operator_manual_source'] for x in db.values()))
        self.assertEqual(l.prepare_sources(db,p.merge_rows,now),0)
        self.assertEqual(len(db),4)
        self.assertFalse(any('news.google.com' in x['row']['url'] for x in db.values()))
    def test_operator_only_cannot_call_paid_ai(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'operator_fetch_must_be_finite_unpaid'):
                p.run(Path(d),reader=object(),collect=False,allow_ai=True,manual_legacy=True,operator_fetch=True)
    def test_legacy_manual_review_records_are_preserved_and_source_gate_is_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            article={'url':'https://news.google.com/rss/articles/test','title':'旧報道','published':'2026-10-07T12:00:00+09:00','description':'見出しのみ'}
            group={'articles':[article],'event_name':'旧報道','category':'政策・制度','summary':'元の記録'}
            k=group_key(group)
            record={'status':'manual_review','group':group,'reason':'article_identity_unproved'}
            p.atomic_save(st/'tracking_triage.json',{'items':{k:record}})
            actual={'event_id':l.SCHOOL_EVENT,'publication_status':'published','event_name':'札幌で給食無償化後に「給食が少ない」との相談増加','articles':[]}
            with patch.object(l,'SCHOOL_KEYS',(k,)):
                first=l.adjudicate_legacy(st,{},[actual],p.body,'now',repo_root=st)
                self.assertEqual(first['waiting'],1)
                source=l.source_rows()[0]
                q={'feed':source['feed'],'publisher':source['publisher'],'source_url':source['url'],'rss_title':source['title'],'date':source['date'],'body_kind':'publisher_article_body','body':'市長は給食費の無償化に際して基準が変わらず量や献立は変化していないと説明した。'}
                key=p.archive(st,q)
                db={'new':{'row':source,'state':'operator_source_verified','body_key':key}}
                second=l.adjudicate_legacy(st,db,[actual],p.body,'later',repo_root=st)
                self.assertEqual(second['official_evidence_linked'],1);self.assertEqual(second['waiting'],0)
                self.assertEqual(p.load(st/'tracking_triage.json',{})['items'][k],record)
                saved=p.load(st/l.LEDGER,{})['records'][k]
                self.assertEqual(saved['event_id'],l.SCHOOL_EVENT);self.assertEqual(saved['verified_body_keys'],[key])
