import json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'editorial_v4')]
from legacy_migration import migrate_legacy,bridge_legacy,SNAPSHOT
from legacy_bulk_recovery import assess,recover_official,summary,LEDGER,DATE_KIND
from queue_policy import article_fingerprint
from production import archive,merge_rows
NOW=datetime(2026,12,27,0,tzinfo=timezone.utc);STAMP=NOW.isoformat()
URL='https://www.city.sapporo.jp/s048/example.html';TITLE='公式制度のお知らせ'
OLD={'url':'https://news.google.com/rss/articles/example','title':TITLE+' - 札幌市','published':'2026-12-25T04:20:23+00:00','description':'RSS-only','rss_source':{'name':'札幌市','url':'https://www.city.sapporo.jp'}}

def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False))
class Reader:
 def __init__(self,day='2026年12月25日',title=TITLE,canonical=URL):
  self.calls=[];self.failure_reason={};self.response={'url':URL,'status':200,'permitted':True,'media_type':'text/html','content_type':'text/html; charset=utf-8','observed_at':STAMP,'data':f'<html><head><meta charset="utf-8"><link rel="canonical" href="{canonical}"></head><body><p>更新日：{day}</p><main><h1>{title}</h1><p>市内の生活支援事業の具体的な施策について、来年一月から実際に新しい事業を行うことが決定しました。制度の対象と料金の詳細は本文の記載の通りです。</p></main></body></html>'.encode()}
 def __call__(self,u):self.calls.append(u);return self.response if u==URL else None

class Bulk(unittest.TestCase):
 def test_offline_assessment_and_finite_official_day(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);state=root/'state';db={};save(root/'news_inbox.json',[OLD]);migrate_legacy(state,db,NOW,root)
   old=article_fingerprint(OLD);legacy='legacy:'+old;before=(state/SNAPSHOT).read_bytes();r=Reader()
   report=assess(state,db,STAMP);self.assertEqual(report['unmatched_by_reason'],{'approved_host_but_direct_url_unknown':1});self.assertEqual(report['metadata_only_candidates'],{})
   res=recover_official(state,db,[],r,STAMP,merge_rows,archive,candidates={old:URL})
   self.assertEqual(res['new_verified_ready'],1);self.assertEqual(db[legacy]['state'],'legacy_held');self.assertEqual((state/SNAPSHOT).read_bytes(),before)
   receipt=json.loads((state/LEDGER).read_text())['official_attempts'][old];source=db[receipt['queue_key']]
   q=json.loads((state/'bodies'/(receipt['body_key']+'.json')).read_text());self.assertEqual(q['date_kind'],DATE_KIND);self.assertEqual(q['publication_date'],'2026-12-25');self.assertEqual(q['rss_title'],TITLE);self.assertEqual(source['state'],'ready');self.assertEqual(bridge_legacy(state,db),0)
   n=len(r.calls);res=recover_official(state,db,[],r,STAMP,merge_rows,archive,candidates={old:URL});self.assertEqual(res['new_verified_ready'],0);self.assertEqual(len(r.calls),n)
   # Interrupted durable save: already written receipt alone is not proof that the queue was saved.
   db.pop(receipt['queue_key']);res=recover_official(state,db,[],r,STAMP,merge_rows,archive,candidates={old:URL});self.assertEqual(res['new_verified_ready'],1);self.assertEqual(len(r.calls),n)
 def test_stale_wrong_title_and_relay_no_body(self):
  for r,u,reason in ((Reader(day='2024年1月31日'),URL,'official_update_date_mismatch'),(Reader(title='違う記事'),URL,'official_title_mismatch'),(Reader(canonical='https://www.city.sapporo.jp/wrong.html'),URL,'official_canonical_mismatch'),(Reader(),'https://news.google.com/rss/articles/example','unapproved_official_candidate')):
   with self.subTest(reason=reason),tempfile.TemporaryDirectory() as d:
    root=Path(d);state=root/'state';db={};save(root/'news_inbox.json',[OLD]);migrate_legacy(state,db,NOW,root);old=article_fingerprint(OLD);res=recover_official(state,db,[],r,STAMP,merge_rows,archive,candidates={old:u})
    self.assertEqual(res['official_attempts'],{reason:1});self.assertEqual(res['new_verified_ready'],0);self.assertEqual(len(db),1);self.assertEqual(db['legacy:'+old]['state'],'legacy_held')
    if 'relay' in u or 'google' in u:self.assertEqual(r.calls,[])
 def test_exact_time_candidate_only_never_closed_by_assessment(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);state=root/'state';db={};save(root/'news_inbox.json',[OLD]);migrate_legacy(state,db,NOW,root);old=article_fingerprint(OLD)
   row={'feed':'sapporo_city','publisher':'札幌市','url':URL,'title':TITLE,'date':OLD['published'],'summary':''};merge_rows(db,[row],STAMP)
   a=assess(state,db,STAMP);self.assertEqual(a['metadata_only_candidates'][old]['reason'],'same_host_title_and_time_metadata_only');self.assertEqual(db['legacy:'+old]['state'],'legacy_held')
if __name__=='__main__':unittest.main()


class LegacyRecoveryEntrypoint(unittest.TestCase):
    def test_script_direct_execution_reaches_unpaid_guard(self):
        import os,subprocess
        root=Path(__file__).resolve().parents[1]
        env=dict(os.environ,NEWSNOW_AI_ENABLED='true',OPENAI_API_KEY='')
        env.pop('PYTHONPATH',None)
        result=subprocess.run([sys.executable,'-B','editorial_v4/legacy_bulk_recovery.py'],cwd=root,env=env,capture_output=True,text=True,timeout=30)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('legacy_recovery_must_be_unpaid',result.stderr)
        self.assertNotIn('ModuleNotFoundError',result.stderr)


class CandidateCatalogAndBudget(unittest.TestCase):
    def setup_cohort(self,root,n=25):
        from legacy_bulk_recovery import candidate_catalog
        old=[];links={}
        for j in range(n):
            a=OLD|{'url':OLD['url']+str(j),'title':f'制度変更{j} - 札幌市'}
            old.append(a);links[article_fingerprint(a)]=f'https://www.city.sapporo.jp/s048/example{j}.html'
        save(root/'news_inbox.json',old);state=root/'state';db={};migrate_legacy(state,db,NOW,root)
        return state,db,links
    def test_registration_persists_over_20_and_rejects_unknown_urls(self):
        from legacy_bulk_recovery import candidate_catalog,CATALOG
        with tempfile.TemporaryDirectory() as d:
            state,db,links=self.setup_cohort(Path(d));cat,stats=candidate_catalog(state,db,STAMP,json.dumps(links))
            self.assertEqual(stats['registered_new'],25);self.assertEqual(stats['known_candidate_count'],25)
            self.assertTrue(set(links).issubset(cat));before=(state/CATALOG).read_bytes()
            _,stats=candidate_catalog(state,db,STAMP,json.dumps(links));self.assertEqual(stats['registered_new'],0)
            self.assertEqual((state/CATALOG).read_bytes(),before)
            old=next(iter(links))
            for raw in (json.dumps({old:'https://news.google.com/rss/articles/abc'}),json.dumps({old:'https://www.city.sapporo.jp/s048/../other.html'}),json.dumps({old:'https://www.city.sapporo.jp/s048/example.html?x=1'}),json.dumps({'0'*64:links[old]}),f'{{"{old}":"{links[old]}","{old}":"{links[old]}"}}'):
                with self.assertRaises(ValueError):candidate_catalog(state,db,STAMP,raw)
                self.assertEqual((state/CATALOG).read_bytes(),before)
            replacement='https://www.city.sapporo.jp/s048/corrected.html'
            cat,stats=candidate_catalog(state,db,STAMP,json.dumps({old:replacement}));self.assertEqual(stats['registered_replacement'],1);self.assertEqual(cat[old],replacement)
            saved=json.loads((state/CATALOG).read_text())['entries'][old];self.assertEqual(saved['history'][0]['url'],links[old])
    def test_candidate_attempt_limit_is_not_catalog_size_limit(self):
        class CachedReader:
            def __init__(self):self.left=20;self.cache={};self.calls=[];self.failure_reason={}
            def __call__(self,u):
                if u in self.cache:return self.cache[u]
                assert self.left>0
                self.left-=1;self.calls.append(u)
                j=u.rsplit('example',1)[1].split('.')[0];title='制度変更'+j
                response=Reader(title=title,canonical=u).response;response['url']=u;response['data']=response['data'].replace('制度の対象と料金の詳細は本文の記載の通りです。'.encode(),('制度変更'+j+'の対象と料金の詳細は本文の記載の通りです。').encode())
                self.cache[u]=response;return response
        with tempfile.TemporaryDirectory() as d:
            state,db,links=self.setup_cohort(Path(d));reader=CachedReader();res=recover_official(state,db,[],reader,STAMP,merge_rows,archive,candidates=links)
            self.assertEqual(res['new_candidate_attempts'],20);self.assertEqual(res['new_verified_ready'],20);self.assertEqual(len(reader.calls),20);self.assertEqual(res['known_candidate_count'],25);self.assertEqual(res['candidate_not_yet_attempted'],5)
            old_calls=set(reader.calls);reader=CachedReader();res=recover_official(state,db,[],reader,STAMP,merge_rows,archive,candidates=links)
            self.assertEqual(res['new_candidate_attempts'],5);self.assertEqual(res['new_verified_ready'],5);self.assertFalse(set(reader.calls)&old_calls);self.assertEqual(res['candidate_not_yet_attempted'],0)
            self.assertEqual(sum(v['state']=='legacy_held' for v in db.values()),25)
    def test_uncertain_robots_defers_remaining_host_without_attempts(self):
        class BadReader:
            def __init__(self):self.left=20;self.calls=[];self.failure_reason={}
            def __call__(self,u):
                self.left-=2;self.calls.append(u);self.failure_reason[u]='robots_unverified:network_or_timeout';return None
        with tempfile.TemporaryDirectory() as d:
            state,db,links=self.setup_cohort(Path(d));reader=BadReader();res=recover_official(state,db,[],reader,STAMP,merge_rows,archive,candidates=links)
            self.assertEqual(res['new_candidate_attempts'],1);self.assertEqual(res['deferred_this_run'],{'host_deferred':24});self.assertEqual(res['candidate_not_yet_attempted'],24);self.assertEqual(res['new_verified_ready'],0);self.assertEqual(len(reader.calls),1)
            self.assertEqual(sum(v['state']=='legacy_held' for v in db.values()),25)
    def test_replaced_url_preserves_failed_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            state,db,links=self.setup_cohort(Path(d),1);old,url=next(iter(links.items()));reader=Reader(title='違う記事',canonical=url);reader.response['url']=url
            # Reader fixture serves a different URL and should fail closed.
            res=recover_official(state,db,[],reader,STAMP,merge_rows,archive,candidates=links);self.assertEqual(res['new_verified_ready'],0)
            before=json.loads((state/LEDGER).read_text())['official_attempts'][old]
            new='https://www.city.sapporo.jp/s048/changed.html'
            res=recover_official(state,db,[],reader,STAMP,merge_rows,archive,candidates={old:new})
            ledger=json.loads((state/LEDGER).read_text());self.assertEqual(ledger['official_attempt_history'][old],[before]);self.assertEqual(ledger['official_attempts'][old]['url'],new)
