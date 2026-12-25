import copy,json,tempfile,unittest,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class AuditTests(unittest.TestCase):
    def test_exact_public_correction_preserves_identity_history_and_raw(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);now=datetime(2026,12,26,1,tzinfo=timezone.utc)
            url='https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id=225026067&Mode=1'
            title='「監査基準の改訂に関する意見書」の公表について'
            q={'id':'r01','feed':'egov_result','body_kind':'publisher_article_body','publisher':'e-Gov','source_url':url,'source_refs':[url],'rss_title':title,'date':'2026-12-23T00:00:00+09:00','body':title+' 案件番号 225026067 定めようとする命令などの題名 監査基準の改訂について 根拠法令条項 ー 命令等の公布日 2026年12月23日 提出意見数 30'}
            key=p.archive(state,q);eid='test-event'
            old='意見募集結果公表・決定待ち';new='意見募集結果公表・公布済み'
            private={'event_id':eid,'event_name':title,'category':'政策・制度','article_count':1,'articles':[p.event_article(q)],'current_stage':old,'summary':'公表された。','latest':'公表された。','next_watch':'確認する。','progress_history':[],'lifecycle':'active'}
            public=p.public_event(private);events=[copy.deepcopy(public)];visible=[copy.deepcopy(public)];out={eid:{'status':'confirmed','event':copy.deepcopy(public)}}
            db={'r':{'state':'accepted','body_key':key,'event_id':eid,'raw_answer':{'original':True}}}
            p.atomic_save(state/'tracking'/ (eid+'.json'),private) if (state/'tracking').exists() else ((state/'tracking').mkdir(),p.atomic_save(state/'tracking'/(eid+'.json'),private))
            folder=state/'ai_audit'/'51846645145-1';folder.mkdir(parents=True)
            r={'run_id':'51846645145','attempt':'1','sequence':8,'stage':'tracking','request':{'input':json.dumps({'current_article':p.source_full(p.event_article(q))},ensure_ascii=False)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps({'relation':'new_event','current_stage':old},ensure_ascii=False)}]}]}}
            p.atomic_save(folder/'0008-one.json',r)
            spec=(8,key,eid,'225026067',('命令等の公布日 2026年12月23日','提出意見数 30'),{'current_stage':(old,new)})
            self.assertEqual(p.correct_verified_tracking_event(state,db,events,visible,out,spec,now),1)
            self.assertEqual(visible[0]['current_stage'],new);self.assertEqual(visible[0]['event_id'],eid)
            self.assertEqual(visible[0]['articles'],public['articles']);self.assertEqual(visible[0]['progress_history'],[])
            self.assertEqual(db['r']['raw_answer'],{'original':True});self.assertEqual(out[eid]['base_digest'],p._hash(public))
            self.assertEqual(p.correct_verified_tracking_event(state,db,events,visible,out,spec,now),0)
            saved=p.load(state/'tracking'/(eid+'.json'),{});self.assertEqual(saved['editorial_audit_history'][0]['before']['current_stage'],old)
            self.assertNotIn('editorial_audit_history',visible[0])

    def test_verified_promulgation_stage_guard(self):
        q={'feed':'egov_result','body_kind':'publisher_article_body','source_url':'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id=225026067&Mode=1','rss_title':'監査基準の改訂','body':'案件番号 225026067 命令等の公布日 2026年12月23日'}
        now=datetime(2026,12,26,1,tzinfo=timezone.utc)
        self.assertEqual(p.egov_promulgation_guard(q,{'current_stage':'意見募集結果公表・決定待ち'},now),'egov_promulgated_stage_conflict')
        self.assertEqual(p.egov_promulgation_guard(q,{'current_stage':'意見募集結果公表・公布済み'},now),None)
        future=dict(q,body='案件番号 225026067 命令等の公布日 2027年1月1日')
        self.assertEqual(p.egov_promulgation_guard(future,{'current_stage':'決定待ち'},now),None)


    def test_operator_verified_policy_candidate_uses_existing_publication_gate(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);now=datetime(2026,12,26,1,tzinfo=timezone.utc)
            title='議会制度の改正に関する意見募集結果について'
            url='https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&id=123456789&Mode=1'
            q={'id':'r01','feed':'egov_result','body_kind':'publisher_article_body','publisher':'e-Gov','source_url':url,'source_refs':[url],'rss_title':title,'date':'2026-12-25T00:00:00+09:00','body':title+' 案件番号 123456789 結果の公示日 2026年12月25日 提出意見数 3'}
            key=p.archive(state,q);db={'x':{'state':'review','reason':'event_name_unproved','body_key':key,'raw_answer':{'old':True}}};e=[];public=[];out={}
            spec=(key,'123456789','event_name_unproved',('提出意見数 3',),'議会制度の改正','意見募集結果公表','意見募集結果が公示され、提出意見は3件だった。','今後の決定を確認する。')
            self.assertEqual(p.operator_verified_policy(state,db,e,public,out,now,[spec]),1)
            self.assertEqual(db['x']['state'],'accepted');self.assertEqual(db['x']['raw_answer'],{'old':True})
            self.assertEqual(public[0]['articles'][0]['url'],url)
            self.assertEqual(p.operator_verified_policy(state,db,e,public,out,now,[spec]),0)
