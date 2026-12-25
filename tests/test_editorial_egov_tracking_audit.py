import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p

class Tests(unittest.TestCase):
    def test_exact_tracking_requeue_once(self):
        key='027ead206b792a10dc9254432e65e65a2bf67b534c3891f53a4077547490adb4'
        q={'source_url':'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCMMSTDETAIL&id=141000253&Mode=0',
           'body_kind':'publisher_article_body','rss_title':'架空の制度の御意見の募集について','body':'案件番号 141000253 定めようとする命令などの題名 架空の自治体情報システム基準 根拠法令条項 架空法',
           'feed':'egov_list','publisher':'e-Gov','date':'2026-12-23T00:00:00+09:00'}
        row={'body_key':key,'state':'review','reason':'tracking_uncertain','first_seen_at':'original','answer':{'route':'new_candidate','category':'政策・制度'},'raw_answer':{'original':True}}
        req={'current_article':p.source_full(p.event_article(q)),'existing_events':[],'route':'new_candidate','category':'政策・制度'}
        raw={'relation':'new_event','confidence':'low','schedules':[{'date':'2027-01-06','status':'募集締切'}]}
        record={'run_id':'51824374999','attempt':'1','sequence':14,'stage':'tracking','request':{'input':json.dumps(req)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps(raw)}]}]}}
        with tempfile.TemporaryDirectory() as d,patch.object(p,'body',return_value=q):
            state=Path(d);f=state/'ai_audit'/'51824374999-1'/'0014-test.json';f.parent.mkdir(parents=True);f.write_text(json.dumps(record))
            db={'row':copy.deepcopy(row)}
            self.assertEqual(p.requeue_audited_egov_tracking(state,db),1)
            self.assertEqual(db['row']['state'],'classified')
            self.assertEqual(db['row']['first_seen_at'],'original')
            self.assertEqual(db['row']['raw_answer'],row['raw_answer'])
            self.assertEqual(db['row']['answer'],row['answer'])
            self.assertEqual(p.requeue_audited_egov_tracking(state,db),0)
            for mutated in (dict(row,editorial_correction='protected'),dict(row,state='accepted',event_id='x'),dict(row,reason='unresolved')):
                self.assertEqual(p.requeue_audited_egov_tracking(state,{'row':mutated}),0)
            req['current_article']['description']='different';record['request']['input']=json.dumps(req);f.write_text(json.dumps(record))
            self.assertEqual(p.requeue_audited_egov_tracking(state,{'row':copy.deepcopy(row)}),0)
    def test_prompt_not_force_confidence(self):
        q={'source_url':'https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCMMSTDETAIL&id=141000253&Mode=0','rss_title':'架空意見募集','body':'意見募集開始','feed':'egov_list','publisher':'e-Gov','date':'2026-12-23T00:00:00+09:00'}
        calls=[]
        p.edit_report(q,{'route':'new_candidate','category':'政策・制度'},[],lambda args:calls.append(args) or {})
        self.assertIn('既存案件がないこと自体を低確度の理由にしない',calls[0]['instructions'])
        self.assertIn('推測で確度や掲載可否を上げない',calls[0]['instructions'])
        self.assertIn('schedulesを空配列',calls[0]['instructions'])
