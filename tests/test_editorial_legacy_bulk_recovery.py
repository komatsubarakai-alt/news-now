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
