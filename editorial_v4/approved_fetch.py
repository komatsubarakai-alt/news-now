"""Opt-in read connector for approved public article pages; no bypass/fallback."""
from urllib.parse import urlsplit,urljoin
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from urllib.robotparser import RobotFileParser
from datetime import datetime,timezone
import re
from source_first import ARTICLE_PATHS,checked_url
from official_public_feeds import PUBLIC
DOMAINS=frozenset(ARTICLE_PATHS)|{'news.google.com'}|{urlsplit(v[0]).netloc for v in PUBLIC.values()}
AGENT='NewsNowEvidence/1.0'
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None
def relay(u):
    p=urlsplit(u)
    return p.scheme=='https' and p.netloc=='news.google.com' and not p.fragment and p.query in ('','oc=5') and bool(re.fullmatch('/rss/articles/[A-Za-z0-9_-]+',p.path))
class ApprovedFetcher:
    def __init__(self,approved_hosts,*,max_requests,opener=None):
        self.allowed=frozenset(approved_hosts)
        if not self.allowed or not self.allowed<=DOMAINS or not 1<=max_requests<=300:raise ValueError('scope is not pinned')
        self.left=max_requests
        self.opener=opener or build_opener(NoRedirect)
        self.rules={}
        self.logs=[]
    def _request(self,url,limit):
        p=urlsplit(url)
        if p.scheme!='https' or p.netloc not in self.allowed or p.fragment or self.left<=0:return 0,{},b''
        self.left-=1
        try:
            with self.opener.open(Request(url,headers={'User-Agent':AGENT,'Accept-Encoding':'identity'}),timeout=6) as r:
                return r.status,r.headers,r.read(limit+1)
        except HTTPError as e:
            with e:return e.code,e.headers,b''
        except (TimeoutError,URLError,OSError):return 0,{},b''
    def _permitted(self,url):
        host=urlsplit(url).netloc
        if host not in self.allowed:return False
        if host not in self.rules:
            r=RobotFileParser()
            code,_,data=self._request('https://'+host+'/robots.txt',100_000)
            if code==404:
                r.parse(['User-agent: *','Disallow:'])
            elif code==200 and len(data)<=100_000 and not data.lstrip().startswith(b'<'):
                r.parse(data.decode('utf-8',errors='replace').splitlines())
            else:
                self.rules[host]=None;return False
            self.rules[host]=r
        return self.rules[host] is not None and self.rules[host].can_fetch(AGENT,url)
    def __call__(self,url):
        for index in range(3):
            if not (checked_url(url) or (index==0 and relay(url))):
                self.logs.append('destination_not_an_allowed_article');return None
            if not self._permitted(url):
                self.logs.append('fetch_not_permitted');return None
            code,h,data=self._request(url,2_000_000)
            if code in (301,302,303,307,308) and h.get('Location'):
                url=urljoin(url,h['Location']);continue
            if code!=200 or len(data)>2_000_000 or h.get('Content-Type','').split(';',1)[0].strip().lower()!='text/html':
                self.logs.append('public_html_unavailable');return None
            if not checked_url(url):
                self.logs.append('relay_did_not_reveal_destination');return None
            self.logs.append('observed_article_page')
            return {'status':200,'url':url,'permitted':True,'html':data.decode('utf-8',errors='replace'),
                    'observed_at':datetime.now(timezone.utc).isoformat()}
        self.logs.append('redirect_limit');return None
