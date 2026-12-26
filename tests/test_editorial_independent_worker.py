import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class IndependentWorker(unittest.TestCase):
    def test_saved_article_can_be_decided_without_collection(self):
        q={'id':'q','feed':'egov_list','source_url':'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=x','rss_title':'定例の一般講座','date':'2026-12-25T01:00:00+00:00','publisher':'e-Gov','body':'一般の利用者向けの定例講座を毎月通常通り開催する予定です。','body_kind':'publisher_article_body','case_candidates':[]}
        with tempfile.TemporaryDirectory() as d:
            cwd=os.getcwd()
            try:
                os.chdir(d);state=Path('state')
                key=p.archive(state,q);p.atomic_save(state/'queue.json',{'one':{'state':'ready','first_seen_at':'2026-12-25T01:00:00+00:00','body_key':key,'attempts':1}})
                calls=[]
                def ask(args):
                    calls.append(args);proof=p.c.proof_candidates(q)
                    return {'q':{'fact_basis':'routine_notice','category':'対象外','relation':'not_applicable','case_id':'','evidence_ids':[next(iter(proof))],'reason':'定例講座'}}
                with patch.object(p,'read_registered_feeds',side_effect=AssertionError('RSS must not run')),patch.object(p,'prepare_personal',side_effect=AssertionError('body acquisition must not run')):
                    r=p.run(state,collect=False,allow_ai=True,ask_fn=ask)
                self.assertEqual(r['mode'],'ai_only');self.assertEqual(r['verified_this_run'],0);self.assertEqual(r['ai_classified'],1)
                self.assertEqual(r['queue']['excluded'],1);self.assertEqual(len(calls),1)
            finally:os.chdir(cwd)
    def test_pending_worker_routes_later_to_first_accepted_case(self):
        old={'id':'a','feed':'docomo_network','source_url':'https://www.docomo.ne.jp/example1','rss_title':'架空市の通信サービス障害のお知らせ','date':'2026-12-24T01:00:00+00:00','publisher':'NTTドコモ','body':'架空市の通信サービスに障害が発生し、通話ができない状況を公表しました。','body_kind':'publisher_article_body','case_candidates':[]}
        new=old|{'id':'b','source_url':'https://www.docomo.ne.jp/example2','date':'2026-12-24T02:00:00+00:00','body':'架空市の通信サービス障害について、設備の復旧が完了し通話が可能になりました。'}
        with tempfile.TemporaryDirectory() as d:
            cwd=os.getcwd()
            try:
                os.chdir(d);state=Path('state');db={}
                for q in (new,old): # insertion reversed
                    key=p.archive(state,q)
                    db[key]={'row':{'date':q['date']},'state':'ready','body_key':key,'first_seen_at':'2026-12-24T03:00:00+00:00','attempts':1}
                p.atomic_save(state/'queue.json',db);routes=[];pair_calls=[]
                def mock_classify(q,_):
                    return {'relation':'first_report'}, {'route':'new_candidate','category':'インフラ・地域','case_id':'','link':'none','progress':'new_event'}
                def mock_compare(q,old,ask):
                    pair_calls.append(1);earlier,later=sorted((q,old),key=lambda v:v['date'])
                    return {'same_event':'yes','earlier_id':earlier['id'],'later_id':later['id'],'relation':'changed',
                            'evidence_a':[next(iter(p.c.proof_candidates(old)))],'evidence_b':[next(iter(p.c.proof_candidates(q)))]}
                def mock_candidate(q,a,events,state,ask,now,**kw):
                    routes.append((q['id'],a['route'],kw['required_event_id']))
                    e={'event_id':'first','event_name':'架空市通信障害','category':'地域・インフラ','articles':[p.event_article(q)],'article_count':1}
                    return (e,p.public_event(e)),'accepted'
                with patch.object(p,'classify',side_effect=mock_classify),patch.object(p,'compare_full',side_effect=mock_compare),patch.object(p,'update_candidate',side_effect=mock_candidate):
                    r=p.run(state,collect=False,allow_ai=True,ask_fn=lambda _:self.fail('unexpected provider'))
                self.assertEqual(routes,[('a','new_candidate',''),('b','continuation_candidate','first')])
                self.assertEqual(len(pair_calls),1);self.assertEqual(r['ai_classified'],2)
                self.assertEqual(len(json.loads(Path('public_events.json').read_text())),1)
            finally:os.chdir(cwd)
    def test_paid_combined_default_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'independent_worker'):
                p.run(Path(d),collect=True,allow_ai=True)
    def test_dormancy_persistence_and_exemptions(self):
        now=datetime(2026,12,25,tzinfo=timezone.utc)
        old=(now-timedelta(days=181)).isoformat()
        def event(id,**kwargs):
            return {'event_id':id,'event_name':'仮の制度','category':'政策・制度','lifecycle':'active','last_progress_at':old,
                    'articles':[{'url':'https://example.org/'+id,'title':'仮の制度'}],'article_count':1,'schedules':[],**{}}|kwargs
        a=event('a');b=event('b',publication_status='held');c=event('c',lifecycle='completed')
        d=event('d',schedules=[{'status':'scheduled','due_end':(now+timedelta(days=5)).isoformat(),'quote':'2026年12月30日実施予定','date_text':'2026年12月30日','precision':'day'}])
        original=copy.deepcopy(a);events=[a,b,c,d];public=[copy.deepcopy(a),copy.deepcopy(c),copy.deepcopy(d)];out={}
        # Existing tracking_v1 schedule-preservation tested through actual rule.
        # This demonstrates the real update and preserves held/completed/upcoming.
        with patch('tracking_v1.scheduled_quote_plausible',return_value=True):
            self.assertEqual(p.advance_dormancy(events,public,out,now),1)
        self.assertEqual(events[0]['lifecycle'],'dormant');self.assertEqual(public[0]['lifecycle'],'dormant')
        self.assertEqual(events[1]['lifecycle'],'active');self.assertEqual(events[2]['lifecycle'],'completed');self.assertEqual(events[3]['lifecycle'],'active')
        self.assertEqual(p.advance_dormancy(events,public,out,now),0)
        recovered=[original,b,c,d];visible=[copy.deepcopy(original),copy.deepcopy(c),copy.deepcopy(d)]
        self.assertEqual(p.apply_outbox(recovered,visible,out),1);self.assertEqual(visible[-1]['lifecycle'],'dormant')
    def test_workflow_separation_and_disabled_paid_default(self):
        root=Path(__file__).resolve().parents[1]
        collector=(root/'.github/workflows/main.yml').read_text()
        worker=(root/'.github/workflows/ai-worker.yml').read_text()
        self.assertNotIn('OPENAI_API_KEY',collector)
        self.assertIn('NEWSNOW_MODE: collect',collector)
        self.assertIn('NEWSNOW_MODE: ai_only',worker)
        self.assertIn('NEWSNOW_AI_HOURLY_ENABLED',worker)
        self.assertIn('default: false',worker)
        self.assertIn('group: sapporo-news-collector',collector);self.assertIn('group: sapporo-news-collector',worker)
if __name__=='__main__':unittest.main()

class ScheduledCollectionGuard(unittest.TestCase):
    def test_delayed_schedule_does_not_duplicate_completed_slot(self):
        now=datetime(2026,12,26,5,56,tzinfo=timezone.utc)
        confirmed={'mode':'collect','run_id':'817','last_run_at':'2026-12-26T05:50:01+00:00','failed_feeds':{},'parse_failed':[]}
        self.assertTrue(p.scheduled_collection_already_done(confirmed,now,'818','schedule'))
        self.assertFalse(p.scheduled_collection_already_done(confirmed,now,'818','workflow_dispatch'))
        self.assertFalse(p.scheduled_collection_already_done(confirmed,now+timedelta(hours=1),'819','schedule'))
        self.assertFalse(p.scheduled_collection_already_done(confirmed|{'failed_feeds':{'jma_extra':'timeout'}},now,'818','schedule'))
        self.assertFalse(p.scheduled_collection_already_done(confirmed|{'last_run_at':'2026-12-26T05:57:00+00:00'},now,'818','schedule'))
        self.assertFalse(p.scheduled_collection_already_done({},now,'818','schedule'))
