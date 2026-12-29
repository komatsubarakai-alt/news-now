import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import title_screen_pilot as s
from ai_audit import ResponseJournal
from ai_cost_control import BudgetExceeded

def fixture(titles,feed='atpress'):
    db={};q={}
    for i,title in enumerate(titles):
        key='key'+str(i);url='https://example.org/'+key
        r={'feed':feed,'title':title,'url':url,'date':'2026-12-30T03:00:00+09:00'}
        db[key]={'row':r,'state':'ready','body_key':key,'attempts':1,'first_seen_at':'2026-12-30T03:00:00+09:00'}
        q[key]={'id':key,'feed':feed,'rss_title':title,'source_url':url,'body':'verified source body '+str(i)}
    return db,q

class TitlePilot(unittest.TestCase):
    def test_batch_caps_and_no_body_or_queue_changes(self):
        db,bodies=fixture([f'商品キャンペーン告知 {i}' for i in range(18)])
        before=copy.deepcopy(db);calls=[]
        def ask(req):
            calls.append(req);inputs=json.loads(req['input'])
            self.assertEqual(len(inputs),16)
            self.assertTrue(all(set(x)=={'id','title','feed'} for x in inputs))
            self.assertNotIn('verified source body',req['input'])
            self.assertNotIn('key0',req['input'])
            return {x['id']:{'decision':'candidate','reason':'promotion','anchor':'キャンペーン'} for x in inputs}
        with tempfile.TemporaryDirectory() as d:
            deferred,m=s.run(d,db,list(db.items()),ask=ask,persist=lambda:None,body_loader=bodies.get,stamp='now')
            self.assertEqual(len(deferred),16);self.assertEqual(m['candidate_articles'],16)
            self.assertEqual(m['reviewed_titles'],16);self.assertEqual(m['api_attempted'],1)
            self.assertEqual(m['deferred_body_characters'],sum(len(bodies[k]['body']) for k in deferred))
            self.assertEqual(db,before)
            rec=json.loads((Path(d)/s.RECEIPT).read_text())
            self.assertEqual(rec['status'],'pilot_complete')
            self.assertEqual(rec['metrics']['candidate_articles'],16)
            self.assertEqual(s.run(d,db,list(db.items()),ask=ask,persist=lambda:None,body_loader=bodies.get,stamp='later')[0],set())
            self.assertEqual(len(calls),1)
    def test_official_prtimes_jma_and_material_guard(self):
        for feed in ('prtimes','jma_extra','egov_list','sapporo_city','docomo_press'):
            db,_=fixture(['開催キャンペーン'],feed)
            self.assertFalse(s.eligible(list(db.values())))
        for title in ('災害支援キャンペーン','会社合併記念イベント開催','交通事故から復旧したイベント告知','新制度のセミナー開催','物流契約締結を発表','発売商品の自主回収','地域医療セミナー','娯楽施設3店舗の営業終了に伴うキャンペーン開催','球団誘致内定と地域イベント開催','新規オープン記念キャンペーン','閉店記念セール'):
            db,_=fixture([title])
            self.assertFalse(s.eligible(list(db.values())),title)
        db,_=fixture(['通常の限定商品キャンペーン'])
        row=list(db.values())[0]
        self.assertFalse(s.eligible([row|{'answer':{'keep':True}}]))
        self.assertFalse(s.eligible([row,row|{'state':'classified'}]))
        self.assertFalse(s.eligible([row,row|{'row':row['row']|{'url':'https://example.com/else'}}]))
    def test_incomplete_malformed_wrong_quote_fail_open(self):
        db,bodies=fixture([f'商品キャンペーン告知 {i}' for i in range(9)])
        for output in ({'1':{'decision':'candidate','reason':'promotion','anchor':'キャンペーン'}},
                       {str(i+1):{'decision':'candidate','reason':'promotion','anchor':'割引'} for i in range(9)},
                       {str(i+1):{'decision':'candidate','reason':[],'anchor':'キャンペーン'} for i in range(9)}):
            with tempfile.TemporaryDirectory() as d:
                result,m=s.run(d,db,list(db.items()),ask=lambda _:output,persist=lambda:None,body_loader=bodies.get,stamp='now')
                self.assertEqual(result,set())
                self.assertTrue(all(q['state']=='ready' for q in db.values()))
    def test_budget_failure_no_deferred_no_duplicate(self):
        db,bodies=fixture([f'商品キャンペーン告知 {i}' for i in range(9)])
        def ask(_):raise BudgetExceeded('test')
        with tempfile.TemporaryDirectory() as d:
            result,m=s.run(d,db,list(db.items()),ask=ask,persist=lambda:None,body_loader=bodies.get,stamp='now')
            self.assertEqual(result,set());self.assertEqual(m['status'],'budget_deferred')
            self.assertEqual(s.run(d,db,list(db.items()),ask=lambda _:self.fail('second cost'),persist=lambda:None,body_loader=bodies.get,stamp='later')[0],set())
    def test_title_screen_stage_journaled(self):
        with tempfile.TemporaryDirectory() as d:
            j=ResponseJournal(d,lambda:None,run_id='1',attempt='1')
            j.record(s.request([{'id':'1','title':'新商品キャンペーン','feed':'atpress'}]),{'status':'completed'})
            rec=json.loads(next(j.directory.glob('*.json')).read_text())
            self.assertEqual(rec['stage'],'title_screen')
    def test_production_entrypoint_skips_only_this_run_and_no_publication(self):
        titles=[f'商品キャンペーン告知 {i}' for i in range(8)]
        db,bodies=fixture(titles)
        with tempfile.TemporaryDirectory() as d:
            cwd=os.getcwd()
            try:
                os.chdir(d);state=Path('state');queue={}
                for key,v in db.items():
                    q=bodies[key]|{'date':v['row']['date'],'publisher':'Example','body_kind':'publisher_article_body','case_candidates':[]}
                    k=p.archive(state,q);queue[key]=v|{'body_key':k}
                p.atomic_save(state/'queue.json',queue)
                def ask(req):
                    self.assertEqual(req['text']['format']['name'],s.SCHEMA)
                    return {x['id']:{'decision':'candidate','reason':'promotion','anchor':'キャンペーン'} for x in json.loads(req['input'])}
                with patch.object(p,'classify',side_effect=AssertionError('body must be deferred only in the pilot')):
                    stats=p.run(state,collect=False,allow_ai=True,ask_fn=ask,title_screen=True)
                self.assertEqual(stats['title_screen_pilot']['candidate_articles'],8)
                self.assertEqual(stats['ai_classified'],0);self.assertEqual(stats['published_updates'],0)
                self.assertEqual(stats['queue']['ready'],8)
                self.assertFalse(Path('public_events.json').exists())
                def body_classification(q,_):
                    return {'relation':'not_applicable'}, {'route':'out_of_scope','category':'対象外','case_id':'','link':'none','progress':'not_applicable'}
                with patch.object(p,'classify',side_effect=body_classification) as classifier:
                    stats=p.run(state,collect=False,allow_ai=True,ask_fn=lambda _:self.fail('second pilot call'),title_screen=True)
                self.assertEqual(classifier.call_count,8);self.assertEqual(stats['queue']['excluded'],8)
            finally:os.chdir(cwd)

if __name__=='__main__':unittest.main()
