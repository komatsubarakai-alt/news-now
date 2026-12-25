"""Structured v4 calls paid under the existing shared production ledger."""
import os,json
from api import http_api,dump
from ai_cost_control import reserve,settle,ledger,BudgetExceeded,MODEL,now,json_answer
def ask(args,provider=http_api,*,audit=None):
 if args.get('model')!=MODEL:raise BudgetExceeded('unpriced_model')
 limit=int(os.environ.get('AI_MAX_OUTPUT_TOKENS','1200'))
 if not 1<=limit<=3500:raise BudgetExceeded('invalid_output_limit')
 body=dict(args,store=False,service_tier='default',max_output_tokens=limit)
 key=os.environ.get('OPENAI_API_KEY')
 if not key:raise BudgetExceeded('api_credential_missing')
 reservation=reserve(dump(body),MODEL,limit)
 try:
  result=provider(key,'/v1/responses',body)
 except RuntimeError as e:
  info=str(e).split('|')
  if len(info)>=3 and info[0]=='provider_http':
   with ledger() as state:
    if info[2] in {'insufficient_quota','credit_balance_exhausted','organization_spend_limit_exceeded','project_spend_limit_exceeded','organization_usage_limit_exceeded'}:
     state['billing_blocked']={'code':info[2],'at':now().isoformat()}
    if info[1]=='429':state['run']['rate_blocked']=True
  raise
 try:
  if audit is not None:audit(body,result)
 finally:
  settle(reservation,result)
 if result.get('status')=='incomplete':raise ValueError('incomplete_response')
 return json_answer(result)
