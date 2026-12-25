"""Persistent, non-publishing handoff between source check, Dot, and classifier."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_hex
import sqlite3
from time import time
from urllib.parse import urlsplit

GAPS={'source_unavailable','publisher_unverified','fact_unsupported'}
CLAIM_LEASE=600 # Claim lease only; no automatic replay or repeat searches.
SCHEMA="""CREATE TABLE IF NOT EXISTS evidence_jobs(
 id TEXT PRIMARY KEY, revision TEXT NOT NULL, kind TEXT NOT NULL, claim_key TEXT NOT NULL,
 request TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
 ('READY','CLAIMED','DONE','BLOCKED','SUPERSEDED')),
 created INTEGER NOT NULL, lease_until INTEGER, claim_token TEXT, worker TEXT, receipt TEXT, reason TEXT,
 UNIQUE(revision,kind,claim_key));
CREATE INDEX IF NOT EXISTS ix_evidence_state ON evidence_jobs(state,created,id);
CREATE TABLE IF NOT EXISTS revisions(article_id TEXT PRIMARY KEY, revision TEXT NOT NULL, published TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_outbox(
 id TEXT PRIMARY KEY, evidence_job TEXT NOT NULL UNIQUE REFERENCES evidence_jobs(id),
 message TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('READY','SENDING','SENT','UNKNOWN','SUPERSEDED')));
"""

def encode(obj):
 return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def digest(obj):
 return sha256(encode(obj).encode()).hexdigest()

def checked_time(v):
 d=datetime.fromisoformat(v.replace('Z','+00:00'))
 if d.tzinfo is None:raise ValueError('timezone required')
 return d.astimezone(timezone.utc)

def https(url,domains=None):
 if not isinstance(url,str) or len(url)>4096 or re.search(r'[\s\\\x00-\x1f]',url):raise ValueError('bad URL')
 u=urlsplit(url)
 if u.scheme!='https' or not u.hostname or u.username or u.password or u.port or u.fragment or not u.path.strip('/'):
  raise ValueError('not a public article URL')
 if domains is not None and u.hostname not in domains:raise ValueError('source domain not approved for this request')
 return u.hostname

def bounded(s,n):
 if not isinstance(s,str) or not s.strip() or len(s)>n:raise ValueError('invalid text field')
 return s.strip()

def article(row):
 for k,n in [('id',140),('title',500),('publisher',110)]:
  bounded(row[k],n)
 https(row['url'])
 checked_time(row['published'])
 r=row['edition_digest']
 if not isinstance(r,str) or not re.fullmatch(r'[a-f0-9]{64}',r):raise ValueError('missing edition digest')
 seq=row.get('edition_seq',0)
 if type(seq)!=int or seq<0:raise ValueError('invalid edition sequence')
 return {k:row[k] for k in ('id','title','publisher','url','published','edition_digest')}|{'edition_seq':seq}

class Bridge:
 def __init__(self,path):
  self.path=Path(path)
  with self.db() as c:c.executescript(SCHEMA)

 @contextmanager
 def db(self):
  c=sqlite3.connect(self.path,timeout=10)
  c.row_factory=sqlite3.Row
  try:
   c.execute('PRAGMA foreign_keys=ON');yield c;c.commit()
  except BaseException:
   c.rollback();raise
  finally:c.close()

 def intake(self,a,*,gap=None,claim_key=None,question=None,allowed_domains=(),now=None):
  """Call after system source check. Only known evidence failures can queue."""
  a=article(a)
  if gap is not None and gap not in GAPS:return {'outcome':'not_an_evidence_gap'}
  now=int(time() if now is None else now)
  rev=digest(a)
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   old=c.execute('SELECT * FROM revisions WHERE article_id=?',(a['id'],)).fetchone()
   if old and old['revision']!=rev and (a['edition_seq']<=old['seq'] or checked_time(a['published'])<checked_time(old['published'])):
    return {'outcome':'older_revision_ignored'}
   if old and old['revision']!=rev:
    c.execute("UPDATE evidence_jobs SET state='SUPERSEDED' WHERE revision=? AND state IN ('READY','CLAIMED')",(old['revision'],))
    c.execute("UPDATE ai_outbox SET state='SUPERSEDED' WHERE state='READY' AND evidence_job IN (SELECT id FROM evidence_jobs WHERE revision=?)",(old['revision'],))
   c.execute('INSERT INTO revisions VALUES (?,?,?,?) ON CONFLICT(article_id) DO UPDATE SET revision=excluded.revision,published=excluded.published,seq=excluded.seq',(a['id'],rev,a['published'],a['edition_seq']))
   if gap is None:return {'outcome':'ordinary_classifier','revision':rev}
   key=bounded(claim_key,100)
   request={'article':a,'revision':rev,'gap':gap,'claim_key':key,'question':bounded(question,600),
       'allowed_domains':sorted(set(allowed_domains))}
   if not request['allowed_domains'] or len(request['allowed_domains'])>6:raise ValueError('need one to six specific source domains')
   if any(not re.fullmatch(r'[a-z0-9][a-z0-9.-]*\.[a-z]{2,}',d) for d in request['allowed_domains']):raise ValueError('bad domain')
   ident=digest([rev,gap,key])
   pending=c.execute('SELECT id,state FROM evidence_jobs WHERE revision=? LIMIT 1',(rev,)).fetchone()
   if pending and pending['id']!=ident:return {'outcome':'existing_revision_request','id':pending['id']}
   c.execute("INSERT OR IGNORE INTO evidence_jobs(id,revision,kind,claim_key,request,state,created) VALUES(?,?,?,?,?,'READY',?)",
        (ident,rev,gap,key,encode(request),now))
   row=c.execute('SELECT state,request FROM evidence_jobs WHERE id=?',(ident,)).fetchone()
   if row['request']!=encode(request):raise ValueError('same evidence job cannot silently change question or approved hosts')
   return {'outcome':row['state'],'id':ident}

 def claim(self,worker,*,only_id=None,now=None):
  """One lease per immutable request. Old/unknown jobs are not auto-retried."""
  worker=bounded(worker,100)
  now=int(time() if now is None else now)
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   c.execute("UPDATE evidence_jobs SET state='BLOCKED',reason='lease_expired_no_auto_retry' WHERE state='CLAIMED' AND lease_until<?",(now,))
   row=c.execute("SELECT id,request FROM evidence_jobs WHERE state='READY' AND (? IS NULL OR id=?) ORDER BY created,id LIMIT 1",(only_id,only_id)).fetchone()
   if not row:return None
   token=token_hex(24)
   c.execute("UPDATE evidence_jobs SET state='CLAIMED',claim_token=?,worker=?,lease_until=? WHERE id=?",
        (token,worker,now+CLAIM_LEASE,row['id']))
   return {'id':row['id'],'token':token,**json.loads(row['request'])}

 def finish(self,ident,token,*,proof=None,blocked=None,now=None):
  now=int(time() if now is None else now)
  if (proof is None)==(blocked is None):raise ValueError('finish must record proof or a concrete blocker')
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   state=c.execute("SELECT * FROM evidence_jobs WHERE id=? AND state='CLAIMED' AND claim_token=? AND lease_until>=?",(ident,token,now)).fetchone()
   if not state:return {'outcome':'not_current_claim'}
   q=json.loads(state['request'])
   curr=c.execute('SELECT revision FROM revisions WHERE article_id=?',(q['article']['id'],)).fetchone()
   if not curr or curr['revision']!=q['revision']:return {'outcome':'stale_revision'}
   if proof is None:
    c.execute("UPDATE evidence_jobs SET state='BLOCKED',reason=? WHERE id=?",(bounded(blocked,300),ident))
    return {'outcome':'BLOCKED'}
   receipt=self.check(q,proof,now)
   envelope={'article':q['article'],'article_revision':q['revision'],'evidence_note':receipt,
             'mode':'classify_using_verified_fact','may_publish':False}
   outid=digest(envelope)
   c.execute("UPDATE evidence_jobs SET state='DONE',receipt=? WHERE id=?",(encode(receipt),ident))
   c.execute("INSERT INTO ai_outbox VALUES(?,?,?,'READY')",(outid,ident,encode(envelope)))
   return {'outcome':'DONE','ai_packet':outid}

 @staticmethod
 def check(q,proof,now):
  if any(proof.get(k)!=q[k] for k in ('revision','claim_key')):raise ValueError('receipt must match article revision and exact question')
  domain=https(proof['url'],q['allowed_domains'])
  at=checked_time(proof['observed_at']); pub=checked_time(proof['source_published'])
  if at.timestamp()>now+1 or pub>at:raise ValueError('future observation or inconsistent source date')
  if pub>checked_time(q['article']['published']):raise ValueError('newer report is not evidence from the original edition')
  kind=proof.get('kind')
  if kind not in ('article','issuer_fact','attributed_report_fact'):raise ValueError('invalid receipt type')
  if q['gap'] in ('source_unavailable','publisher_unverified') and kind!='article':
   raise ValueError('a corroborated fact cannot prove a missing article edition or publisher')
  if kind=='article' and proof['url']!=q['article']['url']:
   raise ValueError('another article is not this article edition')
  return {'url':proof['url'],'domain':domain,'publisher':bounded(proof['publisher'],110),
    'source_published':proof['source_published'],'observed_at':proof['observed_at'],'kind':kind,
    'claim_key':q['claim_key'],'not_an_edition_proof':kind!='article','fact':bounded(proof['fact'],500),'basis':bounded(proof['basis'],500)}

 def claim_ai(self):
  """Only call for a real send. Unknown provider outcomes must not auto-resend."""
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   r=c.execute("SELECT id,message FROM ai_outbox WHERE state='READY' ORDER BY id LIMIT 1").fetchone()
   if not r:return None
   c.execute("UPDATE ai_outbox SET state='SENDING' WHERE id=?",(r['id'],))
   return {'id':r['id'],**json.loads(r['message'])}

 def settle_ai(self,ident,verified):
  expected='SENT' if verified else 'UNKNOWN'
  with self.db() as c:
   return c.execute("UPDATE ai_outbox SET state=? WHERE id=? AND state='SENDING'",(expected,ident)).rowcount==1

 def status(self):
  with self.db() as c:
   return {tab:dict(c.execute(f'SELECT state,count(*) FROM {tab} GROUP BY state').fetchall())
      for tab in ('evidence_jobs','ai_outbox')}
