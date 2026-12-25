import copy,json,sys,tempfile,unittest,os
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Integration(unittest.TestCase):
 def test_body_archive_roundtrip_and_public_redaction(self):
  q={'id':'q','feed':'egov_list','source_url':'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=x','rss_title':'令和8年度新制度の決定について','date':'2026-12-25T01:00:00+00:00','publisher':'e-Gov','body':'非公開の完全な検証本文。制度を開始します。','body_kind':'publisher_article_body','case_candidates':[]}
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);key=p.archive(root,q);self.assertEqual(p.body(root,key),q);article=p.event_article(q)
   e={'event_id':'e','event_name':q['rss_title'],'category':'政策・制度','articles':[article],'article_count':1,'source_revisions':[{'article':article}],'progress_history':[{'private_full_body':True,'progress_evidence':[{'url':article['url'],'quote':q['body']}]}]}
   public=p.public_event(e);self.assertNotIn(q['body'],json.dumps(public,ensure_ascii=False));self.assertEqual(e['articles'][0]['description'],q['body']);self.assertEqual(p.full_existing(public,root)['articles'][0]['description'],q['body'])
 def test_outbox_preserves_existing_and_recovers_unpublished_update(self):
  legacy={'event_id':'old','event_name':'既存','category':'政策・制度','articles':[{'url':'https://example.org/a','title':'既存'}],'article_count':1}
  new=copy.deepcopy(legacy)|{'event_id':'new','event_name':'新規'}
  events=[copy.deepcopy(legacy)];public=[copy.deepcopy(legacy)];out={'new':{'base_digest':p._hash(None),'event':new,'status':'prepared'}}
  self.assertEqual(p.apply_outbox(events,public,out),1);self.assertEqual(events[0],legacy);self.assertEqual(len(events),2)
  self.assertEqual(p.apply_outbox(events,public,out),0);self.assertEqual(out['new']['status'],'confirmed')
  conflict=copy.deepcopy(legacy)|{'event_name':'変更済'}
  out={'old':{'base_digest':p._hash(legacy),'event':legacy|{'summary':'提案'},'status':'prepared'}}
  self.assertEqual(p.apply_outbox([conflict],[conflict],out),0);self.assertEqual(out['old']['status'],'conflict')
 def test_queue_repeated_rss_revision_no_loss(self):
  a={'feed':'egov_list','url':'https://example.org/a','title':'公開情報','date':'2026-12-25T00:00:00+00:00','summary':'a'}
  db={};p.merge_rows(db,[a,a], '2026-12-25T00:00:00+00:00');self.assertEqual(len(db),1)
  p.merge_rows(db,[a|{'summary':'b'}],'2026-12-25T01:00:00+00:00');self.assertEqual(len(db),2)
 def test_google_and_denied_sources_not_automated(self):
  self.assertNotIn('egov_list',p.AUTO_KEYS);self.assertNotIn('egov_result',p.AUTO_KEYS);self.assertNotIn('npa',p.AUTO_KEYS);self.assertNotIn('jrwest',p.AUTO_KEYS)
  self.assertTrue(all('google' not in p.REGISTRY[x][1] for x in p.AUTO_KEYS))
 def test_no_body_no_tracking(self):
  state=Path('/not-used');e={'event_id':'old','event_name':'過去の災害','articles':[{'title':'災害','url':'https://example.org/a'}]}
  self.assertEqual(p.full_existing(e,state)['articles'],[])
 def test_v4_exclusion_and_evidence_validation(self):
  q={'id':'q','rss_title':'一般の講座','body':'一般向けの講座は通常通り実施する予定です。','body_kind':'publisher_article_body','feed':'egov_list','case_candidates':[]}
  proof=p.c.proof_candidates(q);ident=next(iter(proof))
  v={'fact_basis':'routine_notice','category':'対象外','relation':'not_applicable','case_id':'','evidence_ids':[ident],'reason':'定例の案内。'}
  raw,a=p.classify(q,lambda _: {'q':v});self.assertEqual(a['route'],'out_of_scope')
  with self.assertRaises(ValueError):p.classify(q,lambda _: {'q':v|{'evidence_ids':['fake']}})
 def test_private_snapshot_reuse_preserves_old_events(self):
  # No collection/AI on a simulated empty feed cycle. Existing events/public bytes unchanged.
  class NoReader:
   left=0;failure_reason={}
   def __call__(self,url):return None
  with tempfile.TemporaryDirectory() as d:
   cwd=os.getcwd()
   try:
    os.chdir(d);e={'event_id':'old','event_name':'既存','articles':[{'url':'https://example.org/a','title':'既存'}],'article_count':1}
    raw=json.dumps([e],ensure_ascii=False);Path('events.json').write_text(raw);Path('public_events.json').write_text(raw)
    result=p.run(Path('state'),reader=NoReader(),allow_ai=True,ask_fn=lambda _:self.fail('no AI on empty data'))
    self.assertEqual(result['published_updates'],0);self.assertEqual(Path('events.json').read_text(),raw);self.assertEqual(Path('public_events.json').read_text(),raw)
   finally:os.chdir(cwd)
if __name__=='__main__':unittest.main()
