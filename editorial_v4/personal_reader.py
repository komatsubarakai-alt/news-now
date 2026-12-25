"""Bounded read-only transport for the approved personal feeds.
Always explicit opt-in; never changes user agent to evade restrictions.
"""
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit,urljoin
from datetime import datetime,timezone
import re,time
from personal_sources import REGISTRY
AGENT='NewsNowPersonalTrial/1.0'
HOSTS=frozenset(urlsplit(v[1]).netloc for v in REGISTRY.values())|{'disaster.kddi.com'}
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
def robot_rules(data):
 if len(data)>512000 or data.lstrip().startswith(b'<'):return None
 try:text=data.decode('utf-8-sig')
 except UnicodeError:return None
 groups=[];uas=[];rules=[];seen=False
 for line in text.splitlines():
  line=line.split('#',1)[0].strip()
  if ':' not in line:continue
  k,v=map(str.strip,line.split(':',1));k=k.lower()
  if k=='user-agent':
   if seen:groups.append((uas,rules));uas=[];rules=[];seen=False
   uas.append(v.lower())
  elif k in ('allow','disallow') and uas:
   seen=True
   if v:rules.append((k,v))
 if uas:groups.append((uas,rules))
 matches=[(max((len(a) for a in us if a!='*' and AGENT.lower().startswith(a)),default=-1),r) for us,r in groups]
 best=max((n for n,r in matches),default=-1)
 return [x for n,r in matches if n==best for x in r] if best>=0 else [x for us,r in groups if '*' in us for x in r]
def permitted_path(url,rules):
 if rules is None:return False
 p=urlsplit(url);s=p.path+('?'+p.query if p.query else '')
 hits=[]
 for mode,pattern in rules:
  end=pattern.endswith('$');a=pattern[:-1] if end else pattern
  if re.search('^'+re.escape(a).replace(r'\*','.*')+('$' if end else ''),s):
   hits.append((len(a.replace('*','')),mode=='allow'))
 return max(hits)[1] if hits else True

class PersonalReader:
 def __init__(self,*,max_requests,live=False,opener=None,sleep=time.sleep):
  if live is not True or not 1<=max_requests<=300:raise ValueError('explicit bounded live permission required')
  self.left=max_requests;self.rules={};self.cache={};self.failure_status={};self.failure_reason={};self.robots_reason={};self.host_deferred={};self.request_log=[];self.sleep=sleep;self.opener=opener or build_opener(NoRedirect)
 def _request(self,url,limit):
  p=urlsplit(url)
  if self.left<=0 or p.scheme!='https' or p.netloc not in HOSTS or p.fragment:return 0,{},b''
  self.left-=1
  try:
   with self.opener.open(Request(url,headers={'User-Agent':AGENT,'Accept-Encoding':'identity'}),timeout=10) as r:
    b=r.read(limit+1)
    return r.status,r.headers,b if len(b)<=limit else b''
  except HTTPError as ex:
   with ex:return ex.code,ex.headers,b''
  except (URLError,TimeoutError,OSError):return 0,{},b''
 def _request_with_retry(self,url,limit,stage):
  # One bounded retry for transient failures only; never bypass restrictions,
  # ignore a Retry-After directive, or exceed the existing request budget.
  host=urlsplit(url).netloc
  if host in self.host_deferred:return 0,{},b'',self.host_deferred[host]
  for attempt in (1,2):
   if self.left<=0:return 0,{},b'','request_budget_exhausted'
   code,h,b=self._request(url,limit)
   reason=('network_or_timeout' if code==0 else 'empty_or_oversize_response' if code==200 and not b else 'http_'+str(code))
   self.request_log.append({'stage':stage,'host':host,'attempt':attempt,'status':code,'reason':reason,'bytes':len(b)})
   if code==429 or (code in (408,425,500,502,503,504) and h.get('Retry-After')):
    reason='rate_limited' if code==429 else 'server_retry_after'
    self.host_deferred[host]=reason
    return code,h,b,reason
   if code not in (0,408,425,500,502,503,504) or attempt==2 or self.left<=0:return code,h,b,reason
   self.sleep(1)
 def _allowed(self,url):
  host=urlsplit(url).netloc
  if host not in HOSTS:self.failure_reason[url]='host_not_allowed';return False
  if host in self.host_deferred:self.failure_reason[url]=self.host_deferred[host];return False
  if host not in self.rules:
   code,h,b,reason=self._request_with_retry('https://'+host+'/robots.txt',512000,'robots')
   self.rules[host]=[] if code in (404,410) else robot_rules(b) if code==200 and b else None
   self.robots_reason[host]='robots_unverified:'+reason if self.rules[host] is None else 'robots_verified'
  ok=permitted_path(url,self.rules[host])
  if not ok:self.failure_reason[url]=self.robots_reason[host] if self.rules[host] is None else 'robots_disallowed'
  return ok
 def __call__(self,url):
  if url in self.cache:return self.cache[url]
  original=url
  for _ in range(3):
   if not self._allowed(url):
    self.failure_reason[original]=self.failure_reason.get(url,'robots_unverified')
    break
   is_feed=original in {v[1] for v in REGISTRY.values()}
   limit=8_000_000 if is_feed else 2_000_000
   code,h,b,reason=self._request_with_retry(url,limit,'feed' if is_feed else 'body')
   if code in (301,302,303,307,308) and h.get('Location'):
    target=urljoin(url,h['Location'])
    if urlsplit(target).netloc!=urlsplit(url).netloc or urlsplit(target).scheme!='https':
     self.failure_reason[original]='redirect_not_allowed';break
    url=target;continue
   if code==200 and b:
    typ=h.get('Content-Type','')
    result={'url':url,'status':200,'media_type':typ.split(';')[0].strip(),'content_type':typ,
            'permitted':True,'data':b,'observed_at':datetime.now(timezone.utc).isoformat()}
    self.cache[original]=result;self.failure_reason.pop(original,None);return result
   if code in (404,410):self.failure_status[original]=code
   self.failure_reason[original]=reason
   break
  self.failure_reason.setdefault(original,'redirect_limit')
  self.cache[original]=None;return None

def read_registered_feeds(keys,reader):
 results={};failed=[]
 for k in keys:
  if k not in REGISTRY:raise ValueError('unregistered feed; Google excluded')
  r=reader(REGISTRY[k][1])
  if r:results[k]=r['data']
  else:failed.append(k)
 return results,failed

class DedicatedJMAReader(PersonalReader):
    """Separate weather and other body request budgets in one guarded transport.

    The original 120-request cap remains for general sources. JMA gets its
    own 120 requests (including RSS/robots/retry) and one second between
    starts. Robots, per-host Retry-After, and redirects are inherited.
    """
    JMA_HOST='www.data.jma.go.jp'
    def __init__(self,*,live=False,opener=None,sleep=time.sleep,clock=time.monotonic):
        super().__init__(max_requests=240,live=live,opener=opener,sleep=sleep)
        self.jma_left=120;self.other_left=120;self._jma_last=None;self._clock=clock
    def _request(self,url,limit):
        p=urlsplit(url);weather=p.netloc==self.JMA_HOST
        bucket='jma_left' if weather else 'other_left'
        if self.left<=0 or getattr(self,bucket)<=0 or p.scheme!='https' or p.netloc not in HOSTS or p.fragment:return 0,{},b''
        if weather:
            now=self._clock()
            if self._jma_last is not None:
                delay=1-(now-self._jma_last)
                if delay>0:self.sleep(delay)
            self._jma_last=self._clock()
        setattr(self,bucket,getattr(self,bucket)-1)
        return super()._request(url,limit)
    def __call__(self,url):
        if url in self.cache:return self.cache[url]
        bucket='jma_left' if urlsplit(url).netloc==self.JMA_HOST else 'other_left'
        if getattr(self,bucket)<=0:
            self.failure_reason[url]='request_budget_exhausted'
            return None
        return super().__call__(url)
