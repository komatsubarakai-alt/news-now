import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
from ai_audit import ResponseJournal
from production_ai import ask
from jma_edition import compact_xml
from jma_warning_guard import warning_statuses,guard_new_candidate

def q_of(*statuses):
    kinds=''.join(f'<Kind><Name>大雪注意報</Name><Code>12</Code><Status>{st}</Status></Kind>' for st in statuses)
    xml='<Report><Control><Title>警報・注意報</Title></Control><Head><InfoType>発表</InfoType></Head><Body><Warning><Item>'+kinds+'<Area><Name>試験地域</Name></Area></Item></Warning></Body></Report>'
    return {'id':'r','feed':'jma_extra','body_kind':'official_xml','source_url':'https://www.data.jma.go.jp/example.xml',
            'rss_title':'気象警報・注意報','date':'2026-12-25T17:00:00+09:00','publisher':'気象庁','body':compact_xml(xml),'case_candidates':[]}
A={'category':'災害','route':'new_candidate','source':'sufficient','link':'none','progress':'new_event','case_id':'','reason':'AI original'}
class AuditFix(unittest.TestCase):
    def test_release_and_continued_are_not_new(self):
        for sts,route,progress in [(('解除',),'continuation_candidate','changed'),
                                    (('継続','解除'),'continuation_candidate','changed'),
                                    (('継続',),'related_candidate','unchanged'),
                                    (('発表','解除'),'unresolved','unknown'),
                                    (('発表','継続'),'unresolved','unknown')]:
            a,why=guard_new_candidate(q_of(*sts),A)
            self.assertTrue(why);self.assertEqual(a['route'],route);self.assertEqual(a['progress'],progress)
            self.assertEqual(A['route'],'new_candidate')
    def test_issue_only_and_non_jma_not_suppressed(self):
        for sts in [('警報から注意報',),('警報から注意報','継続','解除')]:
            answer,why=guard_new_candidate(q_of(*sts),A)
            self.assertEqual(answer['route'],'continuation_candidate')
            self.assertEqual(why,'jma_warning_downgrade_not_new')
        self.assertEqual(guard_new_candidate(q_of('警報から注意報','発表'),A)[1],'jma_warning_mixed_state')
        self.assertEqual(guard_new_candidate(q_of('発表'),A),(A,None))
        self.assertEqual(guard_new_candidate(q_of('解除')|{'feed':'egov_list'},A),(A,None))
        self.assertEqual(guard_new_candidate(q_of('解除'),A|{'route':'continuation_candidate'})[1],None)
        self.assertEqual(guard_new_candidate(q_of(),A),(A,None))
    def test_journal_preserves_all_stages_and_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            persisted=[];j=ResponseJournal(Path(d),lambda:persisted.append(1),run_id='123',attempt='1')
            for name,stage in [('rss_trial_v4','classification'),('rss_pair_comparison','comparison'),('','tracking')]:
                request={'input':'private source','text':{'format':{'name':name}},'instructions':'private prompt'}
                response={'status':'incomplete','output':[{'type':'message','content':[]}]}
                j.record(request,response)
                f=sorted(j.directory.glob('*.json'))[-1];x=json.loads(f.read_text())
                self.assertEqual(x['stage'],stage);self.assertEqual(x['response'],response);self.assertEqual(x['request'],request)
            self.assertEqual(j.sequence,3);self.assertEqual(len(persisted),3)
    def test_failed_audit_does_not_claim_saved_or_skip_settlement(self):
        result={'status':'incomplete'}
        with tempfile.TemporaryDirectory() as d:
            j=ResponseJournal(Path(d),lambda:(_ for _ in ()).throw(RuntimeError('persist failed')),run_id='1',attempt='1')
            with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('production_ai.reserve',return_value='r'),patch('production_ai.settle') as settle:
                with self.assertRaisesRegex(RuntimeError,'persist failed'):
                    ask({'model':p.c.entry.MODEL,'input':'source'},provider=lambda *a:result,audit=j.record)
                settle.assert_called_once_with('r',result);self.assertEqual(j.sequence,0)
    def test_incomplete_response_archived_before_validation(self):
        result={'status':'incomplete'};called=[]
        with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('production_ai.reserve',return_value='r'),patch('production_ai.settle',side_effect=lambda *_:called.append('settled')):
            with self.assertRaisesRegex(ValueError,'incomplete_response'):
                ask({'model':p.c.entry.MODEL,'input':'source'},provider=lambda *a:result,audit=lambda req,res:called.append(('audit',res,req.get('store'))))
        self.assertEqual(called,[('audit',result,False),'settled'])
    def test_historical_correction_durable_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);q=q_of('解除');key=p.archive(state,q)
            event={'event_id':'wrong','event_name':'誤新規','articles':[{'verified_body_key':key,'url':q['source_url']}],'article_count':1,'lifecycle':'active'}
            other={'event_id':'other','articles':[]}
            original=copy.deepcopy(event)
            db={'one':{'body_key':key,'state':'accepted','event_id':'wrong','answer':copy.deepcopy(A),'raw_answer':{'relation':'first_report'}}}
            events=[event,other];public=[copy.deepcopy(event),copy.deepcopy(other)];outbox={'wrong':{'event':copy.deepcopy(event),'base_digest':p._hash(None),'status':'prepared'}}
            with patch.object(p,'AUDITED_WRONG_BODIES',{key}),patch.object(p,'AUDITED_PUBLIC_EVENT','wrong'),patch.object(p,'AUDITED_PUBLIC_BODY',key):
                self.assertEqual(p.apply_audit_corrections(state,db,events,public,outbox),(1,1))
                self.assertEqual(db['one']['raw_answer'],{'relation':'first_report'});self.assertEqual(db['one']['previous_normalized_answer'],A)
                self.assertEqual(db['one']['answer']['progress'],'changed');self.assertEqual(db['one']['state'],'review')
                self.assertEqual(events[0]['publication_status'],'held');self.assertEqual(public,[other]);self.assertEqual(outbox['wrong']['status'],'withdrawn_editorial')
                self.assertEqual(p.apply_outbox(events,public,outbox),0)
                self.assertEqual(p.apply_audit_corrections(state,db,events,public,outbox),(0,0))
                # Simulated interrupted public save must be fixed on retry.
                self.assertEqual(p.apply_audit_corrections(state,db,events,[original,other],outbox),(0,1))
                self.assertEqual(events[1],other)
    def test_tracking_gate_does_not_call_model_for_unlinked_release(self):
        with tempfile.TemporaryDirectory() as d:
            result=p.update_candidate(q_of('解除'),A,[],Path(d),lambda _:self.fail('unlinked release should not call tracking'),p.datetime.now(p.timezone.utc))
            self.assertEqual(result,(None,'prior_case_missing'))
if __name__=='__main__':unittest.main()
