import copy,json,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import classifier_v4 as c

class FourthInitialAudit(unittest.TestCase):
 def test_prompt_consistency(self):
  for proof in ('事件・事故ではない','事故による救急搬送速報','児童クラブ・施設・補助金','発表と解除が混在','一時的な代替販売'):
   self.assertIn(proof,c.SINGLE_PROMPT)
 def test_exact_repair_and_exclusion_history(self):
  with tempfile.TemporaryDirectory() as d:
   s=Path(d);folder=s/'ai_audit'/(p._FOURTH_INITIAL_RUN+'-1');folder.mkdir(parents=True)
   now=datetime(2026,12,27,tzinfo=timezone.utc)
   db={}
   specs=[(5,'ebetsu_city','冬季の省エネルギー','取組について決定されました。','policy_milestone','対象外','not_applicable','review'),
          (8,'ebetsu_city','放課後児童クラブへの入会申込','毎年度ごとに入会申込が必要','ordinary_recruitment','対象外','not_applicable','excluded'),
          (16,'sapporo_city','雪道の自己転倒','雪道の自己転倒による救急搬送件数(速報) 令和8年12月25日','prior_report','災害','prior_context','review')]
   for seq,feed,title,body,basis,cat,rel,st in specs:
    q={'source_url':f'https://example.test/{seq}','date':'2026-12-26T00:00:00+09:00','rss_title':title,'body':body,'feed':feed,'id':f'r{seq}','publisher':'市'}
    key=p.archive(s,q);raw={'fact_basis':basis,'category':cat,'relation':rel,'case_id':''}
    db[str(seq)]={'state':st,'raw_answer':copy.deepcopy(raw),'answer':{'route':'unresolved'},'body_key':key}
    p.atomic_save(folder/f'{seq:04d}-test.json',{'run_id':p._FOURTH_INITIAL_RUN,'attempt':'1','sequence':seq,'stage':'classification','request':{'input':json.dumps(q,ensure_ascii=False)},'response':{'output':[{'content':[{'type':'output_text','text':json.dumps({q['id']:raw},ensure_ascii=False)}]}]}})
   prev=copy.deepcopy(db)
   self.assertEqual(p.repair_fourth_initial_route_audit(s,db,now,'new'),3)
   self.assertEqual([db[str(x)]['state'] for x in (5,8,16)],['ready','excluded','ready'])
   self.assertEqual(db['8']['fourth_initial_route_audit']['corrected_fact_basis'],'routine_notice')
   for k,v in prev.items():self.assertEqual(db[k]['raw_answer'],v['raw_answer'])
   self.assertEqual(p.repair_fourth_initial_route_audit(s,db,now,'new'),0)
   # Changed raw answer is never silently reprocessed.
   prev['5']['raw_answer']['category']='政策・制度'
   self.assertEqual(p.repair_fourth_initial_route_audit(s,prev,now,'new'),2)
   self.assertEqual(prev['5']['state'],'review')
if __name__=='__main__':unittest.main()
