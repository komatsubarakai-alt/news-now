import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import title_screen_pilot as s
from ai_cost_control import BudgetExceeded

def setup(n=20):
    q={};db={}
    for i in range(n):
        url=f'https://example.org/{i}';title=f'商品キャンペーン告知 {i}'
        body=dict(id=str(i),feed='atpress',rss_title=title,source_url=url,body='stored verified body '+str(i),
                  date='2026-12-30T00:00:00+09:00',publisher='Example',body_kind='publisher_article_body',case_candidates=[])
        key=p.payload_id(body)
        db[str(i)]={'row':{'feed':'atpress','title':title,'url':url,'date':body['date']},'body_key':key,'state':'ready','attempts':1,'first_seen_at':body['date']}
        q[key]=body
    return db,q
def answer(req):
    return {x['id']:{'decision':'candidate','reason':'promotion','anchor':'キャンペーン'} for x in json.loads(req['input'])}
class Live(unittest.TestCase):
    def test_production_excludes_once_and_restore(self):
        db,orig=setup(24);calls=[]
        def ask(req):
            calls.append(req);self.assertEqual(len(json.loads(req['input'])),16)
            self.assertNotIn('stored verified body',req['input']);return answer(req)
        with tempfile.TemporaryDirectory() as d:
            m=s.run_live(d,db,list(db.items()),ask=ask,persist=lambda:None,body_loader=orig.get,stamp='2026-12-30T11:41:00+00:00')
            self.assertEqual((m['excluded_articles'],m['excluded_rows'],m['reviewed_titles'],len(calls)),(16,16,16,1))
            self.assertEqual(sum(v['state']=='ready' for v in db.values()),8)
            row=db['0'];key=row['body_key'];proof=copy.deepcopy(row[s.LIVE_QUEUE_FIELD])
            self.assertNotIn('raw_answer',row)
            self.assertEqual(s.run_live(d,db,list(db.items()),ask=ask,persist=lambda:None,body_loader=orig.get,stamp='2026-12-30T11:59:00+00:00')['status'],'already_attempted')
            self.assertEqual(s.restore_live_exclusion(db,key,proof['receipt'],reason='audited material fact'),1)
            self.assertEqual(row['state'],'ready');self.assertEqual(row[s.LIVE_QUEUE_FIELD]['decision'],proof['decision'])
            m=s.run_live(d,db,list(db.items()),ask=answer,persist=lambda:None,body_loader=orig.get,stamp='2026-12-30T12:41:00+00:00')
            self.assertEqual(m['excluded_articles'],8);self.assertEqual(row['state'],'ready')
    def test_fail_open_guard_and_no_rescreen(self):
        db,q=setup(16)
        db['0']['row']['title']='事故被害のキャンペーン';db['1']['row']['feed']='prtimes';db['2']['editorial_correction']='prior'
        for mode in ('invalid','budget'):
            d=copy.deepcopy(db)
            def ask(req):
                rows=json.loads(req['input']);self.assertEqual(len(rows),13)
                if mode=='budget':raise BudgetExceeded('limit')
                return {'wrong':{'decision':'candidate','reason':'promotion','anchor':'キャンペーン'}}
            with tempfile.TemporaryDirectory() as tmp:
                m=s.run_live(tmp,d,list(d.items()),ask=ask,persist=lambda:None,body_loader=q.get,stamp='2026-12-30T11:41:00+00:00')
                self.assertEqual(m['excluded_articles'],0);self.assertTrue(all(x['state']=='ready' for x in d.values()))
                self.assertEqual(s.run_live(tmp,d,list(d.items()),ask=lambda _:self.fail('repeat'),persist=lambda:None,body_loader=q.get,stamp='2026-12-30T11:59:00+00:00')['status'],'already_attempted')
                if mode=='invalid':
                    m=s.run_live(tmp,d,list(d.items()),ask=lambda _:self.fail('rescreen'),persist=lambda:None,body_loader=q.get,stamp='2026-12-30T12:41:00+00:00')
                    self.assertEqual(m['status'],'insufficient_candidates')
    def test_verified_pilot_reuse(self):
        db,q=setup(16)
        batch=[dict(id=str(i+1),body_key=v['body_key'],title=v['row']['title'],feed='atpress',rows=1) for i,v in enumerate(db.values())]
        import hashlib
        receipt={'version':1,'started_at':'2026-12-29T21:31:21.282592+00:00','status':'pilot_complete','batch':batch,
                 'candidate_decisions':[dict(id=x['id'],body_key=x['body_key'],title_sha256=hashlib.sha256(x['title'].encode()).hexdigest(),decision={'decision':'candidate','reason':'promotion','anchor':'キャンペーン'}) for x in batch[:13]],
                 'metrics':{'candidate_articles':13}}
        with tempfile.TemporaryDirectory() as d:
            s.atomic_save(Path(d)/s.RECEIPT,receipt)
            m=s.run_live(d,db,list(db.items()),ask=lambda _:self.fail('pilot repeat'),persist=lambda:None,body_loader=q.get,stamp='2026-12-30T11:41:00+00:00')
            self.assertEqual(m['pilot_reused_articles'],13);self.assertEqual(m['api_attempted'],0)
            self.assertEqual(json.loads((Path(d)/s.RECEIPT).read_text()),receipt)
    def test_actual_entrypoint_no_body_calls_or_publications(self):
        db,q=setup(16)
        with tempfile.TemporaryDirectory() as d:
            old=os.getcwd()
            try:
                os.chdir(d);state=Path('state')
                for b in q.values():p.archive(state,b)
                p.atomic_save(state/'queue.json',db)
                with patch.object(p,'classify',side_effect=AssertionError('title-excluded body was classified')):
                    m=p.run(state,collect=False,allow_ai=True,ask_fn=answer,title_screen='production',now=datetime(2026,12,30,11,41,tzinfo=timezone.utc))
                self.assertEqual(m['title_screen_live']['excluded_articles'],16)
                self.assertEqual(m['queue']['excluded'],16)
                self.assertEqual(m['published_updates'],0)
                self.assertFalse(Path('public_events.json').exists())
            finally:os.chdir(old)


    def test_later_alias_actual_entrypoint_reopens_title_result(self):
        for headline in ('商品キャンペーン告知 0','事故被害のキャンペーン情報'):
            with self.subTest(headline=headline), tempfile.TemporaryDirectory() as d:
                db,q=setup(8);old=os.getcwd()
                try:
                    os.chdir(d);state=Path('state')
                    for b in q.values():p.archive(state,b)
                    s.run_live(state,db,list(db.items()),ask=answer,persist=lambda:None,body_loader=q.get,stamp='2026-12-30T11:41:00+00:00')
                    v=db['0'];key=v['body_key'];proof=copy.deepcopy(v[s.LIVE_QUEUE_FIELD])
                    db['alias']={'row':dict(v['row'],title=headline,url='https://example.org/alias'),'state':'ready','body_key':key,'attempts':1,'first_seen_at':v['first_seen_at']}
                    # Explicit auditor rollback tolerates a later ready alias.
                    direct=copy.deepcopy(db)
                    self.assertEqual(s.restore_live_exclusion(direct,key,proof['receipt'],reason='audited fact'),1)
                    self.assertEqual(direct['alias']['state'],'ready')
                    p.atomic_save(state/'queue.json',db)
                    with patch.object(p,'classify',side_effect=AssertionError('unexpected paid classification')):
                        m=p.run(state,collect=False,allow_ai=False,now=datetime(2026,12,30,12,41,tzinfo=timezone.utc))
                    out=json.loads((state/'queue.json').read_text())
                    self.assertEqual(m['title_screen_alias_reopened_rows'],1)
                    self.assertEqual(out['0']['state'],'ready')
                    self.assertEqual(out['alias']['state'],'ready')
                    self.assertEqual(out['0'][s.LIVE_QUEUE_FIELD]['receipt'],proof['receipt'])
                    self.assertEqual(out['0'][s.LIVE_QUEUE_FIELD]['decision'],proof['decision'])
                    self.assertEqual(out['0'][s.LIVE_QUEUE_FIELD]['outcome'],'restored')
                    self.assertFalse(s._live_eligible([out['0'],out['alias']]))
                    self.assertEqual(s.reopen_later_aliases(out),0)
                    self.assertEqual(m['published_updates'],0)
                finally:os.chdir(old)

    def test_old_inherited_exclusion_without_receipt_reopens(self):
        db,q=setup(8)
        with tempfile.TemporaryDirectory() as d:
            s.run_live(d,db,list(db.items()),ask=answer,persist=lambda:None,body_loader=q.get,stamp='2026-12-30T11:41:00+00:00')
            v=db['0'];proof=copy.deepcopy(v[s.LIVE_QUEUE_FIELD])
            db['alias']={'row':dict(v['row'],title='事故被害のキャンペーン情報'),'state':'excluded','reason':s.LIVE_REASON,'body_key':v['body_key']}
            self.assertEqual(s.reopen_later_aliases(db),2)
            self.assertEqual([db[k]['state'] for k in ('0','alias')],['ready','ready'])
            self.assertEqual(db['0'][s.LIVE_QUEUE_FIELD]['receipt'],proof['receipt'])
            self.assertEqual(db['alias'][s.LIVE_QUEUE_FIELD]['outcome'],'restored_missing_receipt')
            self.assertNotIn('receipt',db['alias'][s.LIVE_QUEUE_FIELD])
            self.assertEqual(s.reopen_later_aliases(db),0)
