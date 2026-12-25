import json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'editorial_v4'))
from legacy_migration import migrate_legacy, bridge_legacy, SNAPSHOT
from queue_policy import article_fingerprint
from personal_pipeline import _hash
from production import archive, merge_rows, pending_order

NOW=datetime(2026,12,25,12,tzinfo=timezone.utc)
OLD='2026-10-10T10:00:00+00:00'
DATE='2026-10-10T09:00:00+00:00'
GOOGLE={'url':'https://news.google.com/rss/articles/xyz','title':'新しい事業 - 札幌市','published':DATE,
        'description':'RSSのみ','rss_source':{'name':'札幌市','url':'https://www.city.sapporo.jp'}}
DIRECT=GOOGLE|{'url':'https://www.city.sapporo.jp/news/test.html','title':'新しい事業'}

def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False))
class Legacy(unittest.TestCase):
    def test_private_historical_state_exact_revision_and_clock(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);state=root/'state';db={}
            save(root/'news_inbox.json',[GOOGLE,GOOGLE,DIRECT,DIRECT|{'description':'変更あり'}])
            save(root/'queue_monitor_state.json',{'first_seen':{article_fingerprint(GOOGLE):OLD}})
            result=migrate_legacy(state,db,NOW,root)
            self.assertEqual(result['legacy_unique_articles'],3)
            self.assertEqual(result['legacy_google_held'],1)
            self.assertEqual(len(pending_order(db)),2)
            blocked=db['legacy:'+article_fingerprint(GOOGLE)]
            self.assertEqual(blocked['first_seen_at'],OLD)
            self.assertNotIn('body_key',blocked)
            self.assertNotIn('body',blocked['row'])
            original=json.loads((state/SNAPSHOT).read_text())['payload']['source_groups']['news_inbox.json']
            self.assertEqual(original,[GOOGLE,GOOGLE,DIRECT,DIRECT|{'description':'変更あり'}])
            db[pending_order(db)[0]]['state']='processed'
            before=json.dumps(db,sort_keys=True)
            migrate_legacy(state,db,NOW,root)
            self.assertEqual(json.dumps(db,sort_keys=True),before)
            obj=json.loads((state/SNAPSHOT).read_text());obj['payload']['version']=9
            save(state/SNAPSHOT,obj)
            with self.assertRaisesRegex(ValueError,'integrity'):migrate_legacy(state,db,NOW,root)

    def test_bridge_requires_exact_independently_verified_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);state=root/'state';db={}
            save(root/'news_inbox.json',[GOOGLE])
            save(root/'queue_monitor_state.json',{'first_seen':{article_fingerprint(GOOGLE):OLD}})
            migrate_legacy(state,db,NOW,root)
            row={'feed':'sapporo_city','url':DIRECT['url'],'title':DIRECT['title'],'date':DATE,
                 'publisher':'札幌市','summary':'独立取得'}
            wrong=row|{'title':'似た事業'}
            merge_rows(db,[row,wrong],NOW.isoformat())
            self.assertEqual(bridge_legacy(state,db),0)
            for r in [wrong,row]:
                key=_hash([r.get(x) for x in ('feed','url','title','date','summary')])
                q={'feed':r['feed'],'source_url':r['url'],'rss_title':r['title'],'date':r['date'],
                   'publisher':r['publisher'],'body':'独立した取得本文。','body_kind':'publisher_article_body'}
                db[key].update(state='ready',body_key=archive(state,q))
                if r==wrong:self.assertEqual(bridge_legacy(state,db),0)
            self.assertEqual(bridge_legacy(state,db),1)
            legacy=db['legacy:'+article_fingerprint(GOOGLE)]
            self.assertEqual(legacy['state'],'legacy_linked')
            self.assertNotIn('body_key',legacy)
            self.assertEqual(db[legacy['evidence_queue_key']]['first_seen_at'],OLD)
            self.assertEqual(bridge_legacy(state,db),0)
            self.assertEqual(migrate_legacy(state,db,NOW,root)['legacy_evidence_linked'],1)

    def test_current_saved_metadata_offline(self):
        # Frozen historical production fixture; validate metadata, never fetch.
        if not (ROOT/'queue_health.json').is_file():self.skipTest('legacy production fixture absent')
        health=json.loads((ROOT/'queue_health.json').read_text())
        if health.get('waiting_article_count')!=6353:self.skipTest('production queue advanced')
        with tempfile.TemporaryDirectory() as d:
            db={};state=Path(d)
            s=migrate_legacy(state,db,NOW,ROOT)
            self.assertEqual(s['legacy_unique_articles'],6353)
            self.assertEqual(s['legacy_google_held'],6353)
            self.assertEqual(s['legacy_held'],6353)
            self.assertEqual(s['legacy_stage_counts']['status_generation'],{'groups':6197,'unique_articles':6286})
            self.assertEqual(s['legacy_stage_counts']['tracking'],{'groups':67,'unique_articles':67})
            self.assertEqual(s['legacy_oldest_wait_at'],health['oldest_wait_at'])
            self.assertEqual(pending_order(db),[])
            self.assertEqual(migrate_legacy(state,db,NOW,ROOT),s)
            self.assertTrue(all('body_key' not in v for v in db.values()))

if __name__=='__main__':unittest.main()
