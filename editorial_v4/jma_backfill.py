"""One finite operator-approved private backfill; normal writers remain independent.

Fetch only the fixed older JMA cohort into a separate branch of the verified
private state repository. No AI key and no public content. Existing ordinary
workers import verified immutable batches without writing to the intake branch.
"""
import os,json,time,hashlib,copy
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
from urllib.parse import urlsplit
from personal_reader import PersonalReader
from personal_sources import verified_detail
from jma_edition import compact_xml,root_of,child,val
from jma_system import FEEDS,product
from source_first import time_of
from connected_cases import CaseSearch
from state_repo import checkout,commit,git
from tracking_v1 import atomic_save

BRANCH='newsnow-jma-backfill-20261226'
BASELINE='2026-12-25T20:16:22.768721+00:00'
DEADLINE='2026-12-26T08:25:00+00:00'
DIR='newsnow-v4/jma_backfill_inbox'
VERSION=1
COHORT_COUNT=5413
COHORT_HASH="f66652b74ab265d25427fabffdcefe7d80fdfee36fd85c1fa779cea81c66a155"
WAITING={"waiting_body","ready","classified","review"}
TOTAL_REQUESTS=6600
BATCH=100
MAX_REQUESTS=120
BURST_REQUESTS=600

def canonical(obj):
 return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(obj):return hashlib.sha256(canonical(obj).encode()).hexdigest()
def edition(row):
 # Existing queue uses personal_pipeline._hash (sorted canonical JSON).
 from personal_pipeline import _hash
 return _hash([row.get(x) for x in ('feed','url','title','date','summary')])
def utc():return datetime.now(timezone.utc)
def read(path,default=None):return json.loads(path.read_text()) if path.exists() else default
def eligible(v):
 r=v.get('row',{})
 first=time_of(v.get('first_seen_at'))
 return v.get('state')=='waiting_body' and r.get('feed') in FEEDS and product(r.get('feed'),r.get('url')) and first and first<=time_of(BASELINE)

class JMAOnlyReader(PersonalReader):
 def __init__(self,max_requests,pacer,*,sleep=time.sleep,clock=time.monotonic,opener=None):
  super().__init__(max_requests=max_requests,live=True,opener=opener,sleep=sleep)
  self.pacer=pacer;self.clock=clock
 def _request(self,url,limit):
  if urlsplit(url).netloc!='www.data.jma.go.jp':return 0,{},b''
  if self.left<=0:return 0,{},b''
  if self.pacer.get('last') is not None:
   delay=2-(self.clock()-self.pacer['last'])
   if delay>0:self.sleep(delay)
  self.pacer['last']=self.clock()
  return super()._request(url,limit)

def source_payload(row,verified,full,case_search):
 root=root_of(full);ctl,head=child(root,'Control'),child(root,'Head')
 if ctl is None or head is None:raise ValueError('jma_identity_missing')
 title=val(ctl,'Title');dt=time_of(val(ctl,'DateTime'));feed_dt=time_of(row.get('date'))
 # Capture even unusual XML only as unverified review, never auto-publish.
 exact=title==row['title'] and dt is not None and feed_dt is not None and abs((dt-feed_dt).total_seconds())<=120
 q={'id':'jma_backfill_'+edition(row)[:24],'feed':verified['feed'],'publisher':'気象庁','rss_title':verified['title'],
    'date':time_of(verified['date']).isoformat(),'source_url':verified['url'],'body':compact_xml(full),'body_kind':'official_xml',
    'source_refs':verified.get('source_refs',[verified['url']]),'date_kind':verified.get('date_kind','published_or_feed_timestamp'),
    'case_candidates':[{k:c[k] for k in ('id','title','previous_headline','previous_published')} for c in case_search(verified['title'],verified['date'])]}
 return q,exact

def failure_reason(reader,url,exc):
 reason=reader.failure_reason.get(url,'')
 if reason in ('rate_limited','server_retry_after','http_403') or reason.startswith('robots_'):return reason
 if reader.failure_status.get(url) in (404,410):return 'source_link_gone_http_'+str(reader.failure_status[url])
 return (reason if reason and reason!='http_200' else str(exc))[:120] or 'unknown_body_failure'

def blocked(reason):return reason in ('rate_limited','server_retry_after','http_403') or reason.startswith('robots_')

def manifest_stats(m):
 c=Counter(m['attempted'].values())
 return {'baseline':m['baseline'],'deadline':m['deadline'],'state':m['state'],'cohort':len(m['keys']),'attempted':len(m['attempted']),
         'remaining':len(m['keys'])-len(m['attempted']),'source_results':dict(c),'requests':m['requests'],'updated_at':m['updated_at']}

def valid_manifest(m):
 if (not isinstance(m,dict) or m.get('version')!=VERSION or m.get('baseline')!=BASELINE or m.get('deadline')!=DEADLINE
   or m.get('state') not in ('active','complete','stopped','expired') or not isinstance(m.get('keys'),list)
   or len(m['keys'])!=len(set(m['keys'])) or not isinstance(m.get('attempted'),dict)
   or not set(m['attempted'])<=set(m['keys']) or not all(isinstance(k,str) and len(k)==64 for k in m['keys'])
   or not isinstance(m.get('original_keys'),list) or len(m['original_keys'])!=len(set(m['original_keys'])) or not set(m['keys'])<=set(m['original_keys'])
   or not isinstance(m.get('requests'),int) or not 0<=m['requests']<=TOTAL_REQUESTS):raise ValueError('backfill_manifest_invalid')
 return m

def initial_manifest(db):
 keys=[k for k,v in db.items() if eligible(v) and k==edition(v['row'])]
 # Old records expire first. Exact rows and clocks remain unaltered.
 keys.sort(key=lambda k:(time_of(db[k]['row']['date']) or datetime.max.replace(tzinfo=timezone.utc),k))
 original=sorted(k for k,v in db.items() if v.get('state') in WAITING and v.get('row',{}).get('feed') in FEEDS and (t:=time_of(v.get('first_seen_at'))) and t<=time_of(BASELINE))
 return {'version':VERSION,'baseline':BASELINE,'deadline':DEADLINE,'state':'active','keys':keys,'original_keys':original,'attempted':{},'requests':0,'updated_at':utc().isoformat()}

def write_batch(directory,manifest,records):
 # Shard large batches before GitHub's file limit. Full original body is
 # not truncated, even when the model limit is smaller than the XML.
 if records:
  folder=directory/'snapshots';folder.mkdir(parents=True,exist_ok=True)
  chunks=[];chunk=[];size=0
  for rec in records:
   n=len(canonical(rec).encode())
   if chunk and size+n>8_000_000:chunks.append(chunk);chunk=[];size=0
   chunk.append(rec);size+=n
  if chunk:chunks.append(chunk)
  for chunk in chunks:
   packet={'version':VERSION,'baseline':BASELINE,'sequence':len(manifest['attempted']),'records':chunk}
   payload=canonical(packet).encode();key=hashlib.sha256(payload).hexdigest()
   path=folder/(key+'.json')
   if path.exists() and path.read_bytes()!=payload:raise ValueError('backfill_snapshot_collision')
   if not path.exists():path.write_bytes(payload)
 atomic_save(directory/'manifest.json',manifest)

def fetch_batch(db,m,reader,case_search,now=utc):
 rec=[]
 for k in [x for x in m['keys'] if x not in m['attempted']][:BATCH]:
  if reader.left<=0 or now()>=time_of(DEADLINE):break
  v=db.get(k);row=v.get('row',{}) if v else {}
  if not v or not eligible(v) or edition(row)!=k:
   # Fixed cohort originally checked. A changed/missing row never gets a
   # fabricated success; existing ordinary worker may already have it.
   m['attempted'][k]='cohort_row_unavailable';rec.append({'key':k,'result':'cohort_row_unavailable'});continue
  try:
   verified,full=verified_detail(row,reader);q,exact=source_payload(row,verified,full,case_search)
   result='body_verified' if exact else 'body_identity_review'
   rec.append({'key':k,'result':result,'source':row['url'],'body_sha256':hashlib.sha256(q['body'].encode()).hexdigest(),'q':q})
  except Exception as exc:
   result=failure_reason(reader,row['url'],exc)
   if result=='request_budget_exhausted':break
   if blocked(result):
    m['state']='stopped';m['stop_reason']=result
    rec.append({'key':k,'result':result,'source':row['url']});m['attempted'][k]=result;break
   rec.append({'key':k,'result':result,'source':row['url']})
  m['attempted'][k]=result
 m['requests']+=MAX_REQUESTS-reader.left if getattr(reader,'_backfill_limit',MAX_REQUESTS)==MAX_REQUESTS else reader._backfill_limit-reader.left
 m['updated_at']=now().isoformat()
 if len(m['attempted'])==len(m['keys']) and m['state']=='active':m['state']='complete'
 elif m['state']=='active' and (m['requests']>=TOTAL_REQUESTS or now()>=time_of(DEADLINE)):
  m['state']='expired';m['stop_reason']='request_or_time_limit'
 return rec

def execute(token,root):
 dst,main=checkout(root,token);state=dst/'newsnow-v4';db=read(state/'queue.json',{})
 if not isinstance(db,dict):raise ValueError('queue_invalid')
 existing=git(['ls-remote','origin','refs/heads/'+BRANCH],cwd=dst,token=token)
 if existing:
  git(['fetch','--depth','1','origin','refs/heads/'+BRANCH],cwd=dst,token=token)
  git(['checkout','-b',BRANCH,'FETCH_HEAD'],cwd=dst)
  directory=dst/DIR;m=valid_manifest(read(directory/'manifest.json'))
  # A resumed fetch run reads exactly the original queue snapshot in branch.
  db=read(dst/'newsnow-v4'/'queue.json',{})
 else:
  git(['checkout','-b',BRANCH],cwd=dst);directory=dst/DIR;directory.mkdir(parents=True,exist_ok=True)
  m=initial_manifest(db)
  if len(m['original_keys'])!=COHORT_COUNT or digest(m['original_keys'])!=COHORT_HASH:raise ValueError('original_waiting_cohort_changed')
  write_batch(directory,m,[]);commit(dst,BRANCH,token)
 if not m['keys']:
  m['state']='complete';m['updated_at']=utc().isoformat();write_batch(directory,m,[]);commit(dst,BRANCH,token);return manifest_stats(m)
 case_search=CaseSearch(read(Path('events.json'),[]));pacer={}
 # Short runner slices refresh the existing installation credential before
 # its one-hour validity expires. The finite manifest and branch persist.
 burst_end=min(TOTAL_REQUESTS,m['requests']+BURST_REQUESTS)
 start=time.monotonic()
 while m['state']=='active' and utc()<time_of(DEADLINE) and m['requests']<burst_end and time.monotonic()-start<32*60:
  limit=min(MAX_REQUESTS,burst_end-m['requests']);reader=JMAOnlyReader(limit,pacer);reader._backfill_limit=limit
  rec=fetch_batch(db,m,reader,case_search);write_batch(directory,m,rec);commit(dst,BRANCH,token)
  print(json.dumps(manifest_stats(m),ensure_ascii=False),flush=True)
  if not rec and m['state']=='active':
   m['state']='stopped';m['stop_reason']='no_progress';break
 if m['state']=='active' and (m['requests']>=TOTAL_REQUESTS or utc()>=time_of(DEADLINE)):
  m['state']='expired';m['stop_reason']='request_or_time_limit'
 m['updated_at']=utc().isoformat();write_batch(directory,m,[]);commit(dst,BRANCH,token)
 return manifest_stats(m)

def validate_packet(packet,manifest):
 if packet.get('version')!=VERSION or packet.get('baseline')!=BASELINE or not isinstance(packet.get('records'),list) or len(packet['records'])>BATCH:raise ValueError('backfill_snapshot_invalid')
 keys=[r.get('key') for r in packet['records']]
 if len(keys)!=len(set(keys)) or not set(keys)<=set(manifest['keys']):raise ValueError('backfill_snapshot_cohort_mismatch')
 for r in packet['records']:
  if manifest['attempted'].get(r['key'])!=r.get('result'):raise ValueError('backfill_snapshot_result_mismatch')
  if r.get('result') in ('body_verified','body_identity_review'):
   q=r.get('q',{})
   if q.get('feed') not in FEEDS or q.get('publisher')!='気象庁' or q.get('body_kind')!='official_xml' or q.get('source_url')!=r.get('source') or not product(q.get('feed'),q.get('source_url')) or not isinstance(q.get('body'),str) or hashlib.sha256(q['body'].encode()).hexdigest()!=r.get('body_sha256'):raise ValueError('backfill_payload_invalid')

def import_packet(packet,manifest,state,db,archive):
 validate_packet(packet,manifest)
 counts=Counter()
 for r in packet['records']:
  v=db.get(r['key'])
  if not v or v['state']!='waiting_body':counts['already_processed']+=1;continue
  row=v['row']
  if edition(row)!=r['key'] or row.get('feed') not in FEEDS or (r.get('source') and r['source']!=row.get('url')):raise ValueError('backfill_existing_row_mismatch')
  result=r['result']
  v['jma_backfill']={'result':result,'at':manifest['updated_at']}
  if result in ('body_verified','body_identity_review'):
   q=r['q']
   if q['rss_title']!=row['title'] or q['feed']!=row['feed'] or time_of(q['date'])!=time_of(row['date']):raise ValueError('backfill_exact_source_mismatch')
   key=archive(state,q);v.update(body_key=key,state='ready' if result=='body_verified' else 'review')
   if result=='body_identity_review':v['reason']='jma_backfill_identity_uncertain'
   counts[result]+=1
  else:
   # An unsuccessful attempt is not a resolved article.
   counts['failed']+=1
   v['reason']='jma_backfill_'+result
 return dict(counts)

def sync(dst,token,state,db,archive):
 existing=git(['ls-remote','origin','refs/heads/'+BRANCH],cwd=dst,token=token)
 if not existing:return {'state':'not_started'}
 remote_sha=existing.split()[0]
 ledger_path=state/'jma_backfill_import_state.json'
 old=read(ledger_path,{'received':[],'remote_sha':''})
 if not isinstance(old,dict) or not isinstance(old.get('received'),list):raise ValueError('backfill_import_ledger_invalid')
 if old.get('remote_sha')==remote_sha:return old.get('summary',{'state':'not_started'})|{'imported_this_run':{}}
 git(['fetch','--depth','1','origin','refs/heads/'+BRANCH],cwd=dst,token=token)
 # Only a tree reached via the already-verified private repository token.
 head=git(['rev-parse','FETCH_HEAD'],cwd=dst)
 m=valid_manifest(json.loads(git(['show','FETCH_HEAD:'+DIR+'/manifest.json'],cwd=dst)))
 if len(m['original_keys'])!=COHORT_COUNT or digest(m['original_keys'])!=COHORT_HASH:raise ValueError('original_waiting_cohort_invalid')
 paths=git(['ls-tree','-r','--name-only','FETCH_HEAD','--',DIR+'/snapshots'],cwd=dst).splitlines()
 received=set(old['received']);counts=Counter()
 for path in paths:
  key=Path(path).stem
  if key in received:continue
  if not path.endswith('.json') or len(key)!=64:raise ValueError('backfill_path_invalid')
  raw=git(['show','FETCH_HEAD:'+path],cwd=dst)
  if hashlib.sha256(raw.encode()).hexdigest()!=key:raise ValueError('backfill_snapshot_hash_mismatch')
  packet=json.loads(raw);counts.update(import_packet(packet,m,state,db,archive));received.add(key)
 summary=manifest_stats(m)|{'imported_this_run':dict(counts),'snapshots_received':len(received)}
 # Save progress record and cohort reservation locally; ordinary workers
 # commit with their existing lock. No public source text or URL.
 atomic_save(state/'queue.json',db)
 atomic_save(state/'jma_backfill_control.json',{'state':m['state'],'keys':m['keys'],'original_keys':m['original_keys'],'attempted':list(m['attempted']),'updated_at':m['updated_at'],'deadline':DEADLINE})
 atomic_save(ledger_path,{'received':sorted(received),'remote_sha':head,'summary':summary})
 return summary

def cohort_status(state,db):
 control=read(state/'jma_backfill_control.json',{})
 keys=control.get('original_keys')
 if not isinstance(keys,list) or len(keys)!=COHORT_COUNT or digest(keys)!=COHORT_HASH:
  return {'state':'not_established','expected':COHORT_COUNT}
 counts=Counter();fail=Counter();review=Counter();ai_entered=0
 for k in keys:
  v=db.get(k)
  if not v:counts['missing']+=1;continue
  st=v.get('state')
  if st=='accepted':
   counts['published_without_ai' if v.get('jma_system_publication') else 'published_with_ai']+=1
  elif st=='jma_system_tracked':counts['machine_tracked_private']+=1
  elif st=='jma_routine':counts['routine_forecast_archived']+=1
  elif st=='excluded':counts['excluded']+=1
  elif st=='waiting_body':
   counts['waiting_body']+=1
   f=v.get('jma_backfill',{}).get('result')
   if f and f not in ('body_verified','body_identity_review'):fail[f]+=1
  elif st=='ready':counts['waiting_ai']+=1
  elif st=='classified':counts['waiting_followup']+=1
  elif st=='review':
   counts['review']+=1;review[v.get('reason','unknown')]+=1
  else:counts['unknown']+=1
  if v.get('jma_ai_ever') or v.get('jma_ai_lane') or v.get('raw_answer') or v.get('answer') or st in ('ready','classified') or st=='accepted' and not v.get('jma_system_publication'):
   ai_entered+=1
 for k in ('published_without_ai','published_with_ai','machine_tracked_private','routine_forecast_archived','excluded','waiting_body','waiting_ai','waiting_followup','review','missing','unknown'):counts.setdefault(k,0)
 remain=sum(counts[k] for k in ('waiting_body','waiting_ai','waiting_followup','review','missing','unknown'))
 keyset=set(keys)
 others=[v for k,v in db.items() if k not in keyset and v.get('row',{}).get('feed') in FEEDS and (t:=time_of(v.get('first_seen_at'))) and t>time_of(BASELINE)]
 return {'state':'established','baseline':COHORT_COUNT,'remaining':remain,'processed':COHORT_COUNT-remain,
         'outcomes':dict(counts),'ai_entered_cumulative':ai_entered,'source_failed_by_reason':dict(fail),'review_by_reason':dict(review),
         'new_intake':len(others),'new_waiting':sum(v.get('state') in WAITING for v in others)}

def reserved(state):
 p=read(state/'jma_backfill_control.json',{})
 last=time_of(p.get('updated_at'))
 if p.get('state')!='active' or not last or utc()>=time_of(DEADLINE) or utc()-last>timedelta(minutes=20):return set()
 return set(p.get('keys',[]))-set(p.get('attempted',[]))

if __name__=='__main__':
 token=os.environ.pop('NEWS_NOW_STATE_TOKEN','')
 print(json.dumps(execute(token,Path(os.environ['RUNNER_TEMP'])/'news-now-jma-backfill-private'),ensure_ascii=False),flush=True)
